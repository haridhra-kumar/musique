"""Cloud Run Job entry point executing a single Musique DSP or AI task synchronously.

Invoked via container command `python -m tasks.job_runner` with per-execution
environment variable overrides passed by `task_dispatcher.py`, or via CLI flags.
"""
from __future__ import annotations

import argparse
import logging
import os
import sys
import uuid

from sqlalchemy.exc import InterfaceError, OperationalError

from app.services.storage import StorageError, StorageNotFoundError
from tasks.analyze_task import (
    dispose_sync_engine,
    process_analysis,
    process_analysis_ai_assessment,
    process_reference_track,
    process_submission_ai_assessment,
    process_submission_analysis,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s [%(name)s] %(message)s")
logger = logging.getLogger("audiocoach.job_runner")

VALID_TASK_KINDS = frozenset({
    "analysis",
    "reference_track",
    "submission",
    "analysis_ai",
    "submission_ai",
})

TRANSIENT_EXCEPTIONS = (
    ConnectionError,
    TimeoutError,
    StorageError,
    OperationalError,
    InterfaceError,
)


def _is_truthy(raw: str | None) -> bool:
    return (raw or "").strip().lower() in ("1", "true", "yes", "on")


def _validate_uuid(value: str, label: str = "target_id") -> str:
    try:
        return str(uuid.UUID(str(value).strip()))
    except (ValueError, TypeError, AttributeError) as exc:
        raise ValueError(f"Invalid {label}: {value!r}") from exc


def run_job(
    *,
    kind: str,
    target_id: str,
    storage_key: str | None = None,
    reference_storage_key: str | None = None,
    reference_file_name: str | None = None,
    key_mode: str | None = None,
    force: bool = False,
) -> dict:
    """Execute one Cloud Run Job task cleanly and synchronously without daemon threads."""
    clean_kind = (kind or "").strip().lower()
    if clean_kind not in VALID_TASK_KINDS:
        raise ValueError(f"Unsupported TASK_KIND: {kind!r}")

    clean_id = _validate_uuid(target_id, "TARGET_ID")

    if clean_kind == "analysis":
        if not storage_key or not storage_key.strip():
            raise ValueError("STORAGE_KEY is required for 'analysis' jobs")
        return process_analysis(
            clean_id,
            storage_key.strip(),
            reference_storage_key=reference_storage_key.strip() if reference_storage_key else None,
            reference_file_name=reference_file_name or None,
            key_mode=key_mode or None,
            run_ai_inline=True,
        )

    if clean_kind == "reference_track":
        if not storage_key or not storage_key.strip():
            raise ValueError("STORAGE_KEY is required for 'reference_track' jobs")
        return process_reference_track(clean_id, storage_key.strip())

    if clean_kind == "submission":
        return process_submission_analysis(clean_id, run_ai_inline=True)

    if clean_kind == "analysis_ai":
        return process_analysis_ai_assessment(clean_id, force=force)

    # submission_ai
    return process_submission_ai_assessment(clean_id, force=force)


def _is_transient_exception(exc: BaseException) -> bool:
    if isinstance(exc, StorageNotFoundError):
        return False
    if isinstance(exc, TRANSIENT_EXCEPTIONS):
        return True
    try:
        from psycopg2 import OperationalError as PsycopgOperationalError

        if isinstance(exc, PsycopgOperationalError):
            return True
    except ImportError:
        pass
    return False


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Musique Cloud Run Job Runner")
    parser.add_argument("--kind", default=os.getenv("TASK_KIND", ""))
    parser.add_argument("--target-id", default=os.getenv("TARGET_ID", ""))
    parser.add_argument("--storage-key", default=os.getenv("STORAGE_KEY", ""))
    parser.add_argument("--ref-storage-key", default=os.getenv("REF_STORAGE_KEY", ""))
    parser.add_argument("--ref-file-name", default=os.getenv("REF_FILE_NAME", ""))
    parser.add_argument("--key-mode", default=os.getenv("KEY_MODE", ""))
    parser.add_argument("--force", action="store_true", default=_is_truthy(os.getenv("FORCE")))
    args = parser.parse_args(argv)

    attempt = os.getenv("CLOUD_RUN_TASK_ATTEMPT", "0")
    execution = os.getenv("CLOUD_RUN_EXECUTION", "local")
    logger.info(
        "Starting job execution=%s attempt=%s kind=%s target_id=%s",
        execution,
        attempt,
        args.kind,
        args.target_id,
    )

    try:
        result = run_job(
            kind=args.kind,
            target_id=args.target_id,
            storage_key=args.storage_key or None,
            reference_storage_key=args.ref_storage_key or None,
            reference_file_name=args.ref_file_name or None,
            key_mode=args.key_mode or None,
            force=args.force,
        )
        logger.info("Finished job kind=%s target_id=%s result=%s", args.kind, args.target_id, result)
        return 0
    except Exception as exc:
        if _is_transient_exception(exc):
            logger.exception(
                "Transient failure in job execution=%s attempt=%s kind=%s target_id=%s (exiting 1 for retry): %s",
                execution,
                attempt,
                args.kind,
                args.target_id,
                exc,
            )
            return 1
        logger.exception(
            "Permanent failure in job execution=%s kind=%s target_id=%s (DB marked failed; no retry): %s",
            execution,
            args.kind,
            args.target_id,
            exc,
        )
        return 0
    finally:
        dispose_sync_engine()


if __name__ == "__main__":
    sys.exit(main())
