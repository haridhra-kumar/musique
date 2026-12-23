"""Helpers for assembling deterministic validity/history context, running non-blocking AI
interpretation with input-hash deduplication, and serializing role-scoped assessment payloads.
"""
from __future__ import annotations

import logging
import threading
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session

from pipeline.assessment_context import compute_solo_validity

from ..config import Settings, get_settings
from ..models.analysis import Analysis
from ..models.education import AIAssessment, Assignment, Submission
from ..schemas.ai_assessment import (
    AIAssessmentOut,
    AIAssessmentPayload,
    AttemptDeltaOut,
    MeasurementValidityOut,
    StudentLatestAssessmentOut,
    TeacherStudentAssessmentCardOut,
)
from .education import _ensure_aware
from .llm_assessment import (
    AI_PROMPT_VERSION,
    build_assessment_input,
    compute_input_hash,
    generate_structured_ai_assessment,
    is_llm_configured,
)

logger = logging.getLogger("audiocoach.assessment_builder")

ACTIVE_AI_STATUSES = ("queued", "processing", "pending")
STALE_AI_JOB_SECONDS = 90

_TARGET_LOCKS_GUARD = threading.Lock()
_TARGET_LOCKS: dict[tuple[str, str], threading.Lock] = {}


def _get_target_lock(kind: str, target_id: str) -> threading.Lock:
    key = (kind, target_id)
    with _TARGET_LOCKS_GUARD:
        lock = _TARGET_LOCKS.get(key)
        if lock is None:
            lock = threading.Lock()
            _TARGET_LOCKS[key] = lock
        return lock


def _is_stale_ai_job(record: AIAssessment, stale_seconds: int = STALE_AI_JOB_SECONDS) -> bool:
    ts = _ensure_aware(record.updated_at or record.created_at)
    if not ts:
        return False
    return (datetime.now(timezone.utc) - ts).total_seconds() > stale_seconds


def extract_analysis_validity(analysis: Analysis) -> MeasurementValidityOut:
    rj = analysis.result_json or {}
    raw = rj.get("validity")
    if not raw:
        raw = compute_solo_validity(
            {
                "overall_score": analysis.overall_score,
                "key_detected": analysis.key_detected,
                "duration_seconds": analysis.duration_seconds,
                "tempo_bpm": analysis.tempo_bpm,
                "quality_warning": analysis.quality_warning,
                "snr_db": analysis.snr_db,
                "pitch_data": rj.get("pitch_data", []),
                "rhythm_data": rj.get("rhythm_data", {}),
            }
        )
    return MeasurementValidityOut.model_validate(raw)


def extract_submission_validity(sub: Submission) -> MeasurementValidityOut:
    comp = sub.comparison_json or {}
    if comp.get("validity"):
        return MeasurementValidityOut.model_validate(comp["validity"])
    if comp:
        return MeasurementValidityOut(
            dtw_valid=len(comp.get("aligned_pitch_comparison") or []) >= 5,
            aligned_points_count=len(comp.get("aligned_pitch_comparison") or []),
            pitch_valid=bool(comp.get("pitch_accuracy") is not None),
            vocal_stability_valid=bool(comp.get("vocal_stability_score") is not None),
            key_valid=bool(
                comp.get("reference_key")
                and comp.get("student_key")
                and comp.get("reference_key") != "unknown"
                and comp.get("student_key") != "unknown"
            ),
            rhythm_valid=bool(comp.get("rhythm_accuracy") is not None),
            tempo_valid=bool(comp.get("student_tempo_bpm") and comp.get("reference_tempo_bpm")),
            quality_warning=bool(sub.analysis.quality_warning) if sub.analysis else False,
            snr_db=sub.analysis.snr_db if sub.analysis else None,
        )
    if sub.analysis:
        return extract_analysis_validity(sub.analysis)
    return MeasurementValidityOut()


def serialize_ai_assessment(
    record: AIAssessment | None,
    *,
    include_teacher: bool,
    settings: Settings | None = None,
) -> tuple[str, AIAssessmentOut | None]:
    cfg = settings or get_settings()
    if not record:
        if not is_llm_configured(cfg):
            return "unavailable", None
        return "not_started", AIAssessmentOut(
            status="not_started",
            prompt_version=AI_PROMPT_VERSION,
        )

    if record.status in ACTIVE_AI_STATUSES:
        if _is_stale_ai_job(record):
            msg = record.error_message or "AI generation timed out before finishing. Click Retry AI Insights to regenerate."
            return "failed", AIAssessmentOut(
                status="failed",
                provider=record.provider,
                model=record.model,
                prompt_version=record.prompt_version,
                error_message=msg,
                generated_at=record.updated_at,
            )
        active_status = "queued" if record.status == "queued" else "processing"
        return active_status, AIAssessmentOut(
            status=active_status,
            provider=record.provider,
            model=record.model,
            prompt_version=record.prompt_version,
            generated_at=record.updated_at,
        )

    if record.status == "failed":
        return "failed", AIAssessmentOut(
            status="failed",
            provider=record.provider,
            model=record.model,
            prompt_version=record.prompt_version,
            error_message=record.error_message or "AI interpretation failed.",
            generated_at=record.updated_at,
        )

    if record.status in ("not_started", "unavailable"):
        effective = (
            "unavailable"
            if (record.status == "unavailable" or not is_llm_configured(cfg))
            else "not_started"
        )
        return effective, AIAssessmentOut(
            status=effective,
            prompt_version=record.prompt_version or AI_PROMPT_VERSION,
            error_message=record.error_message,
            generated_at=record.updated_at,
        )

    if record.status != "completed" or not record.payload_json:
        return "failed", AIAssessmentOut(
            status="failed",
            provider=record.provider,
            model=record.model,
            prompt_version=record.prompt_version,
            error_message=record.error_message or "AI assessment payload was incomplete.",
            generated_at=record.updated_at,
        )

    try:
        payload = AIAssessmentPayload.model_validate(record.payload_json)
    except Exception:
        return "failed", AIAssessmentOut(
            status="failed",
            provider=record.provider,
            model=record.model,
            prompt_version=record.prompt_version,
            error_message="Stored AI assessment payload failed validation.",
        )

    return "completed", AIAssessmentOut(
        status="completed",
        provider=record.provider,
        model=record.model,
        prompt_version=record.prompt_version or AI_PROMPT_VERSION,
        generated_at=record.updated_at,
        performance_explanation=payload.performance_explanation,
        timestamp_observations=payload.timestamp_observations,
        practice_recommendations=payload.practice_recommendations,
        teacher_insights=payload.teacher_insights if include_teacher else None,
    )


def compute_submission_delta(
    current: Submission, prior_submissions: list[Submission]
) -> AttemptDeltaOut | None:
    cur_score = (
        current.overall_comparison_score
        if current.overall_comparison_score is not None
        else (current.analysis.overall_score if current.analysis else None)
    )
    if cur_score is None:
        return None
    for prev in prior_submissions:
        if prev.id == current.id:
            continue
        prev_score = (
            prev.overall_comparison_score
            if prev.overall_comparison_score is not None
            else (prev.analysis.overall_score if prev.analysis else None)
        )
        if prev_score is None:
            continue
        cur_p = current.pitch_accuracy_score if current.pitch_accuracy_score is not None else (current.analysis.pitch_score if current.analysis else None)
        prev_p = prev.pitch_accuracy_score if prev.pitch_accuracy_score is not None else (prev.analysis.pitch_score if prev.analysis else None)
        cur_r = current.rhythm_accuracy_score if current.rhythm_accuracy_score is not None else (current.analysis.rhythm_score if current.analysis else None)
        prev_r = prev.rhythm_accuracy_score if prev.rhythm_accuracy_score is not None else (prev.analysis.rhythm_score if prev.analysis else None)
        cur_t = current.tempo_accuracy_score if current.tempo_accuracy_score is not None else (current.analysis.tempo_score if current.analysis else None)
        prev_t = prev.tempo_accuracy_score if prev.tempo_accuracy_score is not None else (prev.analysis.tempo_score if prev.analysis else None)
        return AttemptDeltaOut(
            previous_id=prev.id,
            previous_attempt_number=prev.attempt_number,
            previous_score=int(prev_score),
            score_delta=int(cur_score) - int(prev_score),
            pitch_delta=(int(cur_p) - int(prev_p)) if (cur_p is not None and prev_p is not None) else None,
            rhythm_delta=(int(cur_r) - int(prev_r)) if (cur_r is not None and prev_r is not None) else None,
            tempo_delta=(int(cur_t) - int(prev_t)) if (cur_t is not None and prev_t is not None) else None,
        )
    return None


def compute_analysis_delta(current: Analysis, prior_analyses: list[Analysis]) -> AttemptDeltaOut | None:
    if current.overall_score is None:
        return None
    for prev in order_prior_solo_candidates(current, prior_analyses):
        if prev.id == current.id or prev.overall_score is None:
            continue
        return AttemptDeltaOut(
            previous_id=prev.id,
            previous_score=int(prev.overall_score),
            score_delta=int(current.overall_score) - int(prev.overall_score),
            pitch_delta=(int(current.pitch_score) - int(prev.pitch_score))
            if (current.pitch_score is not None and prev.pitch_score is not None) else None,
            rhythm_delta=(int(current.rhythm_score) - int(prev.rhythm_score))
            if (current.rhythm_score is not None and prev.rhythm_score is not None) else None,
            tempo_delta=(int(current.tempo_score) - int(prev.tempo_score))
            if (current.tempo_score is not None and prev.tempo_score is not None) else None,
        )
    return None


def order_prior_solo_candidates(current: Analysis, candidates: list[Analysis]) -> list[Analysis]:
    """Order prior standalone analyses, preferring earlier takes of the same recording first."""
    cur_name = (current.file_name or "").strip().lower()
    same_name = [
        p for p in candidates if p.id != current.id and (p.file_name or "").strip().lower() == cur_name and cur_name
    ]
    others = [
        p for p in candidates if p.id != current.id and p not in same_name
    ]
    return same_name + others


async def fetch_prior_solo_analyses(
    db: AsyncSession, analysis: Analysis, limit: int = 8
) -> list[Analysis]:
    """Load prior completed standalone analyses for a user, excluding assignment submissions."""
    linked_submission_analyses = select(Submission.analysis_id).where(Submission.analysis_id.is_not(None))
    stmt = (
        select(Analysis)
        .where(
            Analysis.user_id == analysis.user_id,
            Analysis.id != analysis.id,
            Analysis.status == "completed",
            Analysis.created_at < analysis.created_at,
            ~Analysis.id.in_(linked_submission_analyses),
        )
        .order_by(Analysis.created_at.desc())
        .limit(limit)
    )
    rows = list((await db.execute(stmt)).scalars().all())
    return order_prior_solo_candidates(analysis, rows)


def _build_submission_llm_context(
    sub: Submission,
    prior_subs: list[Submission],
) -> dict[str, Any]:
    comp = sub.comparison_json or {}
    analysis = sub.analysis
    validity = extract_submission_validity(sub).model_dump()
    assignment: Assignment | None = sub.assignment

    if comp:
        scores = {
            "overall_score": comp.get("overall_comparison_score"),
            "pitch_score": comp.get("pitch_accuracy"),
            "rhythm_score": comp.get("rhythm_accuracy"),
            "tempo_score": comp.get("tempo_accuracy"),
            "vocal_stability_score": comp.get("vocal_stability_score"),
        }
        segments = comp.get("difference_segments") or []
        extra_metrics = {
            "mean_abs_cents_diff": comp.get("mean_abs_cents_diff"),
            "pitch_bias": comp.get("pitch_bias"),
            "octave_offset_semitones": comp.get("octave_offset_semitones"),
            "reference_tempo_bpm": comp.get("reference_tempo_bpm"),
            "student_tempo_bpm": comp.get("student_tempo_bpm"),
            "tempo_diff_bpm": comp.get("tempo_diff_bpm"),
            "reference_key": comp.get("reference_key"),
            "student_key": comp.get("student_key"),
            "key_match": comp.get("key_match"),
            "key_mode": comp.get("key_mode") or (assignment.key_mode if assignment else "allow_octave"),
            "detected_transposition_semitones": comp.get("detected_transposition_semitones"),
            "is_transposed": comp.get("is_transposed"),
            "reference_coverage": comp.get("reference_coverage"),
            "duration_seconds": comp.get("student_duration_seconds"),
        }
        mode = "submission_comparison"
    else:
        rj = (analysis.result_json or {}) if analysis else {}
        scores = {
            "overall_score": analysis.overall_score if analysis else 0,
            "pitch_score": analysis.pitch_score if analysis else 0,
            "rhythm_score": analysis.rhythm_score if analysis else 0,
            "tempo_score": analysis.tempo_score if analysis else 0,
            "vocal_stability_score": analysis.vocal_stability_score if analysis else 0,
        }
        segments = rj.get("mistakes") or []
        extra_metrics = {
            "student_tempo_bpm": analysis.tempo_bpm if analysis else None,
            "student_key": analysis.key_detected if analysis else None,
            "octave_shift": analysis.octave_shift if analysis else None,
            "duration_seconds": analysis.duration_seconds if analysis else None,
        }
        mode = "solo"

    prior_summary = []
    for p in prior_subs[:4]:
        if p.id == sub.id:
            continue
        p_score = p.overall_comparison_score if p.overall_comparison_score is not None else (p.analysis.overall_score if p.analysis else None)
        if p_score is None:
            continue
        p_segs = (p.comparison_json or {}).get("difference_segments") or []
        issue_types = sorted({str(s.get("type", "pitch")) for s in p_segs})
        prior_summary.append(
            {
                "attempt_number": p.attempt_number,
                "overall_score": p_score,
                "pitch_score": p.pitch_accuracy_score,
                "rhythm_score": p.rhythm_accuracy_score,
                "tempo_score": p.tempo_accuracy_score,
                "issue_types": issue_types,
            }
        )

    return build_assessment_input(
        mode=mode,
        scores=scores,
        validity=validity,
        segments=segments,
        prior_attempts=prior_summary,
        assignment_title=assignment.title if assignment else None,
        instrument_focus=assignment.practice_class.instrument_focus if (assignment and assignment.practice_class) else None,
        extra_metrics=extra_metrics,
    )


def _build_analysis_llm_context(
    analysis: Analysis,
    prior_analyses: list[Analysis],
) -> dict[str, Any]:
    rj = analysis.result_json or {}
    comp = rj.get("comparison") if isinstance(rj.get("comparison"), dict) else None
    validity = extract_analysis_validity(analysis).model_dump()
    if comp:
        comp_validity = comp.get("validity") or validity
        scores = {
            "overall_score": comp.get("overall_comparison_score"),
            "pitch_score": comp.get("pitch_accuracy"),
            "rhythm_score": comp.get("rhythm_accuracy"),
            "tempo_score": comp.get("tempo_accuracy"),
            "vocal_stability_score": comp.get("vocal_stability_score"),
        }
        segments = comp.get("difference_segments") or []
        extra_metrics = {
            "mean_abs_cents_diff": comp.get("mean_abs_cents_diff"),
            "pitch_bias": comp.get("pitch_bias"),
            "octave_offset_semitones": comp.get("octave_offset_semitones"),
            "reference_tempo_bpm": comp.get("reference_tempo_bpm"),
            "student_tempo_bpm": comp.get("student_tempo_bpm"),
            "tempo_diff_bpm": comp.get("tempo_diff_bpm"),
            "reference_key": comp.get("reference_key"),
            "student_key": comp.get("student_key"),
            "key_match": comp.get("key_match"),
            "key_mode": comp.get("key_mode") or analysis.key_mode or "allow_octave",
            "detected_transposition_semitones": comp.get("detected_transposition_semitones"),
            "is_transposed": comp.get("is_transposed"),
            "reference_coverage": comp.get("reference_coverage"),
            "duration_seconds": comp.get("student_duration_seconds") or analysis.duration_seconds,
        }
        mode = "submission_comparison"
        validity = comp_validity
    else:
        scores = {
            "overall_score": analysis.overall_score or 0,
            "pitch_score": analysis.pitch_score or 0,
            "rhythm_score": analysis.rhythm_score or 0,
            "tempo_score": analysis.tempo_score or 0,
            "vocal_stability_score": analysis.vocal_stability_score or 0,
        }
        segments = rj.get("mistakes") or []
        extra_metrics = {
            "student_tempo_bpm": analysis.tempo_bpm,
            "student_key": analysis.key_detected,
            "key_mode": analysis.key_mode or "allow_octave",
            "octave_shift": analysis.octave_shift,
            "duration_seconds": analysis.duration_seconds,
        }
        mode = "solo"

    prior_summary = []
    for p in prior_analyses[:4]:
        if p.id == analysis.id or p.overall_score is None:
            continue
        p_mistakes = (p.result_json or {}).get("mistakes") or []
        prior_summary.append(
            {
                "overall_score": p.overall_score,
                "pitch_score": p.pitch_score,
                "rhythm_score": p.rhythm_score,
                "tempo_score": p.tempo_score,
                "issue_types": sorted({str(m.get("type", "pitch")) for m in p_mistakes}),
            }
        )

    return build_assessment_input(
        mode=mode,
        scores=scores,
        validity=validity,
        segments=segments,
        prior_attempts=prior_summary,
        extra_metrics=extra_metrics,
    )


def _apply_ai_result(
    record: AIAssessment,
    *,
    status: str,
    input_hash: str,
    provider: str | None,
    model: str | None,
    payload: AIAssessmentPayload | None,
    error_message: str | None,
) -> AIAssessment:
    record.status = status
    record.prompt_version = AI_PROMPT_VERSION
    record.input_hash = input_hash
    record.provider = provider
    record.model = model
    record.payload_json = payload.model_dump() if payload else None
    record.error_message = error_message
    record.updated_at = datetime.now(timezone.utc)
    return record


def _should_reuse_existing(existing: AIAssessment | None, input_hash: str, force: bool) -> bool:
    if not existing:
        return False
    if existing.status in ACTIVE_AI_STATUSES and not _is_stale_ai_job(existing):
        return True
    if (
        not force
        and existing.status == "completed"
        and existing.payload_json
        and existing.input_hash == input_hash
        and existing.prompt_version == AI_PROMPT_VERSION
    ):
        return True
    return False


def _load_submission_context_sync(session: Session, submission_id: str) -> tuple[Submission | None, dict[str, Any] | None, str | None]:
    sub = session.execute(
        select(Submission).where(Submission.id == uuid.UUID(submission_id))
    ).scalar_one_or_none()
    if not sub or sub.status not in ("analyzed", "reviewed"):
        return None, None, None
    prior_subs = (
        session.execute(
            select(Submission)
            .where(
                Submission.assignment_id == sub.assignment_id,
                Submission.student_id == sub.student_id,
                Submission.id != sub.id,
                Submission.status.in_(["analyzed", "reviewed"]),
            )
            .order_by(Submission.attempt_number.desc())
            .limit(5)
        )
    ).scalars().all()
    context = _build_submission_llm_context(sub, list(prior_subs))
    return sub, context, compute_input_hash(context, include_teacher=True)


def _load_analysis_context_sync(session: Session, analysis_id: str) -> tuple[Analysis | None, dict[str, Any] | None, str | None]:
    analysis = session.execute(
        select(Analysis).where(Analysis.id == uuid.UUID(analysis_id))
    ).scalar_one_or_none()
    if not analysis or analysis.status != "completed":
        return None, None, None
    linked_submission_analyses = select(Submission.analysis_id).where(Submission.analysis_id.is_not(None))
    prior_raw = list(
        (
            session.execute(
                select(Analysis)
                .where(
                    Analysis.user_id == analysis.user_id,
                    Analysis.id != analysis.id,
                    Analysis.status == "completed",
                    Analysis.created_at < analysis.created_at,
                    ~Analysis.id.in_(linked_submission_analyses),
                )
                .order_by(Analysis.created_at.desc())
                .limit(8)
            )
        ).scalars().all()
    )
    prior_analyses = order_prior_solo_candidates(analysis, prior_raw)
    context = _build_analysis_llm_context(analysis, prior_analyses)
    return analysis, context, compute_input_hash(context, include_teacher=False)


def enqueue_submission_ai_assessment_sync(
    session: Session, submission_id: str, *, force: bool = False
) -> tuple[AIAssessment | None, bool]:
    sub, context, input_hash = _load_submission_context_sync(session, submission_id)
    if not sub or context is None or input_hash is None:
        return None, False

    cfg = get_settings()
    existing = session.execute(
        select(AIAssessment).where(AIAssessment.submission_id == sub.id)
    ).scalar_one_or_none()

    if not is_llm_configured(cfg):
        rec = existing or AIAssessment(submission_id=sub.id)
        if not existing:
            session.add(rec)
        if rec.status != "completed":
            rec.status = "unavailable"
            rec.prompt_version = AI_PROMPT_VERSION
            rec.input_hash = input_hash
            rec.error_message = "No LLM provider API keys configured"
            rec.updated_at = datetime.now(timezone.utc)
            session.commit()
        return rec, False

    if _should_reuse_existing(existing, input_hash, force):
        return existing, False

    rec = existing or AIAssessment(submission_id=sub.id)
    if not existing:
        session.add(rec)
    rec.status = "queued"
    rec.prompt_version = AI_PROMPT_VERSION
    rec.input_hash = input_hash
    rec.error_message = None
    rec.updated_at = datetime.now(timezone.utc)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        winner = session.execute(
            select(AIAssessment).where(AIAssessment.submission_id == sub.id)
        ).scalar_one_or_none()
        return winner, False
    return rec, True


def enqueue_analysis_ai_assessment_sync(
    session: Session, analysis_id: str, *, force: bool = False
) -> tuple[AIAssessment | None, bool]:
    analysis, context, input_hash = _load_analysis_context_sync(session, analysis_id)
    if not analysis or context is None or input_hash is None:
        return None, False

    cfg = get_settings()
    existing = session.execute(
        select(AIAssessment).where(AIAssessment.analysis_id == analysis.id)
    ).scalar_one_or_none()

    if not is_llm_configured(cfg):
        rec = existing or AIAssessment(analysis_id=analysis.id)
        if not existing:
            session.add(rec)
        if rec.status != "completed":
            rec.status = "unavailable"
            rec.prompt_version = AI_PROMPT_VERSION
            rec.input_hash = input_hash
            rec.error_message = "No LLM provider API keys configured"
            rec.updated_at = datetime.now(timezone.utc)
            session.commit()
        return rec, False

    if _should_reuse_existing(existing, input_hash, force):
        return existing, False

    rec = existing or AIAssessment(analysis_id=analysis.id)
    if not existing:
        session.add(rec)
    rec.status = "queued"
    rec.prompt_version = AI_PROMPT_VERSION
    rec.input_hash = input_hash
    rec.error_message = None
    rec.updated_at = datetime.now(timezone.utc)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        winner = session.execute(
            select(AIAssessment).where(AIAssessment.analysis_id == analysis.id)
        ).scalar_one_or_none()
        return winner, False
    return rec, True


def generate_submission_ai_assessment_sync(
    session: Session, submission_id: str, *, force: bool = False
) -> AIAssessment | None:
    with _get_target_lock("submission", str(submission_id)):
        sub, context, input_hash = _load_submission_context_sync(session, submission_id)
        if not sub or context is None or input_hash is None:
            return None

        existing = session.execute(
            select(AIAssessment).where(AIAssessment.submission_id == sub.id)
        ).scalar_one_or_none()
        if (
            existing
            and not force
            and existing.status == "completed"
            and existing.payload_json
            and existing.input_hash == input_hash
            and existing.prompt_version == AI_PROMPT_VERSION
        ):
            return existing
        if existing and existing.status == "processing" and not _is_stale_ai_job(existing):
            return existing

        record = existing or AIAssessment(submission_id=sub.id)
        if not existing:
            session.add(record)
        record.status = "processing"
        record.prompt_version = AI_PROMPT_VERSION
        record.input_hash = input_hash
        record.error_message = None
        record.updated_at = datetime.now(timezone.utc)
        try:
            session.commit()
        except IntegrityError:
            session.rollback()
            record = session.execute(
                select(AIAssessment).where(AIAssessment.submission_id == sub.id)
            ).scalar_one_or_none()
            if not record:
                return None
            if record.status == "processing" and not _is_stale_ai_job(record):
                return record
            record.status = "processing"
            record.prompt_version = AI_PROMPT_VERSION
            record.input_hash = input_hash
            record.error_message = None
            record.updated_at = datetime.now(timezone.utc)
            session.commit()

        try:
            status, provider, model, payload, err = generate_structured_ai_assessment(
                context, include_teacher=True, settings=get_settings()
            )
            _apply_ai_result(
                record,
                status=status,
                input_hash=input_hash,
                provider=provider,
                model=model,
                payload=payload,
                error_message=err,
            )
        except Exception as exc:
            logger.exception("Unexpected AI assessment failure for submission %s: %s", submission_id, exc)
            _apply_ai_result(
                record,
                status="failed",
                input_hash=input_hash,
                provider=None,
                model=None,
                payload=None,
                error_message=str(exc)[:500],
            )
        session.commit()
        return record


def generate_analysis_ai_assessment_sync(
    session: Session, analysis_id: str, *, force: bool = False
) -> AIAssessment | None:
    with _get_target_lock("analysis", str(analysis_id)):
        analysis, context, input_hash = _load_analysis_context_sync(session, analysis_id)
        if not analysis or context is None or input_hash is None:
            return None

        existing = session.execute(
            select(AIAssessment).where(AIAssessment.analysis_id == analysis.id)
        ).scalar_one_or_none()
        if (
            existing
            and not force
            and existing.status == "completed"
            and existing.payload_json
            and existing.input_hash == input_hash
            and existing.prompt_version == AI_PROMPT_VERSION
        ):
            return existing
        if existing and existing.status == "processing" and not _is_stale_ai_job(existing):
            return existing

        record = existing or AIAssessment(analysis_id=analysis.id)
        if not existing:
            session.add(record)
        record.status = "processing"
        record.prompt_version = AI_PROMPT_VERSION
        record.input_hash = input_hash
        record.error_message = None
        record.updated_at = datetime.now(timezone.utc)
        try:
            session.commit()
        except IntegrityError:
            session.rollback()
            record = session.execute(
                select(AIAssessment).where(AIAssessment.analysis_id == analysis.id)
            ).scalar_one_or_none()
            if not record:
                return None
            if record.status == "processing" and not _is_stale_ai_job(record):
                return record
            record.status = "processing"
            record.prompt_version = AI_PROMPT_VERSION
            record.input_hash = input_hash
            record.error_message = None
            record.updated_at = datetime.now(timezone.utc)
            session.commit()

        try:
            status, provider, model, payload, err = generate_structured_ai_assessment(
                context, include_teacher=False, settings=get_settings()
            )
            _apply_ai_result(
                record,
                status=status,
                input_hash=input_hash,
                provider=provider,
                model=model,
                payload=payload,
                error_message=err,
            )
            if status == "completed" and analysis.feedback:
                analysis.feedback.llm_generated = True
        except Exception as exc:
            logger.exception("Unexpected AI assessment failure for analysis %s: %s", analysis_id, exc)
            _apply_ai_result(
                record,
                status="failed",
                input_hash=input_hash,
                provider=None,
                model=None,
                payload=None,
                error_message=str(exc)[:500],
            )
        session.commit()
        return record


async def request_submission_ai_assessment_async(
    db: AsyncSession, sub: Submission, *, force: bool = False
) -> tuple[AIAssessment | None, bool]:
    """Atomically claim/queue AI interpretation for a submission without duplicating in-flight jobs."""
    if sub.status not in ("analyzed", "reviewed"):
        return None, False

    prior_subs = (
        await db.execute(
            select(Submission)
            .where(
                Submission.assignment_id == sub.assignment_id,
                Submission.student_id == sub.student_id,
                Submission.id != sub.id,
                Submission.status.in_(["analyzed", "reviewed"]),
            )
            .order_by(Submission.attempt_number.desc())
            .limit(5)
        )
    ).scalars().all()
    context = _build_submission_llm_context(sub, list(prior_subs))
    input_hash = compute_input_hash(context, include_teacher=True)

    cfg = get_settings()
    existing = (
        await db.execute(select(AIAssessment).where(AIAssessment.submission_id == sub.id))
    ).scalar_one_or_none()

    if not is_llm_configured(cfg):
        return existing, False

    if _should_reuse_existing(existing, input_hash, force):
        return existing, False

    from datetime import timedelta

    now = datetime.now(timezone.utc)
    stale_cutoff = now - timedelta(seconds=STALE_AI_JOB_SECONDS)

    if existing:
        upd = await db.execute(
            update(AIAssessment)
            .where(
                AIAssessment.id == existing.id,
                or_(
                    AIAssessment.status.notin_(ACTIVE_AI_STATUSES),
                    AIAssessment.updated_at < stale_cutoff,
                ),
            )
            .values(
                status="queued",
                prompt_version=AI_PROMPT_VERSION,
                input_hash=input_hash,
                error_message=None,
                updated_at=now,
            )
            .execution_options(synchronize_session=False)
        )
        await db.commit()
        refreshed = (
            await db.execute(
                select(AIAssessment)
                .where(AIAssessment.id == existing.id)
                .execution_options(populate_existing=True)
            )
        ).scalar_one_or_none()
        return refreshed, bool(upd.rowcount and upd.rowcount > 0)

    sub_id = sub.id
    record = AIAssessment(
        submission_id=sub_id,
        status="queued",
        prompt_version=AI_PROMPT_VERSION,
        input_hash=input_hash,
        updated_at=now,
    )
    try:
        async with db.begin_nested():
            db.add(record)
            await db.flush()
        await db.commit()
        return record, True
    except IntegrityError:
        winner = (
            await db.execute(select(AIAssessment).where(AIAssessment.submission_id == sub_id))
        ).scalar_one_or_none()
        return winner, False


async def request_analysis_ai_assessment_async(
    db: AsyncSession, analysis: Analysis, *, force: bool = False
) -> tuple[AIAssessment | None, bool]:
    """Atomically claim/queue AI interpretation for a solo analysis without duplicating in-flight jobs."""
    if analysis.status != "completed":
        return None, False

    analysis_id = analysis.id
    prior_analyses = (
        await db.execute(
            select(Analysis)
            .where(
                Analysis.user_id == analysis.user_id,
                Analysis.id != analysis_id,
                Analysis.status == "completed",
            )
            .order_by(Analysis.created_at.desc())
            .limit(5)
        )
    ).scalars().all()
    context = _build_analysis_llm_context(analysis, list(prior_analyses))
    input_hash = compute_input_hash(context, include_teacher=False)

    cfg = get_settings()
    existing = (
        await db.execute(select(AIAssessment).where(AIAssessment.analysis_id == analysis_id))
    ).scalar_one_or_none()

    if not is_llm_configured(cfg):
        return existing, False

    if _should_reuse_existing(existing, input_hash, force):
        return existing, False

    from datetime import timedelta

    now = datetime.now(timezone.utc)
    stale_cutoff = now - timedelta(seconds=STALE_AI_JOB_SECONDS)

    if existing:
        upd = await db.execute(
            update(AIAssessment)
            .where(
                AIAssessment.id == existing.id,
                or_(
                    AIAssessment.status.notin_(ACTIVE_AI_STATUSES),
                    AIAssessment.updated_at < stale_cutoff,
                ),
            )
            .values(
                status="queued",
                prompt_version=AI_PROMPT_VERSION,
                input_hash=input_hash,
                error_message=None,
                updated_at=now,
            )
            .execution_options(synchronize_session=False)
        )
        await db.commit()
        refreshed = (
            await db.execute(
                select(AIAssessment)
                .where(AIAssessment.id == existing.id)
                .execution_options(populate_existing=True)
            )
        ).scalar_one_or_none()
        return refreshed, bool(upd.rowcount and upd.rowcount > 0)

    record = AIAssessment(
        analysis_id=analysis_id,
        status="queued",
        prompt_version=AI_PROMPT_VERSION,
        input_hash=input_hash,
        updated_at=now,
    )
    try:
        async with db.begin_nested():
            db.add(record)
            await db.flush()
        await db.commit()
        return record, True
    except IntegrityError:
        winner = (
            await db.execute(select(AIAssessment).where(AIAssessment.analysis_id == analysis_id))
        ).scalar_one_or_none()
        return winner, False


def _downsample_series(items: list[dict] | None, max_len: int = 180) -> list[dict]:
    """Uniformly stride-sample series points so dashboard charts span the full recording cleanly."""
    if not items:
        return []
    if len(items) <= max_len:
        return list(items)
    step = len(items) / max_len
    return [items[min(len(items) - 1, int(i * step))] for i in range(max_len)]


async def build_student_latest_assessment(
    db: AsyncSession, user_id: uuid.UUID
) -> StudentLatestAssessmentOut | None:
    """Return the student's latest analyzed performance (assignment comparison or solo) for dashboard."""
    latest_sub = (
        await db.execute(
            select(Submission)
            .where(
                Submission.student_id == user_id,
                Submission.status.in_(["analyzed", "reviewed"]),
            )
            .order_by(Submission.submitted_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()

    latest_analysis = (
        await db.execute(
            select(Analysis)
            .where(Analysis.user_id == user_id, Analysis.status == "completed")
            .order_by(Analysis.created_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()

    use_submission = False
    if latest_sub and latest_analysis:
        sub_ts = _ensure_aware(latest_sub.submitted_at)
        ana_ts = _ensure_aware(latest_analysis.created_at)
        if latest_sub.analysis_id == latest_analysis.id or (sub_ts and ana_ts and sub_ts >= ana_ts):
            use_submission = True
    elif latest_sub:
        use_submission = True

    if use_submission and latest_sub:
        prior_subs = (
            await db.execute(
                select(Submission)
                .where(
                    Submission.assignment_id == latest_sub.assignment_id,
                    Submission.student_id == user_id,
                    Submission.id != latest_sub.id,
                    Submission.status.in_(["analyzed", "reviewed"]),
                )
                .order_by(Submission.attempt_number.desc())
                .limit(3)
            )
        ).scalars().all()
        comp = latest_sub.comparison_json or {}
        ana = latest_sub.analysis
        validity = extract_submission_validity(latest_sub)
        delta = compute_submission_delta(latest_sub, list(prior_subs))
        ai_status, ai_payload = serialize_ai_assessment(
            latest_sub.ai_assessment, include_teacher=False
        )
        segments = (
            comp.get("difference_segments")
            or ((ana.result_json or {}).get("mistakes") if ana else [])
            or []
        )
        overall = (
            latest_sub.overall_comparison_score
            if latest_sub.overall_comparison_score is not None
            else (ana.overall_score or 0 if ana else 0)
        )
        pitch = (
            latest_sub.pitch_accuracy_score
            if latest_sub.pitch_accuracy_score is not None
            else (ana.pitch_score or 0 if ana else 0)
        )
        rhythm = (
            latest_sub.rhythm_accuracy_score
            if latest_sub.rhythm_accuracy_score is not None
            else (ana.rhythm_score or 0 if ana else 0)
        )
        tempo = (
            latest_sub.tempo_accuracy_score
            if latest_sub.tempo_accuracy_score is not None
            else (ana.tempo_score or 0 if ana else 0)
        )
        vs = (
            comp.get("vocal_stability_score")
            if comp.get("vocal_stability_score") is not None
            else (ana.vocal_stability_score if ana else None)
        )
        rj = (ana.result_json or {}) if ana else {}
        return StudentLatestAssessmentOut(
            source_type="submission",
            source_id=latest_sub.id,
            title=latest_sub.assignment.title if latest_sub.assignment else latest_sub.file_name,
            subtitle=(
                f"Attempt #{latest_sub.attempt_number}"
                + (
                    f" · {latest_sub.assignment.practice_class.name}"
                    if latest_sub.assignment and latest_sub.assignment.practice_class
                    else ""
                )
            ),
            recorded_at=latest_sub.submitted_at,
            overall_score=int(overall),
            pitch_score=int(pitch),
            rhythm_score=int(rhythm),
            tempo_score=int(tempo),
            vocal_stability_score=int(vs) if (vs is not None and validity.vocal_stability_valid) else None,
            key_detected=(comp.get("student_key") or (ana.key_detected if ana else None)) if validity.key_valid else None,
            reference_key=comp.get("reference_key") if validity.key_valid else None,
            key_match=comp.get("key_match") if validity.key_valid else None,
            validity=validity,
            attempt_delta=delta,
            flagged_timestamps=list(segments[:4]),
            ai_assessment_status=ai_status,
            ai_assessment=ai_payload,
            detail_url=f"/submissions/{latest_sub.id}",
            reference_duration_seconds=comp.get("reference_duration_seconds"),
            student_duration_seconds=comp.get("student_duration_seconds")
            or (ana.duration_seconds if ana else None),
            difference_segments=list(comp.get("difference_segments") or []),
            aligned_pitch_comparison=_downsample_series(comp.get("aligned_pitch_comparison"), 220),
            reference_waveform=_downsample_series(comp.get("reference_waveform"), 120),
            student_waveform=_downsample_series(
                comp.get("student_waveform") or rj.get("waveform_data"), 120
            ),
            pitch_data=_downsample_series(rj.get("pitch_data"), 220),
            mistakes=list(rj.get("mistakes") or []),
        )

    if latest_analysis:
        prior_analyses = (
            await db.execute(
                select(Analysis)
                .where(
                    Analysis.user_id == user_id,
                    Analysis.id != latest_analysis.id,
                    Analysis.status == "completed",
                )
                .order_by(Analysis.created_at.desc())
                .limit(3)
            )
        ).scalars().all()
        rj = latest_analysis.result_json or {}
        validity = extract_analysis_validity(latest_analysis)
        delta = compute_analysis_delta(latest_analysis, list(prior_analyses))
        ai_status, ai_payload = serialize_ai_assessment(
            latest_analysis.ai_assessment, include_teacher=False
        )
        return StudentLatestAssessmentOut(
            source_type="solo",
            source_id=latest_analysis.id,
            title=latest_analysis.file_name,
            subtitle="Solo practice recording",
            recorded_at=latest_analysis.created_at,
            overall_score=int(latest_analysis.overall_score or 0),
            pitch_score=int(latest_analysis.pitch_score or 0),
            rhythm_score=int(latest_analysis.rhythm_score or 0),
            tempo_score=int(latest_analysis.tempo_score or 0),
            vocal_stability_score=int(latest_analysis.vocal_stability_score or 0)
            if validity.vocal_stability_valid
            else None,
            key_detected=latest_analysis.key_detected if validity.key_valid else None,
            reference_key=None,
            key_match=None,
            validity=validity,
            attempt_delta=delta,
            flagged_timestamps=list((rj.get("mistakes") or [])[:4]),
            ai_assessment_status=ai_status,
            ai_assessment=ai_payload,
            detail_url=f"/results/{latest_analysis.id}",
            student_duration_seconds=latest_analysis.duration_seconds,
            student_waveform=_downsample_series(rj.get("waveform_data"), 120),
            pitch_data=_downsample_series(rj.get("pitch_data"), 220),
            mistakes=list(rj.get("mistakes") or []),
        )

    return None


def build_teacher_assessment_cards(
    subs: list[Submission],
) -> list[TeacherStudentAssessmentCardOut]:
    """Assemble teacher-scoped student assessment overview cards ordered by attention need & recency."""
    analyzed = [s for s in subs if s.status in ("analyzed", "reviewed")]
    if not analyzed:
        return []

    by_student_assignment: dict[tuple[uuid.UUID, uuid.UUID], list[Submission]] = {}
    for s in analyzed:
        by_student_assignment.setdefault((s.student_id, s.assignment_id), []).append(s)
    for grp in by_student_assignment.values():
        grp.sort(key=lambda item: item.attempt_number, reverse=True)

    cards: list[TeacherStudentAssessmentCardOut] = []
    # Deduplicate to latest submission per student+assignment on the dashboard summary
    for (stu_id, _asg_id), grp in by_student_assignment.items():
        latest = grp[0]
        prior = grp[1:]
        delta = compute_submission_delta(latest, prior)
        ai_status, ai_payload = serialize_ai_assessment(
            latest.ai_assessment, include_teacher=True
        )
        comp = latest.comparison_json or {}
        ana = latest.analysis
        overall = (
            latest.overall_comparison_score
            if latest.overall_comparison_score is not None
            else (ana.overall_score if ana else None)
        )
        pitch = (
            latest.pitch_accuracy_score
            if latest.pitch_accuracy_score is not None
            else (ana.pitch_score if ana else None)
        )
        rhythm = (
            latest.rhythm_accuracy_score
            if latest.rhythm_accuracy_score is not None
            else (ana.rhythm_score if ana else None)
        )
        tempo = (
            latest.tempo_accuracy_score
            if latest.tempo_accuracy_score is not None
            else (ana.tempo_score if ana else None)
        )

        # Deterministic + AI attention reasons
        reasons: list[str] = []
        if overall is not None and overall < 65:
            reasons.append(f"Low overall match ({overall}%)")
        if pitch is not None and pitch < 65:
            reasons.append(f"Pitch accuracy {pitch}%")
        if rhythm is not None and rhythm < 65:
            reasons.append(f"Rhythm accuracy {rhythm}%")
        if delta and delta.score_delta <= -8:
            reasons.append(f"Score dropped {abs(delta.score_delta)}% vs attempt #{delta.previous_attempt_number}")
        ti = ai_payload.teacher_insights if ai_payload else None
        if ti and ti.attention_needed and ti.attention_reason:
            if ti.attention_reason not in reasons:
                reasons.append(ti.attention_reason)

        # Detect recurring issue types across student attempts on this assignment
        issue_counts: dict[str, int] = {}
        for att in grp:
            segs = (att.comparison_json or {}).get("difference_segments") or []
            for t in {str(seg.get("type", "pitch")) for seg in segs}:
                issue_counts[t] = issue_counts.get(t, 0) + 1
        recurring = list(ti.recurring_issues) if (ti and ti.recurring_issues) else []
        if not recurring and len(grp) >= 2:
            for t, cnt in issue_counts.items():
                if cnt >= 2:
                    recurring.append(f"Recurring {t} drift across {cnt} attempts")

        segs = (
            comp.get("difference_segments")
            or ((ana.result_json or {}).get("mistakes") if ana else [])
            or []
        )
        cards.append(
            TeacherStudentAssessmentCardOut(
                submission_id=latest.id,
                assignment_id=latest.assignment_id,
                assignment_title=latest.assignment.title if latest.assignment else latest.file_name,
                class_name=(
                    latest.assignment.practice_class.name
                    if latest.assignment and latest.assignment.practice_class
                    else None
                ),
                student_id=stu_id,
                student_name=latest.student.name if latest.student else "Student",
                attempt_number=latest.attempt_number,
                submitted_at=latest.submitted_at,
                review_status=latest.review_status,
                overall_score=int(overall) if overall is not None else None,
                pitch_score=int(pitch) if pitch is not None else None,
                rhythm_score=int(rhythm) if rhythm is not None else None,
                tempo_score=int(tempo) if tempo is not None else None,
                attempt_delta=delta,
                needs_attention=bool(reasons or (ti and ti.attention_needed)),
                attention_reasons=reasons[:3],
                recurring_issues=recurring[:4],
                flagged_timestamps=list(segs[:3]),
                ai_assessment_status=ai_status,
                ai_assessment=ai_payload,
            )
        )

    cards.sort(key=lambda c: (not c.needs_attention, -(_ensure_aware(c.submitted_at).timestamp() if c.submitted_at else 0.0)))
    return cards[:8]
