"""Server-side LLM interpretation layer with schema validation, timestamp grounding,
and automatic provider failover (Gemini <-> Groq <-> OpenAI-compatible).
"""
from __future__ import annotations

import hashlib
import json
import logging
from typing import Any

import httpx
from pydantic import ValidationError

from ..config import Settings, get_settings
from ..schemas.ai_assessment import AIAssessmentPayload

logger = logging.getLogger("audiocoach.llm")

AI_PROMPT_VERSION = "v2"

SYSTEM_PROMPT = """You are Musique's automated vocal and music performance coach.
Translate deterministic DSP audio measurements into accurate, actionable musical coaching
for students and concise instructional diagnostics for teachers.

STRICT GROUNDING RULES:
1. NEVER alter, recalculate, or dispute any numeric score provided in the input.
2. NEVER invent timestamps, time ranges, notes, BPM values, cents offsets, or scores.
   Every timestamp observation MUST correspond directly to one of the supplied flagged segments.
3. ONLY reference key_detected/key_match when validity.key_valid is true.
   ONLY reference vocal_stability_score when validity.vocal_stability_valid is true.
4. When validity.quality_warning is true or confidence is moderate/low, note recording uncertainty in confidence_note.
5. Treat brief stylistic vibrato/ornamentation gently rather than as harsh errors.
6. Practice recommendations: 2 to 4 concrete, prioritised musical exercises grounded in measured scores/segments.
7. Output strictly valid JSON matching required_json_schema, with no markdown fences."""


def is_llm_configured(settings: Settings | None = None) -> bool:
    cfg = settings or get_settings()
    if not cfg.llm_enabled:
        return False
    for p in cfg.llm_providers:
        if p == "gemini" and cfg.gemini_api_key.strip():
            return True
        if p == "groq" and cfg.groq_api_key.strip():
            return True
        if p == "openai" and cfg.openai_api_key.strip():
            return True
    return False


def _build_schema_hint(include_teacher: bool) -> dict[str, Any]:
    return {
        "performance_explanation": {
            "overall_summary": "2 concise sentences summarising overall result from supplied metrics.",
            "pitch_explanation": "1-2 sentences on pitch accuracy & cents deviation.",
            "rhythm_explanation": "1-2 sentences on rhythm regularity.",
            "tempo_explanation": "1-2 sentences on tempo vs reference BPM.",
            "reference_differences_summary": "1-2 sentences vs reference track, or null for solo.",
            "strengths": ["2-3 specific strengths from high scores/clean segments"],
            "areas_to_improve": ["1-3 specific gaps from lower metrics/flagged segments"],
            "confidence_note": "Caveat if low SNR / short clip / vibrato nuance, else null.",
        },
        "timestamp_observations": [
            {
                "start_time": 0.0,
                "end_time": 0.0,
                "timestamp_label": "00:01-00:03",
                "issue_type": "pitch | rhythm | tempo | unclear",
                "measured_deviation": "Exact measured value from supplied segment",
                "explanation": "Why flagged based on measurement",
                "correction_suggestion": "Practical vocal/musical adjustment",
            }
        ],
        "practice_recommendations": [
            {
                "priority": 1,
                "title": "Short targeted drill title",
                "exercise": "Step-by-step drill referencing measured pitch/rhythm/tempo",
                "next_attempt_focus": "Single goal for next take",
            }
        ],
        "teacher_insights": (
            {
                "summary": "2 sentences for teacher on strengths and gaps.",
                "recurring_issues": ["Repeated patterns across prior attempts, or []"],
                "attention_needed": True,
                "attention_reason": "Why intervention is warranted, or null",
                "suggested_next_lesson_topics": ["1-3 concrete lesson topics"],
            }
            if include_teacher
            else None
        ),
    }


def _strip_json_fences(raw_text: str) -> str:
    text = raw_text.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines).strip()
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end > start:
        return text[start : end + 1]
    return text


def build_assessment_input(
    *,
    mode: str,
    scores: dict[str, Any],
    validity: dict[str, Any],
    segments: list[dict[str, Any]],
    prior_attempts: list[dict[str, Any]] | None = None,
    assignment_title: str | None = None,
    instrument_focus: str | None = None,
    extra_metrics: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Assemble compact, validated, privacy-safe assessment context for LLM input."""
    trimmed_segments = []
    for seg in segments[:12]:
        start_t = float(seg.get("start_time", seg.get("time_seconds", 0.0)) or 0.0)
        end_t = float(seg.get("end_time", round(start_t + 1.5, 2)) or start_t)
        trimmed_segments.append(
            {
                "start_time": round(start_t, 2),
                "end_time": round(end_t, 2),
                "timestamp_label": seg.get("timestamp_label") or seg.get("timestamp") or f"{int(start_t // 60):02d}:{int(start_t % 60):02d}",
                "type": seg.get("type", "pitch"),
                "severity": seg.get("severity", "medium"),
                "avg_cents_diff": seg.get("avg_cents_diff"),
                "description": seg.get("description", ""),
            }
        )

    safe_metrics = dict(extra_metrics or {})
    if not validity.get("key_valid"):
        safe_metrics.pop("student_key", None)
        safe_metrics.pop("reference_key", None)
        safe_metrics.pop("key_match", None)
    if not validity.get("vocal_stability_valid"):
        scores = {k: v for k, v in scores.items() if k != "vocal_stability_score"}

    payload: dict[str, Any] = {
        "mode": mode,  # "submission_comparison" | "solo"
        "assignment_title": assignment_title,
        "instrument_focus": instrument_focus,
        "scores": scores,
        "validity": validity,
        "metrics": safe_metrics,
        "flagged_segments": trimmed_segments,
        "prior_attempts": (prior_attempts or [])[:5],
    }
    return payload


def compute_input_hash(
    context: dict[str, Any],
    *,
    prompt_version: str = AI_PROMPT_VERSION,
    include_teacher: bool = True,
) -> str:
    hashed_envelope = {
        "prompt_version": prompt_version,
        "include_teacher": include_teacher,
        "context": context,
    }
    serialized = json.dumps(hashed_envelope, sort_keys=True, ensure_ascii=True, default=str)
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def validate_and_ground_payload(
    raw_json_str: str,
    context: dict[str, Any],
    *,
    include_teacher: bool,
) -> AIAssessmentPayload:
    """Validate LLM output against schema AND ground every timestamp observation against real segments."""
    cleaned = _strip_json_fences(raw_json_str)
    data = json.loads(cleaned)
    parsed = AIAssessmentPayload.model_validate(data)

    supplied = context.get("flagged_segments") or []
    grounded_obs = []
    used_indices: set[int] = set()

    for obs in parsed.timestamp_observations:
        best_idx = None
        best_dist = 9999.0
        for i, seg in enumerate(supplied):
            dist = abs(float(obs.start_time) - float(seg["start_time"]))
            if dist <= 1.5 and dist < best_dist:
                best_dist = dist
                best_idx = i
        if best_idx is not None and best_idx not in used_indices:
            used_indices.add(best_idx)
            seg = supplied[best_idx]
            obs.start_time = float(seg["start_time"])
            obs.end_time = float(seg["end_time"])
            obs.timestamp_label = str(seg["timestamp_label"])
            if seg.get("type") in ("pitch", "rhythm", "tempo", "unclear"):
                obs.issue_type = seg["type"]
            grounded_obs.append(obs)

    # Guarantee concise grounded observations when pipeline flagged issues but LLM formatted labels differently
    if not grounded_obs and supplied:
        for seg in supplied[:3]:
            from ..schemas.ai_assessment import TimestampObservationOut

            measured = (
                f"{abs(round(float(seg['avg_cents_diff'])))} cents {'sharp' if float(seg['avg_cents_diff']) > 0 else 'flat'}"
                if seg.get("avg_cents_diff") is not None
                else str(seg.get("severity", "medium"))
            )
            grounded_obs.append(
                TimestampObservationOut(
                    start_time=float(seg["start_time"]),
                    end_time=float(seg["end_time"]),
                    timestamp_label=str(seg["timestamp_label"]),
                    issue_type=seg.get("type") if seg.get("type") in ("pitch", "rhythm", "tempo", "unclear") else "pitch",
                    measured_deviation=measured,
                    explanation=str(seg.get("description") or "Section differed from the target pitch or pacing."),
                    correction_suggestion="Loop this short phrase slowly and match the entry pitch and beat before returning to full speed.",
                )
            )

    parsed.timestamp_observations = grounded_obs[:6]

    validity = context.get("validity") or {}
    if validity.get("quality_warning") and not parsed.performance_explanation.confidence_note:
        snr = validity.get("snr_db")
        snr_txt = f" (SNR {snr} dB)" if snr is not None else ""
        parsed.performance_explanation.confidence_note = (
            f"Background noise or low signal clarity{snr_txt} was detected; treat borderline pitch or timing flags gently."
        )

    if not include_teacher:
        parsed.teacher_insights = None

    return parsed


class ProviderFailure(Exception):
    def __init__(self, provider: str, status_code: int | None, reason: str, rate_limited: bool = False):
        super().__init__(f"[{provider}] {reason} (status={status_code})")
        self.provider = provider
        self.status_code = status_code
        self.reason = reason
        self.rate_limited = rate_limited


def _effective_timeout(settings_timeout: float) -> httpx.Timeout:
    read_s = max(3.0, min(float(settings_timeout or 10.0), 12.0))
    return httpx.Timeout(read_s, connect=3.0)


def _call_gemini(prompt_json: str, settings: Settings) -> tuple[str, str]:
    api_key = (settings.gemini_api_key or "").strip()
    if not api_key:
        raise ProviderFailure("gemini", None, "GEMINI_API_KEY not configured")
    model = settings.gemini_model.strip() or "gemini-2.5-flash"
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    body = {
        "system_instruction": {"parts": [{"text": SYSTEM_PROMPT}]},
        "contents": [{"role": "user", "parts": [{"text": prompt_json}]}],
        "generationConfig": {
            "temperature": 0.25,
            "responseMimeType": "application/json",
        },
    }
    try:
        resp = httpx.post(
            url,
            headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
            json=body,
            timeout=_effective_timeout(settings.llm_timeout_seconds),
        )
    except httpx.TimeoutException as exc:
        raise ProviderFailure("gemini", None, f"timeout: {exc}") from exc
    except httpx.HTTPError as exc:
        raise ProviderFailure("gemini", None, f"http error: {exc}") from exc

    if resp.status_code == 429:
        raise ProviderFailure("gemini", 429, "rate limit / quota exceeded", rate_limited=True)
    if resp.status_code >= 400:
        raise ProviderFailure("gemini", resp.status_code, resp.text[:300])

    data = resp.json()
    try:
        text = data["candidates"][0]["content"]["parts"][0]["text"]
    except (KeyError, IndexError, TypeError) as exc:
        raise ProviderFailure("gemini", resp.status_code, f"unexpected response structure: {exc}") from exc
    return text, model


def _call_openai_compatible(
    provider_name: str,
    base_url: str,
    api_key: str,
    model: str,
    prompt_json: str,
    timeout: float,
) -> tuple[str, str]:
    if not api_key:
        raise ProviderFailure(provider_name, None, f"{provider_name.upper()}_API_KEY not configured")
    url = base_url.rstrip("/") + "/chat/completions"
    body: dict[str, Any] = {
        "model": model,
        "temperature": 0.25,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": prompt_json},
        ],
    }
    if "gpt-oss" in model.lower():
        body["reasoning_effort"] = "low"
    try:
        resp = httpx.post(
            url,
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json=body,
            timeout=_effective_timeout(timeout),
        )
    except httpx.TimeoutException as exc:
        raise ProviderFailure(provider_name, None, f"timeout: {exc}") from exc
    except httpx.HTTPError as exc:
        raise ProviderFailure(provider_name, None, f"http error: {exc}") from exc

    if resp.status_code == 429:
        raise ProviderFailure(provider_name, 429, "rate limit / quota exceeded", rate_limited=True)
    if resp.status_code >= 400:
        raise ProviderFailure(provider_name, resp.status_code, resp.text[:300])

    data = resp.json()
    try:
        text = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise ProviderFailure(provider_name, resp.status_code, f"unexpected response structure: {exc}") from exc
    return text, model


def _invoke_provider(provider: str, prompt_json: str, settings: Settings) -> tuple[str, str]:
    if provider == "gemini":
        return _call_gemini(prompt_json, settings)
    if provider == "groq":
        return _call_openai_compatible(
            "groq",
            "https://api.groq.com/openai/v1",
            (settings.groq_api_key or "").strip(),
            settings.groq_model.strip() or "openai/gpt-oss-120b",
            prompt_json,
            settings.llm_timeout_seconds,
        )
    if provider == "openai":
        return _call_openai_compatible(
            "openai",
            settings.openai_base_url or "https://api.openai.com/v1",
            (settings.openai_api_key or "").strip(),
            settings.openai_model.strip() or "gpt-4o-mini",
            prompt_json,
            settings.llm_timeout_seconds,
        )
    raise ProviderFailure(provider, None, f"unsupported provider '{provider}'")


def generate_structured_ai_assessment(
    context: dict[str, Any],
    *,
    include_teacher: bool = True,
    settings: Settings | None = None,
) -> tuple[str, str | None, str | None, AIAssessmentPayload | None, str | None]:
    """Run LLM interpretation with schema validation and multi-provider failover.

    Returns (status, provider, model, payload, error_message) where status is
    'completed', 'unavailable', or 'failed'.
    """
    cfg = settings or get_settings()
    if not cfg.llm_enabled:
        return "unavailable", None, None, None, "LLM integration disabled"

    configured = []
    for p in cfg.llm_providers:
        if p == "gemini" and cfg.gemini_api_key.strip():
            configured.append(p)
        elif p == "groq" and cfg.groq_api_key.strip():
            configured.append(p)
        elif p == "openai" and cfg.openai_api_key.strip():
            configured.append(p)

    if not configured:
        return "unavailable", None, None, None, "No LLM provider API keys configured"

    prompt_payload = {
        "assessment_input": context,
        "required_json_schema": _build_schema_hint(include_teacher),
    }
    prompt_json = json.dumps(prompt_payload, ensure_ascii=True)

    errors: list[str] = []
    for provider in configured:
        try:
            raw_text, model_used = _invoke_provider(provider, prompt_json, cfg)
            validated = validate_and_ground_payload(
                raw_text, context, include_teacher=include_teacher
            )
            logger.info("AI assessment generated cleanly via provider=%s model=%s", provider, model_used)
            return "completed", provider, model_used, validated, None
        except ProviderFailure as exc:
            logger.warning("LLM provider failed, failing over if available: %s", exc)
            errors.append(str(exc))
        except (json.JSONDecodeError, ValidationError, ValueError) as exc:
            logger.warning("LLM schema/grounding failure on provider=%s: %s", provider, exc)
            errors.append(f"[{provider}] schema/grounding error: {exc}")

    return "failed", configured[-1], None, None, "; ".join(errors)[:500]
