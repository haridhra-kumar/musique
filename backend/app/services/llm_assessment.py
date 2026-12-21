"""Server-side LLM interpretation layer with schema validation, timestamp grounding,
and automatic provider failover (Gemini <-> Groq <-> OpenAI-compatible).
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
from typing import Any

import httpx
from pydantic import ValidationError

from ..config import Settings, get_settings
from ..schemas.ai_assessment import AIAssessmentPayload

logger = logging.getLogger("audiocoach.llm")

AI_PROMPT_VERSION = "v4"

REFERENCE_SYSTEM_PROMPT = """You are Musique's automated vocal and music performance coach comparing a student recording against a teacher/guide reference track.
Translate deterministic DSP comparison measurements into accurate, actionable musical coaching for students and concise instructional diagnostics for teachers.

STRICT GROUNDING RULES:
1. NEVER alter, recalculate, or dispute any numeric score provided in the input.
2. NEVER invent timestamps, time ranges, notes, BPM values, cents offsets, or scores.
   Every timestamp observation MUST correspond directly to one of the supplied flagged segments.
3. ONLY reference reference_key/student_key/key_match when validity.key_valid is true.
   ONLY reference vocal_stability_score when validity.vocal_stability_valid is true.
4. When validity.quality_warning is true or confidence is moderate/low, note recording uncertainty in confidence_note.
5. Treat brief stylistic vibrato/ornamentation gently rather than as harsh errors.
6. Respect metrics.key_mode: when exact_key, explain key mismatches strictly; when allow_octave, acknowledge register-octave tolerance without excusing key changes; when allow_transposition, acknowledge detected_transposition_semitones if transposed while explaining remaining local pitch/tempo errors.
7. Practice recommendations: 2 to 4 concrete, prioritised musical exercises grounded ONLY in measured scores, metrics, and flagged segments.
8. Output strictly valid JSON matching required_json_schema, with no markdown fences."""

SOLO_SYSTEM_PROMPT = """You are Musique's automated vocal and music performance coach analyzing a SOLO Soundcheck recording.
CRITICAL CONTEXT: There is NO reference track, NO reference BPM, NO target BPM, NO backing track, NO accompaniment chords, and NO written sheet music or note-value score.

STRICT GROUNDING RULES:
1. NEVER mention, imply, or compare against a reference track, reference BPM, reference tempo, target BPM, target tempo, target key, or backing track — none exists (has_reference is false).
   NEVER say "aligns with the reference", "matches the reference", "matching the reference tempo", "compare to the reference", or "backing track".
2. Treat detected_key (only when validity.key_valid is true) and estimated_tempo_bpm strictly as DSP estimates measured FROM THIS RECORDING ALONE, not external targets.
3. Describe metrics accurately based ONLY on what the solo DSP pipeline actually measures:
   - pitch_score: overall frame-level intonation proximity to nearest chromatic note centers (NEVER invent "higher passages", "high notes", "low passages", register claims, or chorus/verse structure unless supplied in flagged_segments).
   - rhythm_score: internal beat-interval regularity and pulse steadiness across detected beats (NEVER mention "note values", "articulation", "clean articulation", "subdivisions in the score", or "measures").
   - tempo_score: internal tempo consistency/steadiness around estimated_tempo_bpm across this recording (ALWAYS frame as estimated tempo and internal consistency, NEVER matching/comparing to a reference or target tempo).
   - vocal_stability_score: steadiness of sustained voiced pitch frames (only discuss when validity.vocal_stability_valid is true; NEVER invent "breath support", "breath control", "controlled breath", or vocal technique causes).
4. NEVER make unsupported claims about articulation, musical expression, phrasing, dynamics ("subtle dynamics", "dynamic levels"), breath support, or specific vocal passages unless explicitly present in flagged_segments.
5. Set performance_explanation.reference_differences_summary to null.
6. NEVER alter numeric scores and NEVER invent timestamps or issues not supported by scores and flagged_segments.
7. Practice recommendations (practice_recommendations): generate 2 to 4 concrete drills grounded strictly in the weaker measured metrics and flagged_segments (e.g., slow chromatic tuner / pitch-centering checks on single sustained notes when pitch_score is lower; steady self-paced pulse/tapping checks when rhythm_score or tempo_score is lower). NEVER prescribe a target BPM or metronome BPM setting (do NOT write "<N> BPM" or "Set a metronome to <N> BPM" inside practice_recommendations), and NEVER prescribe chords (e.g. "G# minor chord") or key-specific backing tracks.
8. Output strictly valid JSON matching required_json_schema, with no markdown fences."""

SYSTEM_PROMPT = REFERENCE_SYSTEM_PROMPT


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


def _build_schema_hint(include_teacher: bool, mode: str = "submission_comparison") -> dict[str, Any]:
    is_solo = mode == "solo"
    return {
        "performance_explanation": {
            "overall_summary": "2 concise sentences summarising overall result strictly from supplied metrics.",
            "pitch_explanation": (
                "1-2 sentences on chromatic pitch-center accuracy (no invented registers, passages, expression, or breath claims)."
                if is_solo
                else "1-2 sentences on pitch accuracy & cents deviation vs reference."
            ),
            "rhythm_explanation": (
                "1-2 sentences on detected beat-interval pulse regularity (do NOT mention note values, articulation, or measures)."
                if is_solo
                else "1-2 sentences on rhythm regularity and timing alignment."
            ),
            "tempo_explanation": (
                "1-2 sentences on internal tempo consistency around estimated_tempo_bpm (NEVER mention reference/target matching)."
                if is_solo
                else "1-2 sentences on tempo vs reference BPM."
            ),
            "reference_differences_summary": (
                None if is_solo else "1-2 sentences vs reference track."
            ),
            "strengths": [
                "2-3 specific strengths strictly grounded in measured scores (no articulation, dynamics, expression, or breath support)"
                if is_solo
                else "2-3 specific strengths strictly grounded in measured scores"
            ],
            "areas_to_improve": [
                "1-3 specific gaps strictly grounded in lower metrics/flagged_segments (no expression, dynamics, or ungrounded passages)"
                if is_solo
                else "1-3 specific gaps strictly grounded in lower metrics/flagged_segments"
            ],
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
                "exercise": (
                    "Step-by-step drill grounded in weaker measured metrics (NO chords, NO backing track, NO target BPM or '<N> BPM', NO breath/dynamics/articulation)."
                    if is_solo
                    else "Step-by-step drill referencing measured pitch/rhythm/tempo"
                ),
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
    if mode == "solo":
        safe_metrics["has_reference"] = False
        safe_metrics.pop("reference_key", None)
        safe_metrics.pop("reference_tempo_bpm", None)
        safe_metrics.pop("tempo_diff_bpm", None)
        safe_metrics.pop("key_match", None)
        if "student_tempo_bpm" in safe_metrics and "estimated_tempo_bpm" not in safe_metrics:
            safe_metrics["estimated_tempo_bpm"] = safe_metrics.pop("student_tempo_bpm")
        if not validity.get("key_valid"):
            safe_metrics.pop("student_key", None)
            safe_metrics.pop("detected_key", None)
        elif "student_key" in safe_metrics and "detected_key" not in safe_metrics:
            safe_metrics["detected_key"] = safe_metrics.pop("student_key")
        safe_metrics["measurement_basis"] = {
            "pitch": "frame-level deviation from nearest chromatic semitone centers",
            "rhythm": "beat-interval regularity / pulse steadiness (not score note values)",
            "tempo": "internal BPM consistency around estimated_tempo_bpm (no reference BPM)",
        }
    else:
        safe_metrics["has_reference"] = True
        if not validity.get("key_valid"):
            safe_metrics.pop("student_key", None)
            safe_metrics.pop("reference_key", None)
            safe_metrics.pop("key_match", None)
    if not validity.get("vocal_stability_valid"):
        scores = {k: v for k, v in scores.items() if k != "vocal_stability_score"}

    payload: dict[str, Any] = {
        "mode": mode,  # "submission_comparison" | "solo"
        "has_reference": mode != "solo",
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


_SOLO_FORBIDDEN_REF_RE = re.compile(
    r"\b("
    r"(?:with|to|against|from|vs\.?|versus|than|like)\s+(?:a|the|your|any|this)?\s*reference|"
    r"match(?:es|ed|ing)?\s+(?:a|the|your|any)?\s*reference|"
    r"align(?:s|ed|ing)?\s+(?:\w+\s+)?(?:with|to)\s+(?:a|the|your|any)?\s*reference|"
    r"compar(?:e|es|ed|ing)\s+(?:\w+\s+)?(?:with|to|against)\s+(?:a|the|your|any)?\s*reference|"
    r"reference\s+(?:track|bpm|tempo|pitch|key|recording|performance|melody|audio|guide|note|pace|contour)|"
    r"teacher\s+reference|original\s+(?:track|recording|song|melody)|guide\s+track|"
    r"target\s+(?:bpm|tempo|key|pitch)|backing\s+track|backing\s+in\b"
    r")\b",
    re.IGNORECASE,
)
_SOLO_FORBIDDEN_UNGROUNDED_RE = re.compile(
    r"\b("
    r"note\s+values?|"
    r"articulation|"
    r"(?:musical|overall)\s+expression|expressive\s+(?:dynamics|phrasing|control|delivery)|"
    r"subtle\s+dynamics|dynamic\s+(?:levels?|shaping|contrast|range)|dynamics|"
    r"(?:musical\s+)?phrasing|phrase\s+shaping|"
    r"breath\s+(?:support|control)|controlled\s+breath|breathiness|diaphragm|"
    r"(?:higher|lower|high|low)\s+(?:passages?|notes?|register)|"
    r"(?:chorus|verse|bridge)|"
    r"\d+\s*[- ]?measures?|measure\s+(?:loops?|segments?)|"
    r"written\s+score|sheet\s+music"
    r")\b",
    re.IGNORECASE,
)
_SOLO_FORBIDDEN_DRILL_RE = re.compile(
    r"\b("
    r"chords?|chord\s+progression|backing\b|accompaniment|"
    r"\d{2,3}(?:\.\d+)?\s*bpm|metronome\s+(?:set\s+)?(?:to|at)\s+\d+"
    r")\b",
    re.IGNORECASE,
)


def _assert_solo_grounding(parsed: AIAssessmentPayload, context: dict[str, Any]) -> None:
    """Reject solo responses that hallucinate a reference, unsupported technique/expression, or target BPM/chord drills."""
    pe = parsed.performance_explanation
    pe.reference_differences_summary = None

    supplied = context.get("flagged_segments") or []
    supplied_text = " ".join(str(s.get("description") or "") for s in supplied).lower()

    explanation_texts: list[str] = [
        pe.overall_summary,
        pe.pitch_explanation,
        pe.rhythm_explanation,
        pe.tempo_explanation,
        *(pe.strengths or []),
        *(pe.areas_to_improve or []),
        *( [pe.confidence_note] if pe.confidence_note else [] ),
    ]
    for obs in parsed.timestamp_observations:
        explanation_texts.extend([obs.measured_deviation, obs.explanation, obs.correction_suggestion])

    drill_texts: list[str] = []
    for rec in parsed.practice_recommendations:
        drill_texts.extend([rec.title, rec.exercise, rec.next_attempt_focus])

    combined = "\n".join(t for t in [*explanation_texts, *drill_texts] if t)
    ref_match = _SOLO_FORBIDDEN_REF_RE.search(combined)
    if ref_match:
        raise ValueError(f"Solo assessment invented reference context: '{ref_match.group(0)}'")

    ungrounded_match = _SOLO_FORBIDDEN_UNGROUNDED_RE.search(combined)
    if ungrounded_match:
        phrase = ungrounded_match.group(0).lower()
        if phrase not in supplied_text:
            raise ValueError(f"Solo assessment made ungrounded claim: '{ungrounded_match.group(0)}'")

    combined_drills = "\n".join(t for t in drill_texts if t)
    drill_match = _SOLO_FORBIDDEN_DRILL_RE.search(combined_drills)
    if drill_match:
        phrase = drill_match.group(0).lower()
        if phrase not in supplied_text:
            raise ValueError(f"Solo practice drill invented ungrounded target/accompaniment: '{drill_match.group(0)}'")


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

    if context.get("mode") == "solo":
        _assert_solo_grounding(parsed, context)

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


def _call_gemini(prompt_json: str, settings: Settings, system_prompt: str = REFERENCE_SYSTEM_PROMPT) -> tuple[str, str]:
    api_key = (settings.gemini_api_key or "").strip()
    if not api_key:
        raise ProviderFailure("gemini", None, "GEMINI_API_KEY not configured")
    model = settings.gemini_model.strip() or "gemini-2.5-flash"
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    body = {
        "system_instruction": {"parts": [{"text": system_prompt}]},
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
    system_prompt: str = REFERENCE_SYSTEM_PROMPT,
) -> tuple[str, str]:
    if not api_key:
        raise ProviderFailure(provider_name, None, f"{provider_name.upper()}_API_KEY not configured")
    url = base_url.rstrip("/") + "/chat/completions"
    body: dict[str, Any] = {
        "model": model,
        "temperature": 0.25,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": system_prompt},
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


def _invoke_provider(
    provider: str,
    prompt_json: str,
    settings: Settings,
    system_prompt: str = REFERENCE_SYSTEM_PROMPT,
) -> tuple[str, str]:
    if provider == "gemini":
        return _call_gemini(prompt_json, settings, system_prompt=system_prompt)
    if provider == "groq":
        return _call_openai_compatible(
            "groq",
            "https://api.groq.com/openai/v1",
            (settings.groq_api_key or "").strip(),
            settings.groq_model.strip() or "openai/gpt-oss-120b",
            prompt_json,
            settings.llm_timeout_seconds,
            system_prompt=system_prompt,
        )
    if provider == "openai":
        return _call_openai_compatible(
            "openai",
            settings.openai_base_url or "https://api.openai.com/v1",
            (settings.openai_api_key or "").strip(),
            settings.openai_model.strip() or "gpt-4o-mini",
            prompt_json,
            settings.llm_timeout_seconds,
            system_prompt=system_prompt,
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

    mode = str(context.get("mode") or "solo")
    system_prompt = SOLO_SYSTEM_PROMPT if mode == "solo" else REFERENCE_SYSTEM_PROMPT
    prompt_payload = {
        "assessment_input": context,
        "required_json_schema": _build_schema_hint(include_teacher, mode=mode),
    }
    prompt_json = json.dumps(prompt_payload, ensure_ascii=True)

    errors: list[str] = []
    for provider in configured:
        attempt_payload = dict(prompt_payload)
        for attempt in range(2):
            try:
                attempt_json = json.dumps(attempt_payload, ensure_ascii=True)
                raw_text, model_used = _invoke_provider(
                    provider, attempt_json, cfg, system_prompt=system_prompt
                )
                validated = validate_and_ground_payload(
                    raw_text, context, include_teacher=include_teacher
                )
                logger.info(
                    "AI assessment generated cleanly via provider=%s model=%s mode=%s prompt_version=%s attempt=%d",
                    provider,
                    model_used,
                    mode,
                    AI_PROMPT_VERSION,
                    attempt + 1,
                )
                return "completed", provider, model_used, validated, None
            except ProviderFailure as exc:
                logger.warning("LLM provider failed, failing over if available: %s", exc)
                errors.append(str(exc))
                break
            except (json.JSONDecodeError, ValidationError, ValueError) as exc:
                logger.warning(
                    "LLM schema/grounding failure on provider=%s mode=%s prompt_version=%s attempt=%d: %s",
                    provider,
                    mode,
                    AI_PROMPT_VERSION,
                    attempt + 1,
                    exc,
                )
                errors.append(f"[{provider}] schema/grounding error: {exc}")
                if attempt == 0:
                    attempt_payload = {
                        **prompt_payload,
                        "validation_repair_required": (
                            f"Your previous JSON was rejected: {exc}. "
                            "Regenerate valid JSON strictly following every rule in the system prompt."
                        ),
                    }

    return "failed", configured[-1], None, None, "; ".join(errors)[:500]
