from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..database import get_db
from ..dependencies import get_current_user
from ..models.education import (
    Assignment,
    ClassStudent,
    ClassTeacher,
    OrganisationMembership,
    PracticeClass,
    Submission,
)
from ..models.user import User
from ..schemas.education import (
    AddStudentRequest,
    AssignmentSummaryOut,
    AssignTeacherRequest,
    ClassMemberPerson,
    PracticeClassCreate,
    PracticeClassDetailOut,
    PracticeClassOut,
    PracticeClassUpdate,
    StudentClassHistoryOut,
    SubmissionSummaryOut,
)
from ..services.auth import generate_code
from ..services.education import (
    compute_assignment_effective_status,
    get_assignment_targeted_student_ids,
    get_user_org_membership,
    is_student_in_class,
    is_teacher_for_class,
    require_org_membership,
)

router = APIRouter(prefix="/classes", tags=["classes"])


async def _serialize_class(db: AsyncSession, p_class: PracticeClass) -> PracticeClassOut:
    teachers_rows = (
        await db.execute(
            select(ClassTeacher, User)
            .join(User, User.id == ClassTeacher.teacher_id)
            .where(ClassTeacher.class_id == p_class.id)
        )
    ).all()

    student_count = (
        await db.execute(
            select(func.count(ClassStudent.id)).where(
                ClassStudent.class_id == p_class.id,
                ClassStudent.status == "active",
            )
        )
    ).scalar() or 0

    assignment_count = (
        await db.execute(
            select(func.count(Assignment.id)).where(
                Assignment.class_id == p_class.id,
                Assignment.status != "archived",
            )
        )
    ).scalar() or 0

    teachers = [
        ClassMemberPerson(id=u.id, name=u.name, email=u.email, joined_at=ct.assigned_at)
        for ct, u in teachers_rows
    ]

    return PracticeClassOut(
        id=p_class.id,
        organisation_id=p_class.organisation_id,
        name=p_class.name,
        description=p_class.description,
        instrument_focus=p_class.instrument_focus,
        join_code=p_class.join_code,
        archived=p_class.archived,
        teacher_count=len(teachers),
        student_count=student_count,
        assignment_count=assignment_count,
        teachers=teachers,
        created_at=p_class.created_at,
    )


@router.get("", response_model=list[PracticeClassOut])
async def list_classes(
    include_archived: bool = False,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    mem = await get_user_org_membership(db, user.id)
    if not mem:
        return []

    stmt = select(PracticeClass).where(PracticeClass.organisation_id == mem.organisation_id)
    if not include_archived:
        stmt = stmt.where(PracticeClass.archived.is_(False))

    if mem.role == "org_admin":
        pass
    elif mem.role == "teacher":
        assigned_ids = select(ClassTeacher.class_id).where(ClassTeacher.teacher_id == user.id)
        stmt = stmt.where(
            (PracticeClass.id.in_(assigned_ids)) | (PracticeClass.created_by == user.id)
        )
    else:
        enrolled_ids = select(ClassStudent.class_id).where(
            ClassStudent.student_id == user.id,
            ClassStudent.status == "active",
        )
        stmt = stmt.where(PracticeClass.id.in_(enrolled_ids))

    stmt = stmt.order_by(PracticeClass.created_at.desc())
    classes = (await db.execute(stmt)).scalars().all()
    return [await _serialize_class(db, c) for c in classes]


@router.post("", response_model=PracticeClassOut, status_code=status.HTTP_201_CREATED)
async def create_class(
    body: PracticeClassCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    mem = await require_org_membership(db, user, allowed_org_roles=("org_admin", "teacher"))
    p_class = PracticeClass(
        organisation_id=mem.organisation_id,
        name=body.name.strip(),
        description=body.description,
        instrument_focus=body.instrument_focus,
        join_code=generate_code("CLS"),
        created_by=user.id,
    )
    db.add(p_class)
    await db.flush()

    if mem.role == "teacher":
        db.add(ClassTeacher(class_id=p_class.id, teacher_id=user.id))
        await db.flush()

    return await _serialize_class(db, p_class)


@router.get("/{class_id}", response_model=PracticeClassDetailOut)
async def get_class_detail(
    class_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    p_class = (
        await db.execute(select(PracticeClass).where(PracticeClass.id == class_id))
    ).scalar_one_or_none()
    if not p_class:
        raise HTTPException(status_code=404, detail="Class not found")

    is_staff = await is_teacher_for_class(db, user, p_class)
    is_student = await is_student_in_class(db, user.id, p_class.id)
    if not is_staff and not is_student:
        raise HTTPException(status_code=403, detail="You do not have access to this class")

    base = await _serialize_class(db, p_class)

    students_list: list[ClassMemberPerson] = []
    if is_staff:
        stu_rows = (
            await db.execute(
                select(ClassStudent, User)
                .join(User, User.id == ClassStudent.student_id)
                .where(ClassStudent.class_id == p_class.id, ClassStudent.status == "active")
                .order_by(User.name.asc())
            )
        ).all()

        class_assignment_ids = (
            await db.execute(
                select(Assignment.id).where(
                    Assignment.class_id == p_class.id,
                    Assignment.status == "published",
                )
            )
        ).scalars().all()

        for cs, stu in stu_rows:
            subs = []
            if class_assignment_ids:
                subs = (
                    await db.execute(
                        select(Submission).where(
                            Submission.student_id == stu.id,
                            Submission.assignment_id.in_(class_assignment_ids),
                        )
                    )
                ).scalars().all()
            completed_assignments = len({s.assignment_id for s in subs if s.status in ("analyzed", "reviewed")})
            scores = [s.overall_comparison_score for s in subs if s.overall_comparison_score is not None]
            avg_score = round(sum(scores) / len(scores), 1) if scores else None

            students_list.append(
                ClassMemberPerson(
                    id=stu.id,
                    name=stu.name,
                    email=stu.email,
                    joined_at=cs.joined_at,
                    submissions_count=len(subs),
                    completed_assignments=completed_assignments,
                    avg_score=avg_score,
                )
            )

    # Assignments for this class
    assign_stmt = select(Assignment).where(
        Assignment.class_id == p_class.id,
        Assignment.status != "archived",
    )
    if not is_staff:
        assign_stmt = assign_stmt.where(Assignment.status == "published")
    assign_stmt = assign_stmt.order_by(Assignment.created_at.desc())
    assign_rows = (await db.execute(assign_stmt)).scalars().all()

    assignments_out: list[AssignmentSummaryOut] = []
    for a in assign_rows:
        targets = await get_assignment_targeted_student_ids(db, a)
        subs = (
            await db.execute(select(Submission).where(Submission.assignment_id == a.id))
        ).scalars().all()
        stu_sub = next((s for s in subs if s.student_id == user.id), None)
        submitted_students = {s.student_id for s in subs if s.status in ("analyzed", "reviewed", "processing")}

        eff = compute_assignment_effective_status(
            a,
            student_submission=stu_sub,
            targeted_count=len(targets),
            submitted_count=len(submitted_students),
            is_student_view=not is_staff,
        )
        assignments_out.append(
            AssignmentSummaryOut(
                id=a.id,
                title=a.title,
                instructions=a.instructions,
                class_id=a.class_id,
                class_name=p_class.name,
                teacher_id=a.teacher_id,
                teacher_name=a.teacher.name if a.teacher else None,
                reference_track_id=a.reference_track_id,
                reference_track_title=a.reference_track.title if a.reference_track else None,
                due_date=a.due_date,
                status=a.status,
                effective_status=eff,
                target_mode=a.target_mode,
                allow_resubmission=a.allow_resubmission,
                targeted_count=len(targets),
                submitted_count=len(submitted_students),
                pending_review_count=sum(1 for s in subs if s.review_status == "pending" and s.status == "analyzed"),
                reviewed_count=sum(1 for s in subs if s.review_status == "reviewed"),
                my_submission_id=stu_sub.id if stu_sub else None,
                my_submission_status=stu_sub.status if stu_sub else None,
                my_review_status=stu_sub.review_status if stu_sub else None,
                my_score=stu_sub.overall_comparison_score if stu_sub else None,
                created_at=a.created_at,
                updated_at=a.updated_at,
            )
        )

    return PracticeClassDetailOut(
        **base.model_dump(),
        students=students_list,
        assignments=assignments_out,
    )


@router.patch("/{class_id}", response_model=PracticeClassOut)
async def update_class(
    class_id: uuid.UUID,
    body: PracticeClassUpdate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    p_class = (
        await db.execute(select(PracticeClass).where(PracticeClass.id == class_id))
    ).scalar_one_or_none()
    if not p_class:
        raise HTTPException(status_code=404, detail="Class not found")
    if not await is_teacher_for_class(db, user, p_class):
        raise HTTPException(status_code=403, detail="Not permitted to edit this class")

    if body.name is not None:
        p_class.name = body.name.strip()
    if body.description is not None:
        p_class.description = body.description
    if body.instrument_focus is not None:
        p_class.instrument_focus = body.instrument_focus
    if body.archived is not None:
        p_class.archived = body.archived
    await db.flush()
    return await _serialize_class(db, p_class)


@router.post("/{class_id}/regenerate-code", response_model=PracticeClassOut)
async def regenerate_class_code(
    class_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    p_class = (
        await db.execute(select(PracticeClass).where(PracticeClass.id == class_id))
    ).scalar_one_or_none()
    if not p_class:
        raise HTTPException(status_code=404, detail="Class not found")
    if not await is_teacher_for_class(db, user, p_class):
        raise HTTPException(status_code=403, detail="Not permitted")
    p_class.join_code = generate_code("CLS")
    await db.flush()
    return await _serialize_class(db, p_class)


@router.post("/{class_id}/teachers", response_model=PracticeClassOut)
async def assign_teacher_to_class(
    class_id: uuid.UUID,
    body: AssignTeacherRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    mem = await require_org_membership(db, user, allowed_org_roles=("org_admin",))
    p_class = (
        await db.execute(
            select(PracticeClass).where(
                PracticeClass.id == class_id,
                PracticeClass.organisation_id == mem.organisation_id,
            )
        )
    ).scalar_one_or_none()
    if not p_class:
        raise HTTPException(status_code=404, detail="Class not found")

    target_user = None
    if body.teacher_id:
        target_user = (
            await db.execute(select(User).where(User.id == body.teacher_id))
        ).scalar_one_or_none()
    elif body.email:
        target_user = (
            await db.execute(select(User).where(User.email == body.email.strip().lower()))
        ).scalar_one_or_none()
    if not target_user:
        raise HTTPException(status_code=404, detail="Teacher user not found")

    target_mem = await get_user_org_membership(db, target_user.id, p_class.organisation_id)
    if not target_mem or target_mem.role not in ("teacher", "org_admin"):
        raise HTTPException(
            status_code=400,
            detail="User must be an active teacher or admin in this organisation",
        )

    existing = (
        await db.execute(
            select(ClassTeacher).where(
                ClassTeacher.class_id == p_class.id,
                ClassTeacher.teacher_id == target_user.id,
            )
        )
    ).scalar_one_or_none()
    if not existing:
        db.add(ClassTeacher(class_id=p_class.id, teacher_id=target_user.id))
        await db.flush()

    return await _serialize_class(db, p_class)


@router.delete("/{class_id}/teachers/{teacher_id}", status_code=status.HTTP_204_NO_CONTENT)
async def unassign_teacher_from_class(
    class_id: uuid.UUID,
    teacher_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    mem = await require_org_membership(db, user, allowed_org_roles=("org_admin",))
    p_class = (
        await db.execute(
            select(PracticeClass).where(
                PracticeClass.id == class_id,
                PracticeClass.organisation_id == mem.organisation_id,
            )
        )
    ).scalar_one_or_none()
    if not p_class:
        raise HTTPException(status_code=404, detail="Class not found")

    ct = (
        await db.execute(
            select(ClassTeacher).where(
                ClassTeacher.class_id == p_class.id,
                ClassTeacher.teacher_id == teacher_id,
            )
        )
    ).scalar_one_or_none()
    if ct:
        await db.delete(ct)
        await db.flush()


@router.post("/{class_id}/students", response_model=PracticeClassOut)
async def add_student_to_class(
    class_id: uuid.UUID,
    body: AddStudentRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    p_class = (
        await db.execute(select(PracticeClass).where(PracticeClass.id == class_id))
    ).scalar_one_or_none()
    if not p_class:
        raise HTTPException(status_code=404, detail="Class not found")
    if not await is_teacher_for_class(db, user, p_class):
        raise HTTPException(status_code=403, detail="Not permitted to add students to this class")

    target_user = None
    if body.student_id:
        target_user = (
            await db.execute(select(User).where(User.id == body.student_id))
        ).scalar_one_or_none()
    elif body.email:
        target_user = (
            await db.execute(select(User).where(User.email == body.email.strip().lower()))
        ).scalar_one_or_none()

    if not target_user:
        raise HTTPException(
            status_code=404,
            detail="No Musique account found with that email. Share the class join code or send an invitation.",
        )

    # Ensure organisation membership (or check not in a conflicting role)
    existing_org_mem = (
        await db.execute(
            select(OrganisationMembership).where(
                OrganisationMembership.organisation_id == p_class.organisation_id,
                OrganisationMembership.user_id == target_user.id,
            )
        )
    ).scalar_one_or_none()
    if existing_org_mem:
        existing_org_mem.status = "active"
    else:
        db.add(
            OrganisationMembership(
                organisation_id=p_class.organisation_id,
                user_id=target_user.id,
                role="student",
                status="active",
            )
        )

    existing_cs = (
        await db.execute(
            select(ClassStudent).where(
                ClassStudent.class_id == p_class.id,
                ClassStudent.student_id == target_user.id,
            )
        )
    ).scalar_one_or_none()
    if existing_cs:
        existing_cs.status = "active"
    else:
        db.add(ClassStudent(class_id=p_class.id, student_id=target_user.id, status="active"))
    await db.flush()

    return await _serialize_class(db, p_class)


@router.delete("/{class_id}/students/{student_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_student_from_class(
    class_id: uuid.UUID,
    student_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    p_class = (
        await db.execute(select(PracticeClass).where(PracticeClass.id == class_id))
    ).scalar_one_or_none()
    if not p_class:
        raise HTTPException(status_code=404, detail="Class not found")
    if not await is_teacher_for_class(db, user, p_class):
        raise HTTPException(status_code=403, detail="Not permitted to remove students from this class")

    cs = (
        await db.execute(
            select(ClassStudent).where(
                ClassStudent.class_id == p_class.id,
                ClassStudent.student_id == student_id,
            )
        )
    ).scalar_one_or_none()
    if cs:
        cs.status = "removed"
        await db.flush()


@router.post("/{class_id}/leave")
async def leave_class(
    class_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    cs = (
        await db.execute(
            select(ClassStudent).where(
                ClassStudent.class_id == class_id,
                ClassStudent.student_id == user.id,
                ClassStudent.status == "active",
            )
        )
    ).scalar_one_or_none()
    if not cs:
        raise HTTPException(status_code=404, detail="Active class membership not found")
    cs.status = "left"
    await db.flush()
    return {"message": "Left class successfully. Your personal recordings remain intact."}


@router.get("/{class_id}/students/{student_id}/history", response_model=StudentClassHistoryOut)
async def get_student_class_history(
    class_id: uuid.UUID,
    student_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    p_class = (
        await db.execute(select(PracticeClass).where(PracticeClass.id == class_id))
    ).scalar_one_or_none()
    if not p_class:
        raise HTTPException(status_code=404, detail="Class not found")
    if not await is_teacher_for_class(db, user, p_class):
        raise HTTPException(status_code=403, detail="Not permitted to view this student's history")

    cs = (
        await db.execute(
            select(ClassStudent, User)
            .join(User, User.id == ClassStudent.student_id)
            .where(ClassStudent.class_id == class_id, ClassStudent.student_id == student_id)
        )
    ).first()
    if not cs:
        raise HTTPException(status_code=404, detail="Student not enrolled in this class")

    class_student, stu = cs
    assignments = (
        await db.execute(
            select(Assignment).where(
                Assignment.class_id == class_id,
                Assignment.status == "published",
            )
        )
    ).scalars().all()
    a_ids = [a.id for a in assignments]

    subs: list[Submission] = []
    if a_ids:
        subs = (
            await db.execute(
                select(Submission)
                .where(Submission.student_id == student_id, Submission.assignment_id.in_(a_ids))
                .order_by(Submission.submitted_at.desc())
            )
        ).scalars().all()

    completed_ids = {s.assignment_id for s in subs if s.status in ("analyzed", "reviewed")}
    scores = [s.overall_comparison_score for s in subs if s.overall_comparison_score is not None]
    avg_comp = round(sum(scores) / len(scores), 1) if scores else None

    sub_summaries = [
        SubmissionSummaryOut(
            id=s.id,
            assignment_id=s.assignment_id,
            assignment_title=s.assignment.title if s.assignment else None,
            class_name=p_class.name,
            student_id=stu.id,
            student_name=stu.name,
            student_email=stu.email,
            analysis_id=s.analysis_id,
            file_name=s.file_name,
            attempt_number=s.attempt_number,
            status=s.status,
            review_status=s.review_status,
            error_message=s.error_message,
            overall_comparison_score=s.overall_comparison_score,
            pitch_accuracy_score=s.pitch_accuracy_score,
            rhythm_accuracy_score=s.rhythm_accuracy_score,
            tempo_accuracy_score=s.tempo_accuracy_score,
            overall_personal_score=s.analysis.overall_score if s.analysis else None,
            teacher_overall_feedback=s.teacher_overall_feedback,
            comments_count=len(s.comments or []),
            due_date=s.assignment.due_date if s.assignment else None,
            submitted_at=s.submitted_at,
            reviewed_at=s.reviewed_at,
        )
        for s in subs
    ]

    return StudentClassHistoryOut(
        student=ClassMemberPerson(
            id=stu.id,
            name=stu.name,
            email=stu.email,
            joined_at=class_student.joined_at,
            submissions_count=len(subs),
            completed_assignments=len(completed_ids),
            avg_score=avg_comp,
        ),
        class_id=p_class.id,
        class_name=p_class.name,
        total_assigned=len(assignments),
        completed_count=len(completed_ids),
        pending_count=max(0, len(assignments) - len(completed_ids)),
        avg_comparison_score=avg_comp,
        submissions=sub_summaries,
    )
