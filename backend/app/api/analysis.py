from __future__ import annotations

import logging
import uuid
from typing import Literal

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    HTTPException,
    UploadFile,
    status,
)
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..config import get_settings
from ..database import get_db
from ..dependencies import get_current_user
from ..models.analysis import Analysis
from ..models.user import User
from ..schemas.analysis import (
    AnalysisResultResponse,
    AnalysisStatusResponse,
    MistakeOut,
    UploadResponse,
)
from ..services.credits import check_can_analyze, deduct_credit
from ..services.storage import delete_stored_object, save_upload
from ..services.task_dispatcher import TaskDispatchError, dispatch_ai_job, dispatch_analysis_job

logger = logging.getLogger("audiocoach.api.analysis")
router = APIRouter(prefix="/analyze", tags=["analysis"])
settings = get_settings()

ALLOWED_EXTENSIONS = {".mp3", ".wav", ".mp4", ".mov", ".mkv", ".avi", ".webm",
                      ".m4a", ".aac", ".flac", ".ogg", ".m4v", ".wma"}


@router.post("/upload", response_model=UploadResponse, status_code=status.HTTP_202_ACCEPTED)
async def upload_file(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    reference_file: UploadFile | None = File(None),
    key_mode: Literal["exact_key", "allow_octave", "allow_transposition"] = Form("allow_octave"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if not file.filename:
        raise HTTPException(status_code=400, detail="No file provided")

    ext = "." + file.filename.rsplit(".", 1)[-1].lower() if "." in file.filename else ""
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(status_code=400, detail=f"Unsupported format: {ext}")

    if reference_file and reference_file.filename:
        ref_ext = "." + reference_file.filename.rsplit(".", 1)[-1].lower() if "." in reference_file.filename else ""
        if ref_ext not in ALLOWED_EXTENSIONS:
            raise HTTPException(status_code=400, detail=f"Unsupported reference format: {ref_ext}")

    can = await check_can_analyze(db, user)
    if not can:
        raise HTTPException(status_code=402, detail="No credits remaining")

    content = await file.read()
    if len(content) > settings.max_file_size_mb * 1024 * 1024:
        raise HTTPException(status_code=413, detail=f"File too large (max {settings.max_file_size_mb}MB)")

    ref_storage_key: str | None = None
    ref_file_name: str | None = None
    storage_key: str | None = None
    try:
        if reference_file and reference_file.filename:
            ref_content = await reference_file.read()
            if len(ref_content) > settings.max_file_size_mb * 1024 * 1024:
                raise HTTPException(status_code=413, detail=f"Reference file too large (max {settings.max_file_size_mb}MB)")
            ref_storage_key, _ = await save_upload(ref_content, reference_file.filename)
            ref_file_name = reference_file.filename

        storage_key, file_url = await save_upload(content, file.filename)

        analysis = Analysis(
            user_id=user.id,
            storage_key=storage_key,
            file_url=file_url,
            file_name=file.filename,
            key_mode=key_mode,
            status="processing",
        )
        db.add(analysis)
        await db.flush()

        await deduct_credit(db, user)
        await db.commit()
    except Exception:
        await db.rollback()
        for key in (storage_key, ref_storage_key):
            if key:
                try:
                    await delete_stored_object(key)
                except Exception:
                    pass
        raise

    try:
        await dispatch_analysis_job(
            analysis_id=str(analysis.id),
            storage_key=storage_key,
            reference_storage_key=ref_storage_key,
            reference_file_name=ref_file_name,
            key_mode=key_mode,
            background_tasks=background_tasks,
        )
    except TaskDispatchError as exc:
        logger.error("Failed to dispatch analysis %s: %s", analysis.id, exc)
        analysis.status = "failed"
        analysis.error_message = str(exc)[:500]
        await db.commit()
        raise HTTPException(
            status_code=503,
            detail="Unable to start audio analysis job. Please retry shortly.",
        )

    return UploadResponse(job_id=analysis.id)


@router.get("/{job_id}/status", response_model=AnalysisStatusResponse)
async def get_status(
    job_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Analysis).where(Analysis.id == job_id, Analysis.user_id == user.id)
    )
    analysis = result.scalar_one_or_none()
    if not analysis:
        raise HTTPException(status_code=404, detail="Analysis not found")

    if analysis.status == "completed":
        return AnalysisStatusResponse(
            job_id=analysis.id,
            status="completed",
            progress=100,
            stage="completed",
            message="Analysis complete",
        )
    elif analysis.status == "failed":
        err = analysis.error_message or "Analysis failed"
        return AnalysisStatusResponse(
            job_id=analysis.id,
            status="failed",
            progress=0,
            stage="failed",
            message=err,
            error=err,
        )
    elif analysis.status == "pending":
        return AnalysisStatusResponse(
            job_id=analysis.id,
            status="pending",
            progress=5,
            stage="queued",
            message="Queued for analysis...",
        )
    else:
        return AnalysisStatusResponse(
            job_id=analysis.id,
            status="processing",
            progress=50,
            stage="processing",
            message="Analyzing audio performance...",
        )



@router.get("/{job_id}/result", response_model=AnalysisResultResponse)
async def get_result(
    job_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    from ..services.assessment_builder import (
        compute_analysis_delta,
        extract_analysis_validity,
        fetch_prior_solo_analyses,
        serialize_ai_assessment,
    )

    result = await db.execute(
        select(Analysis).where(Analysis.id == job_id, Analysis.user_id == user.id)
    )
    analysis = result.scalar_one_or_none()
    if not analysis:
        raise HTTPException(status_code=404, detail="Analysis not found")

    if analysis.status != "completed":
        raise HTTPException(status_code=400, detail=f"Analysis status: {analysis.status}")

    rj = analysis.result_json or {}
    mistakes = [MistakeOut(**m) for m in rj.get("mistakes", [])]

    prior_list = await fetch_prior_solo_analyses(db, analysis)
    delta = compute_analysis_delta(analysis, prior_list)
    validity = extract_analysis_validity(analysis)
    ai_status, ai_payload = serialize_ai_assessment(analysis.ai_assessment, include_teacher=False)

    return AnalysisResultResponse(
        id=analysis.id,
        file_name=analysis.file_name,
        overall_score=analysis.overall_score or 0,
        pitch_score=analysis.pitch_score or 0,
        rhythm_score=analysis.rhythm_score or 0,
        tempo_score=analysis.tempo_score or 0,
        vocal_stability_score=analysis.vocal_stability_score or 0,
        key_mode=analysis.key_mode or "allow_octave",
        key_detected=analysis.key_detected,
        octave_shift=analysis.octave_shift,
        tempo_bpm=analysis.tempo_bpm,
        quality_warning=analysis.quality_warning,
        snr_db=analysis.snr_db,
        duration_seconds=analysis.duration_seconds,
        processing_time_seconds=analysis.processing_time_seconds,
        mistakes=mistakes,
        feedback_beginner=analysis.feedback.beginner_text if analysis.feedback else "",
        feedback_musician=analysis.feedback.musician_text if analysis.feedback else "",
        pitch_data=rj.get("pitch_data", []),
        waveform_data=rj.get("waveform_data", []),
        rhythm_data=rj.get("rhythm_data", {}),
        comparison=rj.get("comparison"),
        reference_file_name=rj.get("reference_file_name"),
        validity=validity,
        attempt_delta=delta,
        ai_assessment_status=ai_status,
        ai_assessment=ai_payload,
        created_at=analysis.created_at,
    )


@router.post("/{job_id}/ai-assessment/regenerate", response_model=AnalysisResultResponse)
async def regenerate_analysis_ai_assessment(
    job_id: uuid.UUID,
    force: bool = False,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    from ..services.assessment_builder import request_analysis_ai_assessment_async

    result = await db.execute(
        select(Analysis).where(Analysis.id == job_id, Analysis.user_id == user.id)
    )
    analysis = result.scalar_one_or_none()
    if not analysis:
        raise HTTPException(status_code=404, detail="Analysis not found")
    if analysis.status != "completed":
        raise HTTPException(status_code=400, detail="Audio analysis must complete before generating AI insights")

    ai_rec, should_dispatch = await request_analysis_ai_assessment_async(db, analysis, force=force)
    if should_dispatch:
        try:
            await dispatch_ai_job(kind="analysis", target_id=str(analysis.id), force=force)
        except TaskDispatchError as exc:
            logger.error("Failed to dispatch AI job for analysis %s: %s", analysis.id, exc)
            if ai_rec is not None:
                ai_rec.status = "failed"
                ai_rec.error_message = str(exc)[:500]
                await db.commit()
                await db.refresh(ai_rec)
    await db.refresh(analysis, ["ai_assessment"])
    return await get_result(job_id=job_id, user=user, db=db)
