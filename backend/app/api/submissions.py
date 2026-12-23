from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone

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
from ..models.education import (
    Assignment,
    ClassTeacher,
    Submission,
    SubmissionFeedbackComment,
)
from ..models.user import User
from ..schemas.education import (
    FeedbackCommentOut,
    FeedbackCommentUpdate,
    SubmissionDetailOut,
    SubmissionReviewRequest,
    SubmissionStatusOut,
    SubmissionSummaryOut,
)
from ..services.education import (
    _ensure_aware,
    can_teacher_access_assignment,
    get_assignment_targeted_student_ids,
    get_user_org_membership,
    is_student_targeted_for_assignment,
    require_org_membership,
)
from ..services.storage import delete_stored_object, delete_unreferenced_storage_keys, save_upload
from ..services.task_dispatcher import TaskDispatchError, dispatch_ai_job, dispatch_submission_job
from .assignments import ALLOWED_EXTENSIONS, _serialize_ref_track, _serialize_submission_summary

logger = logging.getLogger("audiocoach.api.submissions")
router = APIRouter(tags=["submissions"])
settings = get_settings()


def _serialize_comment(c: SubmissionFeedbackComment) -> FeedbackCommentOut:
    return FeedbackCommentOut(
        id=c.id,
        submission_id=c.submission_id,
        teacher_id=c.teacher_id,
        teacher_name=c.teacher.name if c.teacher else None,
        start_seconds=c.start_seconds,
        end_seconds=c.end_seconds,
        comment_text=c.comment_text,
        category=c.category,
        voice_media_url=f"/api/media/feedback-voice/{c.id}" if c.voice_storage_key else None,
        created_at=c.created_at,
        updated_at=c.updated_at,
    )


async def _can_view_submission(db: AsyncSession, user: User, sub: Submission) -> tuple[bool, bool]:
    """Returns (can_view, is_teacher_reviewer)."""
    if sub.student_id == user.id:
        is_teacher = await can_teacher_access_assignment(db, user, sub.assignment)
        return True, is_teacher
    is_teacher = await can_teacher_access_assignment(db, user, sub.assignment)
    return is_teacher, is_teacher


@router.post("/assignments/{assignment_id}/submit", response_model=SubmissionSummaryOut, status_code=status.HTTP_202_ACCEPTED)
async def submit_assignment_recording(
    assignment_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    a = (
        await db.execute(select(Assignment).where(Assignment.id == assignment_id))
    ).scalar_one_or_none()
    if not a:
        raise HTTPException(status_code=404, detail="Assignment not found")

    if not await is_student_targeted_for_assignment(db, user.id, a):
        raise HTTPException(
            status_code=403,
            detail="You are not assigned to this practice assignment",
        )

    if not file.filename:
        raise HTTPException(status_code=400, detail="No audio file provided")

    ext = "." + file.filename.rsplit(".", 1)[-1].lower() if "." in file.filename else ""
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(status_code=400, detail=f"Unsupported format: {ext}")

    # Prevent duplicate concurrent submission or disallowed resubmission
    existing_subs = (
        await db.execute(
            select(Submission)
            .where(Submission.assignment_id == a.id, Submission.student_id == user.id)
            .order_by(Submission.attempt_number.desc())
        )
    ).scalars().all()

    if any(s.status == "processing" for s in existing_subs):
        raise HTTPException(
            status_code=409,
            detail="A previous submission is still being analyzed. Please wait for it to finish.",
        )

    if not a.allow_resubmission and any(s.status in ("analyzed", "reviewed") for s in existing_subs):
        raise HTTPException(
            status_code=409,
            detail="Resubmissions are disabled for this assignment.",
        )

    content = await file.read()
    if len(content) > settings.max_file_size_mb * 1024 * 1024:
        raise HTTPException(
            status_code=413, detail=f"File too large (max {settings.max_file_size_mb}MB)"
        )

    storage_key, file_url = await save_upload(content, file.filename)

    try:
        # Create personal Analysis record owned by student so personal recording history is always preserved
        analysis = Analysis(
            user_id=user.id,
            storage_key=storage_key,
            file_url=file_url,
            file_name=f"{a.title} — {file.filename}",
            status="processing",
        )
        db.add(analysis)
        await db.flush()

        next_attempt = (existing_subs[0].attempt_number + 1) if existing_subs else 1
        submission = Submission(
            assignment_id=a.id,
            student_id=user.id,
            analysis_id=analysis.id,
            storage_key=storage_key,
            file_url=file_url,
            file_name=file.filename,
            attempt_number=next_attempt,
            status="processing",
            review_status="pending",
        )
        db.add(submission)
        await db.commit()
        await db.refresh(submission)
    except Exception:
        await db.rollback()
        try:
            await delete_stored_object(storage_key)
        except Exception:
            pass
        raise

    try:
        await dispatch_submission_job(
            submission_id=str(submission.id),
            background_tasks=background_tasks,
        )
    except TaskDispatchError as exc:
        logger.error("Failed to dispatch submission %s: %s", submission.id, exc)
        submission.status = "analysis_failed"
        submission.error_message = str(exc)[:500]
        analysis.status = "failed"
        analysis.error_message = str(exc)[:500]
        await db.commit()
        raise HTTPException(
            status_code=503,
            detail="Unable to start submission analysis job. Please retry shortly.",
        )

    return _serialize_submission_summary(submission)


@router.get("/assignments/{assignment_id}/submissions", response_model=list[SubmissionSummaryOut])
async def list_assignment_submissions(
    assignment_id: uuid.UUID,
    filter_by: str | None = None,  # pending_review | reviewed | overdue
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    a = (
        await db.execute(select(Assignment).where(Assignment.id == assignment_id))
    ).scalar_one_or_none()
    if not a:
        raise HTTPException(status_code=404, detail="Assignment not found")
    if not await can_teacher_access_assignment(db, user, a):
        raise HTTPException(status_code=403, detail="Not permitted to view submissions")

    subs = (
        await db.execute(
            select(Submission)
            .where(Submission.assignment_id == a.id)
            .order_by(Submission.submitted_at.desc())
        )
    ).scalars().all()

    out = [_serialize_submission_summary(s) for s in subs]

    if filter_by == "pending_review":
        out = [s for s in out if s.review_status == "pending"]
    elif filter_by == "reviewed":
        out = [s for s in out if s.review_status == "reviewed"]
    elif filter_by == "overdue":
        due = _ensure_aware(a.due_date)
        now = datetime.now(timezone.utc)
        if due and now > due:
            # Include late submissions AND students who haven't submitted at all
            out = [s for s in out if s.is_overdue]
            submitted_ids = {s.student_id for s in subs}
            targeted_ids = await get_assignment_targeted_student_ids(db, a)
            missing_ids = [sid for sid in targeted_ids if sid not in submitted_ids]
            if missing_ids:
                missing_users = (
                    await db.execute(select(User).where(User.id.in_(missing_ids)))
                ).scalars().all()
                for mu in missing_users:
                    out.append(
                        SubmissionSummaryOut(
                            id=uuid.UUID(int=0),
                            assignment_id=a.id,
                            assignment_title=a.title,
                            class_name=a.practice_class.name if a.practice_class else None,
                            student_id=mu.id,
                            student_name=mu.name,
                            student_email=mu.email,
                            analysis_id=None,
                            file_name="Not submitted",
                            attempt_number=0,
                            status="missing",
                            review_status="overdue",
                            due_date=a.due_date,
                            is_overdue=True,
                            submitted_at=a.due_date or a.created_at,
                        )
                    )
        else:
            out = [s for s in out if s.is_overdue]

    return out


@router.get("/submissions/reviews/queue", response_model=list[SubmissionSummaryOut])
async def get_teacher_review_queue(
    filter_by: str | None = None,  # pending_review | reviewed | overdue
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    mem = await require_org_membership(db, user, allowed_org_roles=("org_admin", "teacher"))
    assign_stmt = select(Assignment.id).where(
        Assignment.organisation_id == mem.organisation_id,
        Assignment.status != "archived",
    )
    if mem.role == "teacher":
        assigned_c_ids = select(ClassTeacher.class_id).where(ClassTeacher.teacher_id == user.id)
        assign_stmt = assign_stmt.where(
            (Assignment.teacher_id == user.id) | (Assignment.class_id.in_(assigned_c_ids))
        )
    a_ids = (await db.execute(assign_stmt)).scalars().all()
    if not a_ids:
        return []

    stmt = (
        select(Submission)
        .where(Submission.assignment_id.in_(a_ids))
        .order_by(Submission.submitted_at.desc())
    )
    subs = (await db.execute(stmt)).scalars().all()
    out = [_serialize_submission_summary(s) for s in subs]

    if filter_by == "pending_review":
        out = [s for s in out if s.review_status == "pending"]
    elif filter_by == "reviewed":
        out = [s for s in out if s.review_status == "reviewed"]
    elif filter_by == "overdue":
        out = [s for s in out if s.is_overdue]

    return out


@router.get("/submissions/{submission_id}/status", response_model=SubmissionStatusOut)
async def get_submission_status(
    submission_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    sub = (
        await db.execute(select(Submission).where(Submission.id == submission_id))
    ).scalar_one_or_none()
    if not sub:
        raise HTTPException(status_code=404, detail="Submission not found")

    can_view, _ = await _can_view_submission(db, user, sub)
    if not can_view:
        raise HTTPException(status_code=403, detail="Not permitted")

    if sub.status in ("analyzed", "reviewed"):
        return SubmissionStatusOut(
            id=sub.id,
            status=sub.status,
            review_status=sub.review_status,
            progress=100,
            stage="completed",
            message="Analysis & comparison complete",
        )
    if sub.status == "analysis_failed":
        err = sub.error_message or "Audio analysis failed"
        return SubmissionStatusOut(
            id=sub.id,
            status=sub.status,
            review_status=sub.review_status,
            progress=0,
            stage="failed",
            message=err,
            error=err,
        )
    return SubmissionStatusOut(
        id=sub.id,
        status=sub.status,
        review_status=sub.review_status,
        progress=50,
        stage="processing",
        message="Analyzing recording and comparing against reference track...",
    )


@router.get("/submissions/{submission_id}", response_model=SubmissionDetailOut)
async def get_submission_detail(
    submission_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    from ..services.assessment_builder import (
        compute_submission_delta,
        extract_submission_validity,
        serialize_ai_assessment,
    )

    sub = (
        await db.execute(select(Submission).where(Submission.id == submission_id))
    ).scalar_one_or_none()
    if not sub:
        raise HTTPException(status_code=404, detail="Submission not found")

    can_view, is_teacher_reviewer = await _can_view_submission(db, user, sub)
    if not can_view:
        raise HTTPException(status_code=403, detail="Not permitted to view this submission")

    summary = _serialize_submission_summary(sub)

    analysis_result = None
    if sub.analysis and sub.analysis.status == "completed":
        rj = sub.analysis.result_json or {}
        analysis_result = {
            "id": str(sub.analysis.id),
            "overall_score": sub.analysis.overall_score or 0,
            "pitch_score": sub.analysis.pitch_score or 0,
            "rhythm_score": sub.analysis.rhythm_score or 0,
            "tempo_score": sub.analysis.tempo_score or 0,
            "vocal_stability_score": sub.analysis.vocal_stability_score or 0,
            "key_detected": sub.analysis.key_detected,
            "octave_shift": sub.analysis.octave_shift,
            "tempo_bpm": sub.analysis.tempo_bpm,
            "quality_warning": sub.analysis.quality_warning,
            "snr_db": sub.analysis.snr_db,
            "duration_seconds": sub.analysis.duration_seconds,
            "mistakes": rj.get("mistakes", []),
            "feedback_beginner": sub.analysis.feedback.beginner_text if sub.analysis.feedback else "",
            "feedback_musician": sub.analysis.feedback.musician_text if sub.analysis.feedback else "",
            "pitch_data": rj.get("pitch_data", []),
            "waveform_data": rj.get("waveform_data", []),
            "rhythm_data": rj.get("rhythm_data", {}),
        }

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

    attempt_delta = compute_submission_delta(sub, list(prior_subs))
    validity = extract_submission_validity(sub)
    ai_status, ai_payload = serialize_ai_assessment(
        sub.ai_assessment, include_teacher=is_teacher_reviewer
    )
    summary.ai_assessment_status = ai_status

    ref_track = sub.assignment.reference_track if sub.assignment else None
    return SubmissionDetailOut(
        **summary.model_dump(),
        student_media_url=f"/api/media/submission/{sub.id}",
        reference_media_url=f"/api/media/reference/{ref_track.id}" if ref_track else None,
        reference_track=_serialize_ref_track(ref_track) if ref_track else None,
        instructions=sub.assignment.instructions if sub.assignment else None,
        reviewer_name=sub.reviewer.name if sub.reviewer else None,
        comparison=sub.comparison_json,
        analysis_result=analysis_result,
        validity=validity,
        attempt_delta=attempt_delta,
        prior_attempts=[_serialize_submission_summary(p) for p in prior_subs],
        ai_assessment=ai_payload,
        comments=[_serialize_comment(c) for c in (sub.comments or [])],
    )


@router.post("/submissions/{submission_id}/ai-assessment/regenerate", response_model=SubmissionDetailOut)
async def regenerate_submission_ai_assessment(
    submission_id: uuid.UUID,
    force: bool = False,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    from ..services.assessment_builder import request_submission_ai_assessment_async

    sub = (
        await db.execute(select(Submission).where(Submission.id == submission_id))
    ).scalar_one_or_none()
    if not sub:
        raise HTTPException(status_code=404, detail="Submission not found")

    can_view, _ = await _can_view_submission(db, user, sub)
    if not can_view:
        raise HTTPException(status_code=403, detail="Not permitted to access this submission")
    if sub.status not in ("analyzed", "reviewed"):
        raise HTTPException(status_code=400, detail="Audio analysis must finish before generating AI insights")

    ai_rec, should_dispatch = await request_submission_ai_assessment_async(db, sub, force=force)
    if should_dispatch:
        try:
            await dispatch_ai_job(kind="submission", target_id=str(sub.id), force=force)
        except TaskDispatchError as exc:
            logger.error("Failed to dispatch AI job for submission %s: %s", sub.id, exc)
            if ai_rec is not None:
                ai_rec.status = "failed"
                ai_rec.error_message = str(exc)[:500]
                await db.commit()
                await db.refresh(ai_rec)
    await db.refresh(sub, ["ai_assessment"])
    return await get_submission_detail(submission_id=submission_id, user=user, db=db)


@router.put("/submissions/{submission_id}/review", response_model=SubmissionDetailOut)
async def submit_teacher_review(
    submission_id: uuid.UUID,
    body: SubmissionReviewRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    sub = (
        await db.execute(select(Submission).where(Submission.id == submission_id))
    ).scalar_one_or_none()
    if not sub:
        raise HTTPException(status_code=404, detail="Submission not found")

    if not await can_teacher_access_assignment(db, user, sub.assignment):
        raise HTTPException(status_code=403, detail="Only assigned teachers can review this submission")

    if body.teacher_overall_feedback is not None:
        sub.teacher_overall_feedback = body.teacher_overall_feedback

    if body.mark_reviewed:
        sub.review_status = "reviewed"
        if sub.status == "analyzed":
            sub.status = "reviewed"
        sub.reviewed_by = user.id
        sub.reviewed_at = datetime.now(timezone.utc)

    await db.flush()
    await db.refresh(sub)
    return await get_submission_detail(sub.id, user=user, db=db)


@router.post("/submissions/{submission_id}/comments", response_model=FeedbackCommentOut, status_code=status.HTTP_201_CREATED)
async def add_timestamp_comment(
    submission_id: uuid.UUID,
    start_seconds: float = Form(...),
    end_seconds: float = Form(...),
    comment_text: str = Form(...),
    category: str = Form("general"),
    voice_file: UploadFile | None = File(None),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    sub = (
        await db.execute(select(Submission).where(Submission.id == submission_id))
    ).scalar_one_or_none()
    if not sub:
        raise HTTPException(status_code=404, detail="Submission not found")

    if not await can_teacher_access_assignment(db, user, sub.assignment):
        raise HTTPException(status_code=403, detail="Only assigned teachers can add feedback comments")

    if start_seconds < 0 or end_seconds < start_seconds:
        raise HTTPException(status_code=400, detail="Invalid timestamp range")
    if not comment_text.strip():
        raise HTTPException(status_code=400, detail="Comment text is required")

    allowed_cats = {"pitch", "rhythm", "tempo", "technique", "praise", "general"}
    if category not in allowed_cats:
        category = "general"

    voice_key = None
    voice_url = None
    if voice_file and voice_file.filename:
        ext = "." + voice_file.filename.rsplit(".", 1)[-1].lower() if "." in voice_file.filename else ""
        if ext not in ALLOWED_EXTENSIONS:
            raise HTTPException(status_code=400, detail=f"Unsupported voice format: {ext}")
        content = await voice_file.read()
        if len(content) > 25 * 1024 * 1024:
            raise HTTPException(status_code=413, detail="Voice feedback file too large (max 25MB)")
        voice_key, voice_url = await save_upload(content, voice_file.filename)

    try:
        comment = SubmissionFeedbackComment(
            submission_id=sub.id,
            teacher_id=user.id,
            start_seconds=round(start_seconds, 2),
            end_seconds=round(end_seconds, 2),
            comment_text=comment_text.strip(),
            category=category,
            voice_storage_key=voice_key,
            voice_url=voice_url,
        )
        db.add(comment)
        await db.flush()
        await db.refresh(comment)
        return _serialize_comment(comment)
    except Exception:
        await db.rollback()
        if voice_key:
            try:
                await delete_stored_object(voice_key)
            except Exception:
                pass
        raise


@router.patch("/submissions/{submission_id}/comments/{comment_id}", response_model=FeedbackCommentOut)
async def update_timestamp_comment(
    submission_id: uuid.UUID,
    comment_id: uuid.UUID,
    body: FeedbackCommentUpdate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    comment = (
        await db.execute(
            select(SubmissionFeedbackComment).where(
                SubmissionFeedbackComment.id == comment_id,
                SubmissionFeedbackComment.submission_id == submission_id,
            )
        )
    ).scalar_one_or_none()
    if not comment:
        raise HTTPException(status_code=404, detail="Feedback comment not found")

    sub = (
        await db.execute(select(Submission).where(Submission.id == submission_id))
    ).scalar_one()
    mem = await get_user_org_membership(db, user.id, sub.assignment.organisation_id)
    if comment.teacher_id != user.id and not (mem and mem.role == "org_admin"):
        raise HTTPException(status_code=403, detail="Not permitted to edit this comment")

    new_start = body.start_seconds if body.start_seconds is not None else comment.start_seconds
    new_end = body.end_seconds if body.end_seconds is not None else comment.end_seconds
    if new_end < new_start:
        raise HTTPException(status_code=400, detail="End time cannot be before start time")

    comment.start_seconds = round(new_start, 2)
    comment.end_seconds = round(new_end, 2)
    if body.comment_text is not None:
        comment.comment_text = body.comment_text.strip()
    if body.category is not None:
        comment.category = body.category

    await db.flush()
    await db.refresh(comment)
    return _serialize_comment(comment)


@router.delete("/submissions/{submission_id}/comments/{comment_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_timestamp_comment(
    submission_id: uuid.UUID,
    comment_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    comment = (
        await db.execute(
            select(SubmissionFeedbackComment).where(
                SubmissionFeedbackComment.id == comment_id,
                SubmissionFeedbackComment.submission_id == submission_id,
            )
        )
    ).scalar_one_or_none()
    if not comment:
        raise HTTPException(status_code=404, detail="Feedback comment not found")

    sub = (
        await db.execute(select(Submission).where(Submission.id == submission_id))
    ).scalar_one()
    mem = await get_user_org_membership(db, user.id, sub.assignment.organisation_id)
    if comment.teacher_id != user.id and not (mem and mem.role == "org_admin"):
        raise HTTPException(status_code=403, detail="Not permitted to delete this comment")

    voice_key = comment.voice_storage_key
    await db.delete(comment)
    await db.commit()
    if voice_key:
        try:
            await delete_unreferenced_storage_keys(db, [voice_key])
        except Exception as exc:
            logger.warning("Failed to delete voice feedback object '%s': %s", voice_key, exc)
