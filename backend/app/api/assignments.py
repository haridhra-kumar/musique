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
from ..models.education import (
    Assignment,
    AssignmentTarget,
    ClassStudent,
    ClassTeacher,
    PracticeClass,
    ReferenceTrack,
    Submission,
)
from ..models.user import User
from ..schemas.education import (
    AssignmentCreate,
    AssignmentDetailOut,
    AssignmentSummaryOut,
    AssignmentUpdate,
    ReferenceTrackOut,
    StudentDashboardOut,
    SubmissionSummaryOut,
    TeacherDashboardOut,
)
from ..services.education import (
    _ensure_aware,
    can_teacher_access_assignment,
    compute_assignment_effective_status,
    get_assignment_targeted_student_ids,
    get_user_org_membership,
    is_student_targeted_for_assignment,
    is_teacher_for_class,
    require_org_membership,
)
from ..services.storage import delete_stored_object, delete_unreferenced_storage_keys, save_upload
from ..services.task_dispatcher import TaskDispatchError, dispatch_reference_track_job

logger = logging.getLogger("audiocoach.api.assignments")
router = APIRouter(prefix="/assignments", tags=["assignments"])
settings = get_settings()

ALLOWED_EXTENSIONS = {
    ".mp3", ".wav", ".mp4", ".mov", ".mkv", ".avi", ".webm",
    ".m4a", ".aac", ".flac", ".ogg", ".m4v", ".wma",
}


def _serialize_ref_track(track: ReferenceTrack) -> ReferenceTrackOut:
    aj = track.analysis_json or {}
    return ReferenceTrackOut(
        id=track.id,
        organisation_id=track.organisation_id,
        title=track.title,
        file_name=track.file_name,
        media_url=f"/api/media/reference/{track.id}",
        duration_seconds=track.duration_seconds,
        analysis_status=track.analysis_status,
        analysis_error=track.analysis_error,
        key_detected=track.key_detected,
        tempo_bpm=track.tempo_bpm,
        pitch_data=aj.get("pitch_data", []),
        waveform_data=aj.get("waveform_data", []),
        created_at=track.created_at,
    )


def _serialize_submission_summary(sub: Submission) -> SubmissionSummaryOut:
    due = _ensure_aware(sub.assignment.due_date) if sub.assignment else None
    is_overdue = bool(due and _ensure_aware(sub.submitted_at) and _ensure_aware(sub.submitted_at) > due)
    from ..services.assessment_builder import serialize_ai_assessment

    ai_rec = sub.ai_assessment
    ai_status = None
    if sub.status in ("analyzed", "reviewed") or ai_rec is not None:
        ai_status, _ = serialize_ai_assessment(ai_rec, include_teacher=False)
    ai_headline = None
    ai_attention = False
    if ai_rec and ai_rec.status == "completed" and isinstance(ai_rec.payload_json, dict):
        pe = ai_rec.payload_json.get("performance_explanation") or {}
        ti = ai_rec.payload_json.get("teacher_insights") or {}
        ai_headline = pe.get("overall_summary")
        ai_attention = bool(ti.get("attention_needed", False))
    low_det = any(
        s is not None and s < 65
        for s in (sub.overall_comparison_score, sub.pitch_accuracy_score, sub.rhythm_accuracy_score)
    )
    return SubmissionSummaryOut(
        id=sub.id,
        assignment_id=sub.assignment_id,
        assignment_title=sub.assignment.title if sub.assignment else None,
        class_name=(
            sub.assignment.practice_class.name
            if sub.assignment and sub.assignment.practice_class
            else None
        ),
        student_id=sub.student_id,
        student_name=sub.student.name if sub.student else None,
        student_email=sub.student.email if sub.student else None,
        analysis_id=sub.analysis_id,
        file_name=sub.file_name,
        attempt_number=sub.attempt_number,
        status=sub.status,
        review_status=sub.review_status,
        error_message=sub.error_message,
        overall_comparison_score=sub.overall_comparison_score,
        pitch_accuracy_score=sub.pitch_accuracy_score,
        rhythm_accuracy_score=sub.rhythm_accuracy_score,
        tempo_accuracy_score=sub.tempo_accuracy_score,
        overall_personal_score=sub.analysis.overall_score if sub.analysis else None,
        teacher_overall_feedback=sub.teacher_overall_feedback,
        key_mode=sub.assignment.key_mode if sub.assignment else None,
        comments_count=len(sub.comments or []),
        ai_assessment_status=ai_status,
        ai_summary_headline=ai_headline,
        needs_attention=bool(ai_attention or low_det),
        due_date=sub.assignment.due_date if sub.assignment else None,
        is_overdue=is_overdue,
        submitted_at=sub.submitted_at,
        reviewed_at=sub.reviewed_at,
    )


async def _serialize_assignment_summary(
    db: AsyncSession,
    a: Assignment,
    viewer: User,
    is_student_view: bool,
) -> AssignmentSummaryOut:
    targets = await get_assignment_targeted_student_ids(db, a)
    subs = (
        await db.execute(
            select(Submission)
            .where(Submission.assignment_id == a.id)
            .order_by(Submission.submitted_at.desc())
        )
    ).scalars().all()

    stu_sub = next((s for s in subs if s.student_id == viewer.id), None)
    submitted_students = {
        s.student_id for s in subs if s.status in ("analyzed", "reviewed", "processing")
    }
    eff = compute_assignment_effective_status(
        a,
        student_submission=stu_sub,
        targeted_count=len(targets),
        submitted_count=len(submitted_students),
        is_student_view=is_student_view,
    )

    return AssignmentSummaryOut(
        id=a.id,
        title=a.title,
        instructions=a.instructions,
        class_id=a.class_id,
        class_name=a.practice_class.name if a.practice_class else None,
        teacher_id=a.teacher_id,
        teacher_name=a.teacher.name if a.teacher else None,
        reference_track_id=a.reference_track_id,
        reference_track_title=a.reference_track.title if a.reference_track else None,
        due_date=a.due_date,
        status=a.status,
        effective_status=eff,
        target_mode=a.target_mode,
        allow_resubmission=a.allow_resubmission,
        key_mode=a.key_mode or "allow_octave",
        targeted_count=len(targets),
        submitted_count=len(submitted_students),
        pending_review_count=sum(
            1 for s in subs if s.review_status == "pending" and s.status == "analyzed"
        ),
        reviewed_count=sum(1 for s in subs if s.review_status == "reviewed"),
        my_submission_id=stu_sub.id if stu_sub else None,
        my_submission_status=stu_sub.status if stu_sub else None,
        my_review_status=stu_sub.review_status if stu_sub else None,
        my_score=stu_sub.overall_comparison_score if stu_sub else None,
        created_at=a.created_at,
        updated_at=a.updated_at,
    )


# ── Reference Tracks ─────────────────────────────────────────────────────────


@router.post("/reference-tracks", response_model=ReferenceTrackOut, status_code=status.HTTP_201_CREATED)
async def upload_reference_track(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    title: str = Form(...),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    mem = await require_org_membership(db, user, allowed_org_roles=("org_admin", "teacher"))
    if not file.filename:
        raise HTTPException(status_code=400, detail="No audio file provided")

    ext = "." + file.filename.rsplit(".", 1)[-1].lower() if "." in file.filename else ""
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(status_code=400, detail=f"Unsupported audio format: {ext}")

    content = await file.read()
    if len(content) > settings.max_file_size_mb * 1024 * 1024:
        raise HTTPException(
            status_code=413, detail=f"File too large (max {settings.max_file_size_mb}MB)"
        )

    storage_key, file_url = await save_upload(content, file.filename)

    track = ReferenceTrack(
        organisation_id=mem.organisation_id,
        uploaded_by=user.id,
        title=title.strip() or file.filename,
        file_name=file.filename,
        storage_key=storage_key,
        file_url=file_url,
        analysis_status="processing",
    )
    try:
        db.add(track)
        await db.commit()
        await db.refresh(track)
    except Exception:
        await db.rollback()
        try:
            await delete_stored_object(storage_key)
        except Exception:
            pass
        raise

    try:
        await dispatch_reference_track_job(
            track_id=str(track.id),
            storage_key=storage_key,
            background_tasks=background_tasks,
        )
    except TaskDispatchError as exc:
        logger.error("Failed to dispatch reference track %s: %s", track.id, exc)
        track.analysis_status = "failed"
        track.analysis_error = str(exc)[:500]
        await db.commit()
        raise HTTPException(
            status_code=503,
            detail="Unable to start reference track analysis job. Please retry shortly.",
        )

    return _serialize_ref_track(track)


@router.get("/reference-tracks", response_model=list[ReferenceTrackOut])
async def list_reference_tracks(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    mem = await require_org_membership(db, user, allowed_org_roles=("org_admin", "teacher"))
    stmt = (
        select(ReferenceTrack)
        .where(ReferenceTrack.organisation_id == mem.organisation_id)
        .order_by(ReferenceTrack.created_at.desc())
    )
    if mem.role == "teacher":
        stmt = stmt.where(ReferenceTrack.uploaded_by == user.id)
    tracks = (await db.execute(stmt)).scalars().all()
    return [_serialize_ref_track(t) for t in tracks]


@router.get("/reference-tracks/{track_id}", response_model=ReferenceTrackOut)
async def get_reference_track(
    track_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    track = (
        await db.execute(select(ReferenceTrack).where(ReferenceTrack.id == track_id))
    ).scalar_one_or_none()
    if not track:
        raise HTTPException(status_code=404, detail="Reference track not found")

    mem = await get_user_org_membership(db, user.id, track.organisation_id)
    if not mem:
        raise HTTPException(status_code=403, detail="Not permitted to access this reference track")

    return _serialize_ref_track(track)


# ── Dashboards ───────────────────────────────────────────────────────────────


@router.get("/dashboard/teacher", response_model=TeacherDashboardOut)
async def get_teacher_dashboard(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    mem = await get_user_org_membership(db, user.id)
    if not mem or mem.role not in ("teacher", "org_admin"):
        raise HTTPException(status_code=403, detail="Teacher or Admin access required")

    from .classes import _serialize_class

    class_stmt = select(PracticeClass).where(
        PracticeClass.organisation_id == mem.organisation_id,
        PracticeClass.archived.is_(False),
    )
    if mem.role == "teacher":
        assigned_ids = select(ClassTeacher.class_id).where(ClassTeacher.teacher_id == user.id)
        class_stmt = class_stmt.where(
            (PracticeClass.id.in_(assigned_ids)) | (PracticeClass.created_by == user.id)
        )
    classes = (await db.execute(class_stmt.order_by(PracticeClass.created_at.desc()))).scalars().all()
    class_ids = [c.id for c in classes]

    total_students = 0
    if class_ids:
        stu_ids = (
            await db.execute(
                select(ClassStudent.student_id)
                .where(ClassStudent.class_id.in_(class_ids), ClassStudent.status == "active")
                .distinct()
            )
        ).scalars().all()
        total_students = len(stu_ids)

    assign_stmt = select(Assignment).where(
        Assignment.organisation_id == mem.organisation_id,
        Assignment.status == "published",
    )
    if mem.role == "teacher":
        if class_ids:
            assign_stmt = assign_stmt.where(
                (Assignment.teacher_id == user.id) | (Assignment.class_id.in_(class_ids))
            )
        else:
            assign_stmt = assign_stmt.where(Assignment.teacher_id == user.id)

    assignments = (await db.execute(assign_stmt)).scalars().all()
    a_ids = [a.id for a in assignments]

    subs: list[Submission] = []
    if a_ids:
        subs = (
            await db.execute(
                select(Submission)
                .where(Submission.assignment_id.in_(a_ids))
                .order_by(Submission.updated_at.desc())
            )
        ).scalars().all()

    pending_count = sum(1 for s in subs if s.review_status == "pending" and s.status == "analyzed")
    reviewed_subs = [s for s in subs if s.review_status == "reviewed"]
    reviewed_subs.sort(
        key=lambda s: _ensure_aware(s.reviewed_at) or _ensure_aware(s.updated_at) or datetime.min.replace(tzinfo=timezone.utc),
        reverse=True,
    )

    now = datetime.now(timezone.utc)
    with_due = [
        a for a in assignments
        if a.due_date is not None and _ensure_aware(a.due_date) >= now
    ]
    with_due.sort(key=lambda a: _ensure_aware(a.due_date) or now)
    upcoming_summaries = [
        await _serialize_assignment_summary(db, a, user, is_student_view=False)
        for a in with_due[:5]
    ]

    from ..services.assessment_builder import build_teacher_assessment_cards

    return TeacherDashboardOut(
        assigned_classes_count=len(classes),
        total_students_count=total_students,
        active_assignments_count=len(assignments),
        pending_submissions_count=pending_count,
        recently_reviewed=[_serialize_submission_summary(s) for s in reviewed_subs[:5]],
        upcoming_deadlines=upcoming_summaries,
        assigned_classes=[await _serialize_class(db, c) for c in classes],
        automated_assessments=build_teacher_assessment_cards(subs),
    )


@router.get("/dashboard/student", response_model=StudentDashboardOut)
async def get_student_dashboard(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    from ..services.assessment_builder import build_student_latest_assessment

    latest_assessment = await build_student_latest_assessment(db, user.id)
    mem = await get_user_org_membership(db, user.id)
    if not mem:
        return StudentDashboardOut(
            assigned_tasks_count=0,
            pending_submissions_count=0,
            completed_assignments_count=0,
            upcoming_tasks=[],
            recent_feedback=[],
            classes_count=0,
            latest_assessment=latest_assessment,
        )

    enrolled_class_ids = (
        await db.execute(
            select(ClassStudent.class_id).where(
                ClassStudent.student_id == user.id,
                ClassStudent.status == "active",
            )
        )
    ).scalars().all()

    # Published assignments for this student (class-wide or specifically targeted)
    targeted_a_ids = (
        await db.execute(
            select(AssignmentTarget.assignment_id).where(AssignmentTarget.student_id == user.id)
        )
    ).scalars().all()

    assign_stmt = select(Assignment).where(
        Assignment.organisation_id == mem.organisation_id,
        Assignment.status == "published",
    )
    if enrolled_class_ids and targeted_a_ids:
        assign_stmt = assign_stmt.where(
            ((Assignment.target_mode == "class") & (Assignment.class_id.in_(enrolled_class_ids)))
            | ((Assignment.target_mode == "selected_students") & (Assignment.id.in_(targeted_a_ids)))
        )
    elif enrolled_class_ids:
        assign_stmt = assign_stmt.where(
            (Assignment.target_mode == "class") & (Assignment.class_id.in_(enrolled_class_ids))
        )
    elif targeted_a_ids:
        assign_stmt = assign_stmt.where(
            (Assignment.target_mode == "selected_students") & (Assignment.id.in_(targeted_a_ids))
        )
    else:
        return StudentDashboardOut(
            assigned_tasks_count=0,
            pending_submissions_count=0,
            completed_assignments_count=0,
            upcoming_tasks=[],
            recent_feedback=[],
            classes_count=0,
            latest_assessment=latest_assessment,
        )

    assignments = (
        await db.execute(assign_stmt.order_by(Assignment.due_date.asc().nulls_last(), Assignment.created_at.desc()))
    ).scalars().all()

    summaries = [
        await _serialize_assignment_summary(db, a, user, is_student_view=True)
        for a in assignments
    ]
    completed_count = sum(1 for s in summaries if s.effective_status == "completed")
    pending_count = sum(1 for s in summaries if s.effective_status != "completed")
    upcoming = [s for s in summaries if s.effective_status != "completed"][:6] or summaries[:4]

    recent_subs = (
        await db.execute(
            select(Submission)
            .where(Submission.student_id == user.id, Submission.review_status == "reviewed")
            .order_by(Submission.reviewed_at.desc().nulls_last(), Submission.updated_at.desc())
            .limit(5)
        )
    ).scalars().all()

    return StudentDashboardOut(
        assigned_tasks_count=len(summaries),
        pending_submissions_count=pending_count,
        completed_assignments_count=completed_count,
        upcoming_tasks=upcoming,
        recent_feedback=[_serialize_submission_summary(s) for s in recent_subs],
        classes_count=len(enrolled_class_ids),
        latest_assessment=latest_assessment,
    )


# ── Assignments CRUD ─────────────────────────────────────────────────────────


@router.get("", response_model=list[AssignmentSummaryOut])
async def list_assignments(
    class_id: uuid.UUID | None = None,
    status_filter: str | None = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    mem = await get_user_org_membership(db, user.id)
    if not mem:
        return []

    is_staff = mem.role in ("teacher", "org_admin")
    stmt = select(Assignment).where(Assignment.organisation_id == mem.organisation_id)
    if class_id:
        stmt = stmt.where(Assignment.class_id == class_id)

    if is_staff:
        if mem.role == "teacher":
            assigned_c_ids = select(ClassTeacher.class_id).where(ClassTeacher.teacher_id == user.id)
            stmt = stmt.where(
                (Assignment.teacher_id == user.id) | (Assignment.class_id.in_(assigned_c_ids))
            )
    else:
        stmt = stmt.where(Assignment.status == "published")

    stmt = stmt.order_by(Assignment.created_at.desc())
    rows = (await db.execute(stmt)).scalars().all()

    result: list[AssignmentSummaryOut] = []
    for a in rows:
        if not is_staff:
            if not await is_student_targeted_for_assignment(db, user.id, a):
                continue
        summary = await _serialize_assignment_summary(db, a, user, is_student_view=not is_staff)
        if status_filter and status_filter != "all":
            if summary.effective_status != status_filter:
                continue
        elif not status_filter and summary.effective_status == "archived":
            continue
        result.append(summary)

    return result


@router.post("", response_model=AssignmentDetailOut, status_code=status.HTTP_201_CREATED)
async def create_assignment(
    body: AssignmentCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    mem = await require_org_membership(db, user, allowed_org_roles=("org_admin", "teacher"))

    if body.class_id:
        p_class = (
            await db.execute(
                select(PracticeClass).where(
                    PracticeClass.id == body.class_id,
                    PracticeClass.organisation_id == mem.organisation_id,
                )
            )
        ).scalar_one_or_none()
        if not p_class:
            raise HTTPException(status_code=404, detail="Class not found")
        if not await is_teacher_for_class(db, user, p_class):
            raise HTTPException(status_code=403, detail="Not assigned to this class")
    elif body.target_mode == "class":
        raise HTTPException(status_code=400, detail="Please select a class or target specific students")

    if body.reference_track_id:
        track = (
            await db.execute(
                select(ReferenceTrack).where(
                    ReferenceTrack.id == body.reference_track_id,
                    ReferenceTrack.organisation_id == mem.organisation_id,
                )
            )
        ).scalar_one_or_none()
        if not track:
            raise HTTPException(status_code=404, detail="Reference track not found")

    if body.target_mode == "selected_students" and not body.target_student_ids:
        raise HTTPException(status_code=400, detail="Select at least one student")

    assignment = Assignment(
        organisation_id=mem.organisation_id,
        class_id=body.class_id,
        teacher_id=user.id,
        reference_track_id=body.reference_track_id,
        title=body.title.strip(),
        instructions=body.instructions,
        due_date=body.due_date,
        status=body.status,
        target_mode=body.target_mode,
        allow_resubmission=body.allow_resubmission,
        key_mode=body.key_mode,
    )
    db.add(assignment)
    await db.flush()

    if body.target_mode == "selected_students":
        for sid in set(body.target_student_ids):
            db.add(AssignmentTarget(assignment_id=assignment.id, student_id=sid))
        await db.flush()

    await db.refresh(assignment)
    return await get_assignment_detail(assignment.id, user=user, db=db)


@router.get("/{assignment_id}", response_model=AssignmentDetailOut)
async def get_assignment_detail(
    assignment_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    a = (
        await db.execute(select(Assignment).where(Assignment.id == assignment_id))
    ).scalar_one_or_none()
    if not a:
        raise HTTPException(status_code=404, detail="Assignment not found")

    is_staff = await can_teacher_access_assignment(db, user, a)
    is_student = await is_student_targeted_for_assignment(db, user.id, a)
    if not is_staff and not is_student:
        raise HTTPException(status_code=403, detail="You do not have access to this assignment")

    summary = await _serialize_assignment_summary(db, a, user, is_student_view=not is_staff)
    target_ids = await get_assignment_targeted_student_ids(db, a)

    my_subs = (
        await db.execute(
            select(Submission)
            .where(Submission.assignment_id == a.id, Submission.student_id == user.id)
            .order_by(Submission.submitted_at.desc())
        )
    ).scalars().all()

    return AssignmentDetailOut(
        **summary.model_dump(),
        reference_track=_serialize_ref_track(a.reference_track) if a.reference_track else None,
        target_student_ids=target_ids if is_staff else [],
        my_submissions=[_serialize_submission_summary(s) for s in my_subs],
    )


@router.patch("/{assignment_id}", response_model=AssignmentDetailOut)
async def update_assignment(
    assignment_id: uuid.UUID,
    body: AssignmentUpdate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    a = (
        await db.execute(select(Assignment).where(Assignment.id == assignment_id))
    ).scalar_one_or_none()
    if not a:
        raise HTTPException(status_code=404, detail="Assignment not found")
    if not await can_teacher_access_assignment(db, user, a):
        raise HTTPException(status_code=403, detail="Not permitted to edit this assignment")

    if body.title is not None:
        a.title = body.title.strip()
    if body.instructions is not None:
        a.instructions = body.instructions
    if body.class_id is not None:
        a.class_id = body.class_id
    if body.reference_track_id is not None:
        a.reference_track_id = body.reference_track_id
    if body.due_date is not None:
        a.due_date = body.due_date
    if body.status is not None:
        a.status = body.status
    if body.allow_resubmission is not None:
        a.allow_resubmission = body.allow_resubmission
    if body.key_mode is not None:
        a.key_mode = body.key_mode
    if body.target_mode is not None:
        a.target_mode = body.target_mode

    if body.target_student_ids is not None:
        old_targets = (
            await db.execute(select(AssignmentTarget).where(AssignmentTarget.assignment_id == a.id))
        ).scalars().all()
        for t in old_targets:
            await db.delete(t)
        await db.flush()
        for sid in set(body.target_student_ids):
            db.add(AssignmentTarget(assignment_id=a.id, student_id=sid))

    await db.flush()
    await db.refresh(a)
    return await get_assignment_detail(a.id, user=user, db=db)


@router.delete("/{assignment_id}", status_code=status.HTTP_204_NO_CONTENT)
async def archive_or_delete_assignment(
    assignment_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    a = (
        await db.execute(select(Assignment).where(Assignment.id == assignment_id))
    ).scalar_one_or_none()
    if not a:
        raise HTTPException(status_code=404, detail="Assignment not found")
    if not await can_teacher_access_assignment(db, user, a):
        raise HTTPException(status_code=403, detail="Not permitted")

    if a.status == "draft":
        subs = (
            await db.execute(select(Submission).where(Submission.assignment_id == a.id))
        ).scalars().all()
        candidate_keys: list[str] = []
        for s in subs:
            if s.storage_key:
                candidate_keys.append(s.storage_key)
            for c in s.comments or []:
                if c.voice_storage_key:
                    candidate_keys.append(c.voice_storage_key)

        await db.delete(a)
        await db.commit()
        if candidate_keys:
            try:
                await delete_unreferenced_storage_keys(db, candidate_keys)
            except Exception as exc:
                logger.warning("Failed to clean up draft assignment objects: %s", exc)
    else:
        a.status = "archived"
        await db.flush()
