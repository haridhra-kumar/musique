from __future__ import annotations

import mimetypes
import os
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response, StreamingResponse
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
from ..services.storage import get_file_path_info

router = APIRouter(prefix="/media", tags=["media"])

EXT_MIME_MAP = {
    ".mp3": "audio/mpeg",
    ".wav": "audio/wav",
    ".webm": "audio/webm",
    ".m4a": "audio/mp4",
    ".mp4": "audio/mp4",
    ".ogg": "audio/ogg",
    ".flac": "audio/flac",
    ".aac": "audio/aac",
}


def _guess_mime(storage_key: str) -> str:
    ext = os.path.splitext(storage_key)[1].lower()
    if ext in EXT_MIME_MAP:
        return EXT_MIME_MAP[ext]
    guessed, _ = mimetypes.guess_type(storage_key)
    return guessed or "application/octet-stream"


async def _serve_storage_file(storage_key: str, request: Request):
    file_path, is_temp = await get_file_path_info(storage_key)
    if not os.path.isfile(file_path):
        if is_temp and os.path.exists(file_path):
            os.remove(file_path)
        raise HTTPException(status_code=404, detail="Audio file not found")

    file_size = os.path.getsize(file_path)
    media_type = _guess_mime(storage_key)
    range_header = request.headers.get("range")

    if range_header and range_header.startswith("bytes="):
        try:
            range_spec = range_header.replace("bytes=", "").strip()
            parts = range_spec.split("-")
            start = int(parts[0]) if parts[0] else 0
            end = int(parts[1]) if len(parts) > 1 and parts[1] else file_size - 1
            start = max(0, start)
            end = min(file_size - 1, end)
            if start > end:
                raise HTTPException(status_code=416, detail="Requested range not satisfiable")
            chunk_len = end - start + 1

            with open(file_path, "rb") as f:
                f.seek(start)
                data = f.read(chunk_len)

            if is_temp and os.path.exists(file_path):
                os.remove(file_path)

            return Response(
                content=data,
                status_code=206,
                media_type=media_type,
                headers={
                    "Content-Range": f"bytes {start}-{end}/{file_size}",
                    "Accept-Ranges": "bytes",
                    "Content-Length": str(chunk_len),
                },
            )
        except ValueError:
            pass

    def _iterfile():
        try:
            with open(file_path, "rb") as f:
                while chunk := f.read(65536):
                    yield chunk
        finally:
            if is_temp and os.path.exists(file_path):
                try:
                    os.remove(file_path)
                except Exception:
                    pass

    return StreamingResponse(
        _iterfile(),
        media_type=media_type,
        headers={
            "Accept-Ranges": "bytes",
            "Content-Length": str(file_size),
        },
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

    storage_key = analysis.file_url.rsplit("/", 1)[-1]
    return await _serve_storage_file(storage_key, request)
