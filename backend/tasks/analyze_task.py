"""
Celery tasks that run the audio analysis pipeline (personal analyses,
teacher reference tracks, and student assignment submissions with comparison).
"""
from __future__ import annotations

import logging
import os
import re
import time
import uuid

from sqlalchemy import create_engine, delete, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import NullPool

import pipeline.numpy_compat  # noqa: F401
from app.config import get_settings
from app.models.analysis import Analysis, AnalysisFeedback, AnalysisTimestamp
from app.models.education import Assignment, ReferenceTrack, Submission

from .celery_app import celery_app

logger = logging.getLogger("audiocoach.task")
settings = get_settings()

sync_url = settings.database_url.replace("+asyncpg", "").replace("postgresql://", "postgresql+psycopg2://")
if sync_url.startswith("postgres://"):
    sync_url = sync_url.replace("postgres://", "postgresql+psycopg2://", 1)
elif "+asyncpg" not in settings.database_url and "postgresql://" in settings.database_url:
    sync_url = settings.database_url.replace("postgresql://", "postgresql+psycopg2://")
if sync_url.startswith("sqlite+aiosqlite://"):
    sync_url = sync_url.replace("sqlite+aiosqlite://", "sqlite://")
if "postgresql" in sync_url:
    sync_url = re.sub(r"([?&])ssl=([^&]+)", r"\1sslmode=\2", sync_url)

_engine_kwargs: dict = {}
if "postgresql" in sync_url:
    if os.getenv("CLOUD_RUN_EXECUTION"):
        _engine_kwargs["poolclass"] = NullPool
    else:
        _engine_kwargs["pool_pre_ping"] = True

sync_engine = create_engine(sync_url, **_engine_kwargs)
SyncSession = sessionmaker(bind=sync_engine)


def dispose_sync_engine() -> None:
    """Close open DB connections cleanly when a short-lived Cloud Run Job exits."""
    sync_engine.dispose()


def is_cloud_run_execution() -> bool:
    return bool(os.getenv("CLOUD_RUN_EXECUTION")) or get_settings().effective_task_runner == "cloud_run_job"


def to_native(obj):
    """Recursively convert numpy scalars/arrays to plain Python types so the
    result dict can be JSON-serialized by the DB driver."""
    import numpy as np

    if isinstance(obj, dict):
        return {k: to_native(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [to_native(v) for v in obj]
    if isinstance(obj, np.ndarray):
        return [to_native(v) for v in obj.tolist()]
    if isinstance(obj, np.bool_):
        return bool(obj)
    if isinstance(obj, np.integer):
        return int(obj)
    if isinstance(obj, np.floating):
        return float(obj)
    return obj


def _populate_analysis_from_result(session, analysis: Analysis, result: dict) -> None:
    analysis.status = "completed"
    analysis.error_message = None
    analysis.overall_score = result["overall_score"]
    analysis.pitch_score = result["pitch_score"]
    analysis.rhythm_score = result["rhythm_score"]
    analysis.tempo_score = result["tempo_score"]
    analysis.vocal_stability_score = result.get("vocal_stability_score", 0)
    analysis.key_detected = result.get("key_detected")
    analysis.octave_shift = result.get("octave_shift", 0)
    analysis.tempo_bpm = result.get("tempo_bpm")
    analysis.quality_warning = result.get("quality_warning", False)
    analysis.snr_db = result.get("snr_db")
    analysis.duration_seconds = result.get("duration_seconds")
    analysis.processing_time_seconds = result.get("processing_time_seconds")
    analysis.result_json = result

    # Replace timestamps idempotently so retries cannot duplicate markers
    session.execute(delete(AnalysisTimestamp).where(AnalysisTimestamp.analysis_id == analysis.id))
    for m in result.get("mistakes", []):
        session.add(AnalysisTimestamp(
            analysis_id=analysis.id,
            time_seconds=m["time_seconds"],
            issue_type=m["type"],
            severity=m["severity"],
            description=m["description"],
        ))

    existing_fb = session.execute(
        select(AnalysisFeedback).where(AnalysisFeedback.analysis_id == analysis.id)
    ).scalar_one_or_none()
    if existing_fb:
        existing_fb.beginner_text = result.get("feedback_beginner", "")
        existing_fb.musician_text = result.get("feedback_musician", "")
    else:
        session.add(AnalysisFeedback(
            analysis_id=analysis.id,
            beginner_text=result.get("feedback_beginner", ""),
            musician_text=result.get("feedback_musician", ""),
        ))


def _run_or_dispatch_analysis_ai(session, analysis_id: str, *, inline: bool) -> None:
    try:
        from app.services.assessment_builder import enqueue_analysis_ai_assessment_sync

        _, should_dispatch = enqueue_analysis_ai_assessment_sync(session, analysis_id)
        if not should_dispatch:
            return
        if inline:
            process_analysis_ai_assessment(analysis_id, force=False)
        else:
            dispatch_ai_assessment(kind="analysis", target_id=analysis_id)
    except Exception as ai_exc:
        # AI interpretation failure must never revert deterministic DSP completion
        logger.warning("AI interpretation step failed cleanly for analysis %s: %s", analysis_id, ai_exc)


def process_analysis(
    analysis_id: str,
    storage_key: str,
    reference_storage_key: str | None = None,
    reference_file_name: str | None = None,
    key_mode: str | None = None,
    *,
    run_ai_inline: bool | None = None,
) -> dict:
    """Core analysis execution used by Cloud Run Jobs, Celery, and BackgroundTasks."""
    import pipeline
    from app.services.storage import get_file_path_info_sync
    from pipeline.compare import compare_to_reference

    parsed_id = uuid.UUID(str(analysis_id))
    inline_ai = is_cloud_run_execution() if run_ai_inline is None else run_ai_inline
    session = SyncSession()
    file_path = None
    is_temp = False
    ref_file_path = None
    ref_is_temp = False

    try:
        analysis = None
        for _ in range(5):
            analysis = session.execute(
                select(Analysis).where(Analysis.id == parsed_id)
            ).scalar_one_or_none()
            if analysis:
                break
            time.sleep(0.5)

        if not analysis:
            raise ValueError(f"Analysis record {analysis_id} not found in database")

        if analysis.status == "completed" and analysis.result_json:
            logger.info("Analysis %s already completed; skipping duplicate DSP execution", analysis_id)
            _run_or_dispatch_analysis_ai(session, analysis_id, inline=inline_ai)
            return {"status": "completed", "score": analysis.overall_score, "idempotent_skip": True}

        effective_key_mode = key_mode or analysis.key_mode or "allow_octave"
        analysis.key_mode = effective_key_mode

        file_path, is_temp = get_file_path_info_sync(storage_key)

        logger.info("Running pipeline on %s", file_path)
        result = to_native(pipeline.analyze(file_path))
        result["key_mode"] = effective_key_mode

        if reference_storage_key:
            ref_file_path, ref_is_temp = get_file_path_info_sync(reference_storage_key)
            ref_result = to_native(pipeline.analyze(ref_file_path))
            comparison = to_native(
                compare_to_reference(ref_result, result, key_mode=effective_key_mode)
            )
            result["comparison"] = comparison
            if reference_file_name:
                result["reference_file_name"] = reference_file_name

        _populate_analysis_from_result(session, analysis, result)
        session.commit()
        logger.info("Analysis %s completed: score=%d", analysis_id, result["overall_score"])
        _run_or_dispatch_analysis_ai(session, analysis_id, inline=inline_ai)
        return {"status": "completed", "score": result["overall_score"]}

    except Exception as e:
        logger.exception("Analysis %s failed: %s", analysis_id, e)
        try:
            session.rollback()
        except Exception:
            pass

        try:
            with SyncSession() as err_session:
                err_analysis = err_session.execute(
                    select(Analysis).where(Analysis.id == uuid.UUID(analysis_id))
                ).scalar_one_or_none()
                if err_analysis:
                    err_analysis.status = "failed"
                    err_analysis.error_message = str(e)[:500]
                    err_session.commit()
                    logger.info("Updated analysis %s to failed: %s", analysis_id, err_analysis.error_message)
        except Exception as save_err:
            logger.exception("Failed to save error status for analysis %s: %s", analysis_id, save_err)
        raise
    finally:
        session.close()
        for p, tmp in [(file_path, is_temp), (ref_file_path, ref_is_temp)]:
            if tmp and p and os.path.exists(p):
                try:
                    os.remove(p)
                except Exception:
                    pass


def process_reference_track(track_id: str, storage_key: str) -> dict:
    """Analyze a teacher's uploaded reference track so student submissions can compare against it."""
    import pipeline
    from app.services.storage import get_file_path_info_sync

    parsed_id = uuid.UUID(str(track_id))
    session = SyncSession()
    file_path = None
    is_temp = False

    try:
        track = None
        for _ in range(5):
            track = session.execute(
                select(ReferenceTrack).where(ReferenceTrack.id == parsed_id)
            ).scalar_one_or_none()
            if track:
                break
            time.sleep(0.3)

        if not track:
            raise ValueError(f"ReferenceTrack {track_id} not found")

        if track.analysis_status == "completed" and track.analysis_json:
            logger.info("Reference track %s already analyzed; skipping duplicate execution", track_id)
            return {"status": "completed", "idempotent_skip": True}

        file_path, is_temp = get_file_path_info_sync(storage_key)
        result = to_native(pipeline.analyze(file_path))

        track.analysis_status = "completed"
        track.analysis_error = None
        track.duration_seconds = result.get("duration_seconds")
        track.key_detected = result.get("key_detected")
        track.tempo_bpm = result.get("tempo_bpm")
        track.analysis_json = result
        session.commit()
        logger.info("Reference track %s analyzed successfully", track_id)
        return {"status": "completed"}

    except Exception as e:
        logger.exception("Reference track %s analysis failed: %s", track_id, e)
        try:
            session.rollback()
        except Exception:
            pass
        try:
            with SyncSession() as err_session:
                err_track = err_session.execute(
                    select(ReferenceTrack).where(ReferenceTrack.id == uuid.UUID(track_id))
                ).scalar_one_or_none()
                if err_track:
                    err_track.analysis_status = "failed"
                    err_track.analysis_error = str(e)[:500]
                    err_session.commit()
        except Exception:
            pass
        raise
    finally:
        session.close()
        if is_temp and file_path and os.path.exists(file_path):
            try:
                os.remove(file_path)
            except Exception:
                pass


def _run_or_dispatch_submission_ai(session, submission_id: str, *, inline: bool) -> None:
    try:
        from app.services.assessment_builder import enqueue_submission_ai_assessment_sync

        _, should_dispatch = enqueue_submission_ai_assessment_sync(session, submission_id)
        if not should_dispatch:
            return
        if inline:
            process_submission_ai_assessment(submission_id, force=False)
        else:
            dispatch_ai_assessment(kind="submission", target_id=submission_id)
    except Exception as ai_exc:
        logger.warning("AI interpretation step failed cleanly for submission %s: %s", submission_id, ai_exc)


def process_submission_analysis(submission_id: str, *, run_ai_inline: bool | None = None) -> dict:
    """Run personal analysis on student submission AND compare against assignment reference track."""
    import pipeline
    from app.services.storage import get_file_path_info_sync
    from pipeline.compare import compare_to_reference

    parsed_id = uuid.UUID(str(submission_id))
    inline_ai = is_cloud_run_execution() if run_ai_inline is None else run_ai_inline
    session = SyncSession()
    stu_file_path = None
    stu_is_temp = False
    ref_file_path = None
    ref_is_temp = False

    try:
        sub = None
        for _ in range(5):
            sub = session.execute(
                select(Submission).where(Submission.id == parsed_id)
            ).scalar_one_or_none()
            if sub:
                break
            time.sleep(0.3)

        if not sub:
            raise ValueError(f"Submission {submission_id} not found")

        if sub.status in ("analyzed", "reviewed") and (
            sub.comparison_json or (sub.analysis and sub.analysis.status == "completed")
        ):
            logger.info("Submission %s already analyzed; skipping duplicate DSP execution", submission_id)
            _run_or_dispatch_submission_ai(session, submission_id, inline=inline_ai)
            return {"status": sub.status, "score": sub.overall_comparison_score, "idempotent_skip": True}

        stu_file_path, stu_is_temp = get_file_path_info_sync(sub.storage_key)
        stu_result = to_native(pipeline.analyze(stu_file_path))

        if sub.analysis_id:
            analysis = session.execute(
                select(Analysis).where(Analysis.id == sub.analysis_id)
            ).scalar_one_or_none()
            if analysis:
                _populate_analysis_from_result(session, analysis, stu_result)

        assignment = session.execute(
            select(Assignment).where(Assignment.id == sub.assignment_id)
        ).scalar_one_or_none()

        if assignment and assignment.reference_track_id:
            ref_track = session.execute(
                select(ReferenceTrack).where(ReferenceTrack.id == assignment.reference_track_id)
            ).scalar_one_or_none()

            if ref_track:
                if ref_track.analysis_status != "completed" or not ref_track.analysis_json:
                    try:
                        ref_file_path, ref_is_temp = get_file_path_info_sync(ref_track.storage_key)
                        ref_result = to_native(pipeline.analyze(ref_file_path))
                        ref_track.analysis_status = "completed"
                        ref_track.analysis_error = None
                        ref_track.duration_seconds = ref_result.get("duration_seconds")
                        ref_track.key_detected = ref_result.get("key_detected")
                        ref_track.tempo_bpm = ref_result.get("tempo_bpm")
                        ref_track.analysis_json = ref_result
                    except Exception as ref_err:
                        logger.warning("Reference track fallback analysis failed: %s", ref_err)

                if ref_track.analysis_status == "completed" and ref_track.analysis_json:
                    assignment_key_mode = assignment.key_mode or "allow_octave"
                    comparison = to_native(
                        compare_to_reference(
                            ref_track.analysis_json,
                            stu_result,
                            key_mode=assignment_key_mode,
                        )
                    )
                    sub.comparison_json = comparison
                    sub.overall_comparison_score = comparison["overall_comparison_score"]
                    sub.pitch_accuracy_score = comparison["pitch_accuracy"]
                    sub.rhythm_accuracy_score = comparison["rhythm_accuracy"]
                    sub.tempo_accuracy_score = comparison["tempo_accuracy"]

        sub.status = "analyzed"
        sub.error_message = None
        session.commit()
        logger.info("Submission %s analyzed successfully", submission_id)
        _run_or_dispatch_submission_ai(session, submission_id, inline=inline_ai)
        return {"status": "analyzed", "score": sub.overall_comparison_score}

    except Exception as e:
        logger.exception("Submission %s analysis failed: %s", submission_id, e)
        try:
            session.rollback()
        except Exception:
            pass
        try:
            with SyncSession() as err_session:
                err_sub = err_session.execute(
                    select(Submission).where(Submission.id == uuid.UUID(submission_id))
                ).scalar_one_or_none()
                if err_sub:
                    err_sub.status = "analysis_failed"
                    err_sub.error_message = str(e)[:500]
                    if err_sub.analysis_id:
                        err_analysis = err_session.execute(
                            select(Analysis).where(Analysis.id == err_sub.analysis_id)
                        ).scalar_one_or_none()
                        if err_analysis:
                            err_analysis.status = "failed"
                            err_analysis.error_message = str(e)[:500]
                    err_session.commit()
        except Exception:
            pass
        raise
    finally:
        session.close()
        for p, tmp in [(stu_file_path, stu_is_temp), (ref_file_path, ref_is_temp)]:
            if tmp and p and os.path.exists(p):
                try:
                    os.remove(p)
                except Exception:
                    pass


def process_analysis_ai_assessment(analysis_id: str, *, force: bool = False) -> dict:
    from app.services.assessment_builder import generate_analysis_ai_assessment_sync

    with SyncSession() as session:
        rec = generate_analysis_ai_assessment_sync(session, analysis_id, force=force)
        return {"status": rec.status if rec else "skipped"}


def process_submission_ai_assessment(submission_id: str, *, force: bool = False) -> dict:
    from app.services.assessment_builder import generate_submission_ai_assessment_sync

    with SyncSession() as session:
        rec = generate_submission_ai_assessment_sync(session, submission_id, force=force)
        return {"status": rec.status if rec else "skipped"}


_BROKER_PROBE_LOCK_EXPIRY = 0.0
_BROKER_PROBE_OK = False


def is_celery_broker_available() -> bool:
    """Fast 150ms socket check with 15s negative cache so missing local Redis fails immediately."""
    global _BROKER_PROBE_LOCK_EXPIRY, _BROKER_PROBE_OK
    now = time.monotonic()
    if now < _BROKER_PROBE_LOCK_EXPIRY:
        return _BROKER_PROBE_OK

    import socket
    from urllib.parse import urlparse

    url = settings.effective_celery_broker_url or ""
    if not url.startswith(("redis://", "rediss://")):
        _BROKER_PROBE_OK = False
        _BROKER_PROBE_LOCK_EXPIRY = now + 15.0
        return False

    parsed = urlparse(url)
    host = parsed.hostname or "localhost"
    port = parsed.port or 6379
    try:
        with socket.create_connection((host, port), timeout=0.15):
            # Also ensure redis-py version satisfies kombu when Redis port is open
            conn = celery_app.connection()
            conn.ensure_connection(max_retries=0)
            conn.release()
            _BROKER_PROBE_OK = True
            _BROKER_PROBE_LOCK_EXPIRY = now + 5.0
            return True
    except Exception:
        _BROKER_PROBE_OK = False
        _BROKER_PROBE_LOCK_EXPIRY = now + 15.0
        return False


def dispatch_ai_assessment(*, kind: str, target_id: str, force: bool = False) -> None:
    """Trigger LLM interpretation asynchronously without blocking audio completion."""
    cfg = get_settings()
    if not cfg.llm_enabled:
        return

    runner = cfg.effective_task_runner
    if runner == "celery":
        task = run_submission_ai_assessment if kind == "submission" else run_analysis_ai_assessment
        task.apply_async(args=(target_id,), kwargs={"force": force}, retry=False)
        return

    if runner == "auto" and is_celery_broker_available():
        try:
            if kind == "submission":
                run_submission_ai_assessment.apply_async(args=(target_id,), kwargs={"force": force}, retry=False)
            else:
                run_analysis_ai_assessment.apply_async(args=(target_id,), kwargs={"force": force}, retry=False)
            return
        except Exception:
            pass

    import threading

    fn = (
        process_submission_ai_assessment
        if kind == "submission"
        else process_analysis_ai_assessment
    )
    t = threading.Thread(
        target=lambda: _safe_run_ai_thread(fn, kind, target_id, force=force),
        daemon=True,
    )
    t.start()


_dispatch_ai_assessment = dispatch_ai_assessment


def _safe_run_ai_thread(fn, kind: str, target_id: str, *, force: bool = False) -> None:
    try:
        fn(target_id, force=force)
    except Exception as exc:
        logger.warning("Async AI assessment failed (%s %s): %s", kind, target_id, exc)


@celery_app.task(name="tasks.analyze_task.run_analysis", bind=True, max_retries=2)
def run_analysis(
    self,
    analysis_id: str,
    storage_key: str,
    reference_storage_key: str | None = None,
    reference_file_name: str | None = None,
    key_mode: str | None = None,
) -> dict:
    try:
        return process_analysis(
            analysis_id,
            storage_key,
            reference_storage_key=reference_storage_key,
            reference_file_name=reference_file_name,
            key_mode=key_mode,
        )
    except Exception as e:
        recoverable = isinstance(e, (ConnectionError, TimeoutError))
        try:
            from psycopg2 import OperationalError as PsycopgOperationalError
            if isinstance(e, PsycopgOperationalError):
                recoverable = True
        except ImportError:
            pass

        if recoverable and self.request.retries < self.max_retries:
            raise self.retry(exc=e, countdown=15)
        raise


@celery_app.task(name="tasks.analyze_task.run_reference_track", bind=True, max_retries=2)
def run_reference_track(self, track_id: str, storage_key: str) -> dict:
    try:
        return process_reference_track(track_id, storage_key)
    except Exception as e:
        if isinstance(e, (ConnectionError, TimeoutError)) and self.request.retries < self.max_retries:
            raise self.retry(exc=e, countdown=15)
        raise


@celery_app.task(name="tasks.analyze_task.run_submission_analysis", bind=True, max_retries=2)
def run_submission_analysis(self, submission_id: str) -> dict:
    try:
        return process_submission_analysis(submission_id)
    except Exception as e:
        if isinstance(e, (ConnectionError, TimeoutError)) and self.request.retries < self.max_retries:
            raise self.retry(exc=e, countdown=15)
        raise


@celery_app.task(name="tasks.analyze_task.run_analysis_ai_assessment")
def run_analysis_ai_assessment(analysis_id: str, force: bool = False) -> dict:
    return process_analysis_ai_assessment(analysis_id, force=force)


@celery_app.task(name="tasks.analyze_task.run_submission_ai_assessment")
def run_submission_ai_assessment(submission_id: str, force: bool = False) -> dict:
    return process_submission_ai_assessment(submission_id, force=force)


def run_analysis_background(
    analysis_id: str,
    storage_key: str,
    reference_storage_key: str | None = None,
    reference_file_name: str | None = None,
    key_mode: str | None = None,
) -> dict:
    """Direct execution for FastAPI BackgroundTasks when Celery is not available."""
    try:
        return process_analysis(
            analysis_id,
            storage_key,
            reference_storage_key=reference_storage_key,
            reference_file_name=reference_file_name,
            key_mode=key_mode,
        )
    except Exception as e:
        logger.error("Background task analysis %s failed: %s", analysis_id, e)
        return {"status": "failed", "error": str(e)}


def run_reference_track_background(track_id: str, storage_key: str) -> dict:
    try:
        return process_reference_track(track_id, storage_key)
    except Exception as e:
        logger.error("Background reference track %s failed: %s", track_id, e)
        return {"status": "failed", "error": str(e)}


def run_submission_analysis_background(submission_id: str) -> dict:
    try:
        return process_submission_analysis(submission_id)
    except Exception as e:
        logger.error("Background submission %s failed: %s", submission_id, e)
        return {"status": "failed", "error": str(e)}
