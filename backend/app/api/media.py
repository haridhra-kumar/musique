from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..database import get_db
from ..dependencies import get_current_user
from ..models.analysis import Analysis
from ..models.education import (
    Assignment,
    ReferenceTrack,
    Submission,
    SubmissionFeedbackComment,
)
from ..models.user import User
from ..services.education import (
    can_teacher_access_assignment,
    get_user_org_membership,
    is_student_targeted_for_assignment,
)
from ..services.storage import (
    StorageError,
    StorageNotFoundError,
    StorageRangeError,
    extract_storage_key,
    open_storage_stream,
)

router = APIRouter(prefix="/media", tags=["media"])


async def _serve_storage_file(storage_key: str, request: Request):
    try:
        stream = await open_storage_stream(storage_key, request.headers.get("range"))
    except StorageNotFoundError:
        raise HTTPException(status_code=404, detail="Audio file not found")
    except StorageRangeError as exc:
        raise HTTPException(status_code=416, detail=str(exc))
    except StorageError:
        raise HTTPException(status_code=502, detail="Unable to retrieve audio from storage")

    headers = {
        "Accept-Ranges": stream.accept_ranges,
        "Content-Length": str(stream.content_length),
    }
    if stream.content_range:
        headers["Content-Range"] = stream.content_range

    return StreamingResponse(
        stream.iter_chunks(),
        status_code=stream.status_code,
        media_type=stream.media_type,
        headers=headers,
    )


@router.get("/reference/{track_id}")
async def stream_reference_track(
    track_id: uuid.UUID,
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    track = (
        await db.execute(select(ReferenceTrack).where(ReferenceTrack.id == track_id))
    ).scalar_one_or_none()
    if not track:
        raise HTTPException(status_code=404, detail="Reference track not found")

    allowed = track.uploaded_by == user.id
    if not allowed:
        mem = await get_user_org_membership(db, user.id, track.organisation_id)
        if mem and mem.role in ("org_admin", "teacher"):
            allowed = True
        elif mem:
            # Student: check if targeted by any published assignment using this track
            assignments = (
                await db.execute(
                    select(Assignment).where(
                        Assignment.reference_track_id == track.id,
                        Assignment.status == "published",
                    )
                )
            ).scalars().all()
            for a in assignments:
                if await is_student_targeted_for_assignment(db, user.id, a):
                    allowed = True
                    break

    if not allowed:
        raise HTTPException(status_code=403, detail="Not permitted to access this reference audio")

    return await _serve_storage_file(track.storage_key, request)


@router.get("/submission/{submission_id}")
async def stream_submission_audio(
    submission_id: uuid.UUID,
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    sub = (
        await db.execute(select(Submission).where(Submission.id == submission_id))
    ).scalar_one_or_none()
    if not sub:
        raise HTTPException(status_code=404, detail="Submission not found")

    allowed = sub.student_id == user.id
    if not allowed and sub.assignment:
        allowed = await can_teacher_access_assignment(db, user, sub.assignment)

    if not allowed:
        raise HTTPException(status_code=403, detail="Not permitted to access this submission audio")

    return await _serve_storage_file(sub.storage_key, request)


@router.get("/feedback-voice/{comment_id}")
async def stream_feedback_voice(
    comment_id: uuid.UUID,
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    comment = (
        await db.execute(
            select(SubmissionFeedbackComment).where(SubmissionFeedbackComment.id == comment_id)
        )
    ).scalar_one_or_none()
    if not comment or not comment.voice_storage_key:
        raise HTTPException(status_code=404, detail="Voice feedback not found")

    sub = (
        await db.execute(select(Submission).where(Submission.id == comment.submission_id))
    ).scalar_one()

    allowed = sub.student_id == user.id or comment.teacher_id == user.id
    if not allowed and sub.assignment:
        allowed = await can_teacher_access_assignment(db, user, sub.assignment)

    if not allowed:
        raise HTTPException(status_code=403, detail="Not permitted to access this voice feedback")

    return await _serve_storage_file(comment.voice_storage_key, request)


@router.get("/analysis/{analysis_id}")
async def stream_analysis_audio(
    analysis_id: uuid.UUID,
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    analysis = (
        await db.execute(select(Analysis).where(Analysis.id == analysis_id))
    ).scalar_one_or_none()
    if not analysis:
        raise HTTPException(status_code=404, detail="Analysis not found")

    allowed = analysis.user_id == user.id
    if not allowed:
        sub = (
            await db.execute(select(Submission).where(Submission.analysis_id == analysis.id))
        ).scalar_one_or_none()
        if sub and sub.assignment:
            allowed = await can_teacher_access_assignment(db, user, sub.assignment)

    if not allowed:
        raise HTTPException(status_code=403, detail="Not permitted to access this recording")

    storage_key = extract_storage_key(analysis.storage_key, analysis.file_url)
    if not storage_key:
        raise HTTPException(status_code=404, detail="Audio file not found")
    return await _serve_storage_file(storage_key, request)
