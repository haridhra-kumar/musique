from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models.education import (
    Assignment,
    AssignmentTarget,
    ClassStudent,
    ClassTeacher,
    OrganisationMembership,
    PracticeClass,
    Submission,
)
from ..models.user import User


def _ensure_aware(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def compute_assignment_effective_status(
    assignment: Assignment,
    student_submission: Submission | None = None,
    targeted_count: int = 0,
    submitted_count: int = 0,
    is_student_view: bool = False,
) -> str:
    if assignment.status == "archived":
        return "archived"
    if assignment.status == "draft":
        return "draft"

    if is_student_view:
        if student_submission and student_submission.status in ("analyzed", "reviewed"):
            return "completed"
    else:
        if targeted_count > 0 and submitted_count >= targeted_count:
            return "completed"

    due = _ensure_aware(assignment.due_date)
    if due:
        now = datetime.now(timezone.utc)
        if now > due:
            return "overdue"
        if due - now <= timedelta(hours=48):
            return "due_soon"

    return "published"


async def get_user_org_membership(
    db: AsyncSession,
    user_id: uuid.UUID,
    org_id: uuid.UUID | None = None,
) -> OrganisationMembership | None:
    stmt = select(OrganisationMembership).where(
        OrganisationMembership.user_id == user_id,
        OrganisationMembership.status == "active",
    )
    if org_id:
        stmt = stmt.where(OrganisationMembership.organisation_id == org_id)
    stmt = stmt.order_by(OrganisationMembership.joined_at.desc())
    return (await db.execute(stmt)).scalar_one_or_none()


async def require_org_membership(
    db: AsyncSession,
    user: User,
    allowed_org_roles: tuple[str, ...] | None = None,
) -> OrganisationMembership:
    mem = await get_user_org_membership(db, user.id)
    if not mem:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not an active member of an organisation",
        )
    if allowed_org_roles and mem.role not in allowed_org_roles:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission for this organisation action",
        )
    return mem


async def is_teacher_for_class(
    db: AsyncSession,
    user: User,
    practice_class: PracticeClass,
) -> bool:
    mem = await get_user_org_membership(db, user.id, practice_class.organisation_id)
    if not mem:
        return False
    if mem.role == "org_admin":
        return True
    if mem.role != "teacher":
        return False
    assigned = (
        await db.execute(
            select(ClassTeacher).where(
                ClassTeacher.class_id == practice_class.id,
                ClassTeacher.teacher_id == user.id,
            )
        )
    ).scalar_one_or_none()
    return assigned is not None or practice_class.created_by == user.id


async def is_student_in_class(
    db: AsyncSession,
    student_id: uuid.UUID,
    class_id: uuid.UUID,
) -> bool:
    row = (
        await db.execute(
            select(ClassStudent).where(
                ClassStudent.class_id == class_id,
                ClassStudent.student_id == student_id,
                ClassStudent.status == "active",
            )
        )
    ).scalar_one_or_none()
    return row is not None


async def is_student_targeted_for_assignment(
    db: AsyncSession,
    student_id: uuid.UUID,
    assignment: Assignment,
) -> bool:
    if assignment.status != "published":
        return False
    if assignment.target_mode == "selected_students":
        target = (
            await db.execute(
                select(AssignmentTarget).where(
                    AssignmentTarget.assignment_id == assignment.id,
                    AssignmentTarget.student_id == student_id,
                )
            )
        ).scalar_one_or_none()
        return target is not None
    if assignment.class_id:
        return await is_student_in_class(db, student_id, assignment.class_id)
    return False


async def can_teacher_access_assignment(
    db: AsyncSession,
    user: User,
    assignment: Assignment,
) -> bool:
    mem = await get_user_org_membership(db, user.id, assignment.organisation_id)
    if not mem:
        return False
    if mem.role == "org_admin":
        return True
    if mem.role != "teacher":
        return False
    if assignment.teacher_id == user.id:
        return True
    if assignment.class_id:
        assigned = (
            await db.execute(
                select(ClassTeacher).where(
                    ClassTeacher.class_id == assignment.class_id,
                    ClassTeacher.teacher_id == user.id,
                )
            )
        ).scalar_one_or_none()
        return assigned is not None
    return False


async def get_assignment_targeted_student_ids(
    db: AsyncSession,
    assignment: Assignment,
) -> list[uuid.UUID]:
    if assignment.target_mode == "selected_students":
        rows = (
            await db.execute(
                select(AssignmentTarget.student_id).where(
                    AssignmentTarget.assignment_id == assignment.id
                )
            )
        ).scalars().all()
        return list(rows)
    if assignment.class_id:
        rows = (
            await db.execute(
                select(ClassStudent.student_id).where(
                    ClassStudent.class_id == assignment.class_id,
                    ClassStudent.status == "active",
                )
            )
        ).scalars().all()
        return list(rows)
    return []
