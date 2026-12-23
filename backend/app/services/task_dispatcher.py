"""Unified asynchronous task dispatcher supporting Cloud Run Jobs, Celery, and local BackgroundTasks."""
from __future__ import annotations

import asyncio
import logging
import uuid
from typing import TYPE_CHECKING, Any

import httpx

from ..config import Settings, get_settings

if TYPE_CHECKING:
    from fastapi import BackgroundTasks

logger = logging.getLogger("audiocoach.dispatcher")

_METADATA_TOKEN_URL = (
    "http://metadata.google.internal/computeMetadata/v1/instance/service-accounts/default/token"
)


class TaskDispatchError(RuntimeError):
    """Raised when dispatching a background task (e.g. Cloud Run Jobs API) fails."""


def _validate_uuid(target_id: str, label: str = "target_id") -> str:
    try:
        return str(uuid.UUID(str(target_id).strip()))
    except (ValueError, TypeError, AttributeError) as exc:
        raise TaskDispatchError(f"Invalid {label}: {target_id!r}") from exc


def _get_gcp_token_via_google_auth() -> str:
    import google.auth
    from google.auth.transport.requests import Request

    creds, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
    if not creds.valid or not creds.token:
        creds.refresh(Request())
    if not creds.token:
        raise TaskDispatchError("Failed to obtain GCP OAuth2 access token from ADC")
    return str(creds.token)


async def _get_gcp_access_token() -> str:
    """Obtain an OAuth2 access token from Application Default Credentials or Cloud Run metadata."""
    try:
        return await asyncio.to_thread(_get_gcp_token_via_google_auth)
    except ImportError:
        pass
    except Exception as exc:
        raise TaskDispatchError(f"GCP ADC authentication failed: {exc}") from exc

    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.get(
                _METADATA_TOKEN_URL,
                headers={"Metadata-Flavor": "Google"},
            )
            resp.raise_for_status()
            token = resp.json().get("access_token")
            if not token:
                raise TaskDispatchError("Metadata server response did not include access_token")
            return str(token)
    except httpx.HTTPError as exc:
        raise TaskDispatchError(
            f"Unable to authenticate to Cloud Run API (install google-auth or attach a service account): {exc}"
        ) from exc


async def trigger_cloud_run_job(
    env_overrides: dict[str, str | None],
    *,
    cfg: Settings | None = None,
) -> str:
    """Trigger an execution of the configured Cloud Run Job with per-task env overrides."""
    settings = cfg or get_settings()
    project = (settings.gcp_project_id or "").strip()
    region = (settings.gcp_region or "us-central1").strip()
    job_name = (settings.cloud_run_job_name or "").strip()
    if not project or not job_name:
        raise TaskDispatchError(
            "TASK_RUNNER=cloud_run_job requires GCP_PROJECT_ID and CLOUD_RUN_JOB_NAME to be configured."
        )

    url = (
        f"https://{region}-run.googleapis.com/v2/projects/{project}/"
        f"locations/{region}/jobs/{job_name}:run"
    )
    env_list = [
        {"name": k, "value": str(v)}
        for k, v in env_overrides.items()
        if v is not None and str(v) != ""
    ]
    container_override: dict[str, Any] = {"env": env_list}
    if settings.cloud_run_job_container_name.strip():
        container_override["name"] = settings.cloud_run_job_container_name.strip()

    timeout_s = max(60, int(settings.cloud_run_job_timeout_seconds or 600))
    body = {
        "overrides": {
            "containerOverrides": [container_override],
            "taskCount": 1,
            "timeout": f"{timeout_s}s",
        }
    }

    token = await _get_gcp_access_token()
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                url,
                headers={
                    "Authorization": f"Bearer {token}",
                    "Content-Type": "application/json",
                },
                json=body,
            )
    except httpx.HTTPError as exc:
        raise TaskDispatchError(f"Cloud Run Jobs API request failed: {exc}") from exc

    if resp.status_code == 403:
        raise TaskDispatchError(
            "Permission denied invoking Cloud Run Job with overrides (403). "
            "Ensure the Web API service account has roles/run.jobsExecutorWithOverrides "
            "(run.jobs.runWithOverrides)."
        )
    if resp.status_code >= 400:
        raise TaskDispatchError(
            f"Cloud Run Jobs API returned {resp.status_code}: {resp.text[:300]}"
        )

    data = resp.json() if resp.content else {}
    execution_name = str(data.get("name") or data.get("metadata", {}).get("name") or job_name)
    logger.info(
        "Dispatched Cloud Run Job execution=%s kind=%s target_id=%s",
        execution_name,
        env_overrides.get("TASK_KIND"),
        env_overrides.get("TARGET_ID"),
    )
    return execution_name


async def dispatch_analysis_job(
    *,
    analysis_id: str,
    storage_key: str,
    reference_storage_key: str | None = None,
    reference_file_name: str | None = None,
    key_mode: str | None = None,
    background_tasks: "BackgroundTasks | None" = None,
    cfg: Settings | None = None,
) -> str:
    clean_id = _validate_uuid(analysis_id, "analysis_id")
    settings = cfg or get_settings()
    runner = settings.effective_task_runner

    if runner == "cloud_run_job":
        return await trigger_cloud_run_job(
            {
                "TASK_KIND": "analysis",
                "TARGET_ID": clean_id,
                "STORAGE_KEY": storage_key,
                "REF_STORAGE_KEY": reference_storage_key,
                "REF_FILE_NAME": reference_file_name,
                "KEY_MODE": key_mode,
            },
            cfg=settings,
        )

    if runner == "celery":
        try:
            from tasks.analyze_task import run_analysis

            run_analysis.delay(
                clean_id,
                storage_key,
                reference_storage_key=reference_storage_key,
                reference_file_name=reference_file_name,
                key_mode=key_mode,
            )
            return "celery"
        except Exception as exc:
            raise TaskDispatchError(f"Celery dispatch failed: {exc}") from exc

    if runner == "auto":
        try:
            from tasks.analyze_task import is_celery_broker_available, run_analysis

            if is_celery_broker_available():
                run_analysis.delay(
                    clean_id,
                    storage_key,
                    reference_storage_key=reference_storage_key,
                    reference_file_name=reference_file_name,
                    key_mode=key_mode,
                )
                return "celery"
        except Exception as exc:
            logger.warning("Celery unavailable (%s), running analysis via BackgroundTasks", exc)

    from tasks.analyze_task import run_analysis_background

    if background_tasks is not None:
        background_tasks.add_task(
            run_analysis_background,
            clean_id,
            storage_key,
            reference_storage_key,
            reference_file_name,
            key_mode,
        )
    else:
        run_analysis_background(
            clean_id,
            storage_key,
            reference_storage_key,
            reference_file_name,
            key_mode,
        )
    return "background"


async def dispatch_reference_track_job(
    *,
    track_id: str,
    storage_key: str,
    background_tasks: "BackgroundTasks | None" = None,
    cfg: Settings | None = None,
) -> str:
    clean_id = _validate_uuid(track_id, "track_id")
    settings = cfg or get_settings()
    runner = settings.effective_task_runner

    if runner == "cloud_run_job":
        return await trigger_cloud_run_job(
            {
                "TASK_KIND": "reference_track",
                "TARGET_ID": clean_id,
                "STORAGE_KEY": storage_key,
            },
            cfg=settings,
        )

    if runner == "celery":
        try:
            from tasks.analyze_task import run_reference_track

            run_reference_track.delay(clean_id, storage_key)
            return "celery"
        except Exception as exc:
            raise TaskDispatchError(f"Celery dispatch failed: {exc}") from exc

    if runner == "auto":
        try:
            from tasks.analyze_task import is_celery_broker_available, run_reference_track

            if is_celery_broker_available():
                run_reference_track.delay(clean_id, storage_key)
                return "celery"
        except Exception as exc:
            logger.warning("Celery unavailable (%s), analyzing reference track via BackgroundTasks", exc)

    from tasks.analyze_task import run_reference_track_background

    if background_tasks is not None:
        background_tasks.add_task(run_reference_track_background, clean_id, storage_key)
    else:
        run_reference_track_background(clean_id, storage_key)
    return "background"


async def dispatch_submission_job(
    *,
    submission_id: str,
    background_tasks: "BackgroundTasks | None" = None,
    cfg: Settings | None = None,
) -> str:
    clean_id = _validate_uuid(submission_id, "submission_id")
    settings = cfg or get_settings()
    runner = settings.effective_task_runner

    if runner == "cloud_run_job":
        return await trigger_cloud_run_job(
            {
                "TASK_KIND": "submission",
                "TARGET_ID": clean_id,
            },
            cfg=settings,
        )

    if runner == "celery":
        try:
            from tasks.analyze_task import run_submission_analysis

            run_submission_analysis.delay(clean_id)
            return "celery"
        except Exception as exc:
            raise TaskDispatchError(f"Celery dispatch failed: {exc}") from exc

    if runner == "auto":
        try:
            from tasks.analyze_task import is_celery_broker_available, run_submission_analysis

            if is_celery_broker_available():
                run_submission_analysis.delay(clean_id)
                return "celery"
        except Exception as exc:
            logger.warning("Celery unavailable (%s), running submission analysis via BackgroundTasks", exc)

    from tasks.analyze_task import run_submission_analysis_background

    if background_tasks is not None:
        background_tasks.add_task(run_submission_analysis_background, clean_id)
    else:
        run_submission_analysis_background(clean_id)
    return "background"


async def dispatch_ai_job(
    *,
    kind: str,
    target_id: str,
    force: bool = False,
    cfg: Settings | None = None,
) -> str:
    if kind not in ("analysis", "submission"):
        raise TaskDispatchError(f"Unsupported AI task kind: {kind!r}")
    clean_id = _validate_uuid(target_id, f"{kind}_id")
    settings = cfg or get_settings()
    if not settings.llm_enabled:
        return "disabled"

    runner = settings.effective_task_runner
    if runner == "cloud_run_job":
        job_kind = "submission_ai" if kind == "submission" else "analysis_ai"
        return await trigger_cloud_run_job(
            {
                "TASK_KIND": job_kind,
                "TARGET_ID": clean_id,
                "FORCE": "true" if force else "false",
            },
            cfg=settings,
        )

    if runner == "celery":
        try:
            from tasks.analyze_task import (
                run_analysis_ai_assessment,
                run_submission_ai_assessment,
            )

            task = run_submission_ai_assessment if kind == "submission" else run_analysis_ai_assessment
            task.apply_async(args=(clean_id,), kwargs={"force": force}, retry=False)
            return "celery"
        except Exception as exc:
            raise TaskDispatchError(f"Celery AI dispatch failed: {exc}") from exc

    from tasks.analyze_task import dispatch_ai_assessment

    dispatch_ai_assessment(kind=kind, target_id=clean_id, force=force)
    return "local_or_celery"
