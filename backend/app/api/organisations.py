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
    Invitation,
    Organisation,
    OrganisationMembership,
    PracticeClass,
    Submission,
)
from ..models.user import User
from ..schemas.education import (
    InvitationCreate,
    InvitationOut,
    JoinByCodeRequest,
    JoinResultOut,
    OrganisationCreate,
    OrganisationOut,
    OrganisationUpdate,
    OrgMemberOut,
    OrgMemberUpdate,
    OrgStatsOut,
)
from ..services.auth import ValidationError, _slugify, apply_join_code, generate_code
from ..services.education import get_user_org_membership, require_org_membership

router = APIRouter(prefix="/orgs", tags=["organisations"])


@router.post("", response_model=OrganisationOut, status_code=status.HTTP_201_CREATED)
async def create_organisation(
    body: OrganisationCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    existing_mem = await get_user_org_membership(db, user.id)
    if existing_mem:
        raise HTTPException(
            status_code=400,
            detail="You already belong to an active organisation. Leave it before creating a new one.",
        )

    org = Organisation(
        name=body.name.strip(),
        slug=_slugify(body.name.strip()),
        description=body.description,
        join_code=generate_code("ORG"),
        created_by=user.id,
    )
    db.add(org)
    await db.flush()

    db.add(
        OrganisationMembership(
            organisation_id=org.id,
            user_id=user.id,
            role="org_admin",
            status="active",
        )
    )
    user.role = "org_admin"
    await db.flush()

    return OrganisationOut(
        id=org.id,
        name=org.name,
        slug=org.slug,
        description=org.description,
        join_code=org.join_code,
        member_role="org_admin",
        created_at=org.created_at,
    )


@router.get("/current", response_model=OrganisationOut | None)
async def get_current_organisation(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    mem = await get_user_org_membership(db, user.id)
    if not mem:
        return None
    org = (
        await db.execute(select(Organisation).where(Organisation.id == mem.organisation_id))
    ).scalar_one_or_none()
    if not org:
        return None

    return OrganisationOut(
        id=org.id,
        name=org.name,
        slug=org.slug,
        description=org.description,
        join_code=org.join_code if mem.role in ("org_admin", "teacher") else "******",
        member_role=mem.role,
        created_at=org.created_at,
    )


@router.patch("/current", response_model=OrganisationOut)
async def update_current_organisation(
    body: OrganisationUpdate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    mem = await require_org_membership(db, user, allowed_org_roles=("org_admin",))
    org = (
        await db.execute(select(Organisation).where(Organisation.id == mem.organisation_id))
    ).scalar_one()

    if body.name is not None:
        org.name = body.name.strip()
    if body.description is not None:
        org.description = body.description
    await db.flush()

    return OrganisationOut(
        id=org.id,
        name=org.name,
        slug=org.slug,
        description=org.description,
        join_code=org.join_code,
        member_role=mem.role,
        created_at=org.created_at,
    )


@router.post("/current/regenerate-code", response_model=OrganisationOut)
async def regenerate_org_join_code(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    mem = await require_org_membership(db, user, allowed_org_roles=("org_admin", "teacher"))
    org = (
        await db.execute(select(Organisation).where(Organisation.id == mem.organisation_id))
    ).scalar_one()
    if mem.role != "org_admin" and org.created_by != user.id:
        raise HTTPException(status_code=403, detail="Only studio owners or admins can change this code")
    org.join_code = generate_code("TCH" if mem.role == "teacher" else "ORG")
    await db.flush()

    return OrganisationOut(
        id=org.id,
        name=org.name,
        slug=org.slug,
        description=org.description,
        join_code=org.join_code,
        member_role=mem.role,
        created_at=org.created_at,
    )


@router.patch("/current/join-code", response_model=OrganisationOut)
async def set_custom_join_code(
    body: JoinByCodeRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    from ..services.auth import is_join_code_taken, normalize_custom_code

    mem = await require_org_membership(db, user, allowed_org_roles=("org_admin", "teacher"))
    org = (
        await db.execute(select(Organisation).where(Organisation.id == mem.organisation_id))
    ).scalar_one()
    if mem.role != "org_admin" and org.created_by != user.id:
        raise HTTPException(status_code=403, detail="Only studio owners or admins can change this code")

    try:
        new_code = normalize_custom_code(body.code)
    except ValidationError as e:
        raise HTTPException(status_code=400, detail=str(e))

    if new_code != org.join_code and await is_join_code_taken(db, new_code):
        raise HTTPException(
            status_code=409,
            detail="This code already exists. Please choose a different code.",
        )

    org.join_code = new_code
    await db.flush()

    return OrganisationOut(
        id=org.id,
        name=org.name,
        slug=org.slug,
        description=org.description,
        join_code=org.join_code,
        member_role=mem.role,
        created_at=org.created_at,
    )


@router.get("/current/stats", response_model=OrgStatsOut)
async def get_org_stats(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    mem = await require_org_membership(db, user, allowed_org_roles=("org_admin",))
    org_id = mem.organisation_id

    teachers_count = (
        await db.execute(
            select(func.count(OrganisationMembership.id)).where(
                OrganisationMembership.organisation_id == org_id,
                OrganisationMembership.role == "teacher",
                OrganisationMembership.status == "active",
            )
        )
    ).scalar() or 0

    students_count = (
        await db.execute(
            select(func.count(OrganisationMembership.id)).where(
                OrganisationMembership.organisation_id == org_id,
                OrganisationMembership.role == "student",
                OrganisationMembership.status == "active",
            )
        )
    ).scalar() or 0

    classes_count = (
        await db.execute(
            select(func.count(PracticeClass.id)).where(
                PracticeClass.organisation_id == org_id,
                PracticeClass.archived.is_(False),
            )
        )
    ).scalar() or 0

    assignments_count = (
        await db.execute(
            select(func.count(Assignment.id)).where(
                Assignment.organisation_id == org_id,
                Assignment.status != "archived",
            )
        )
    ).scalar() or 0

    total_submissions_count = (
        await db.execute(
            select(func.count(Submission.id))
            .join(Assignment, Assignment.id == Submission.assignment_id)
            .where(Assignment.organisation_id == org_id)
        )
    ).scalar() or 0

    pending_reviews_count = (
        await db.execute(
            select(func.count(Submission.id))
            .join(Assignment, Assignment.id == Submission.assignment_id)
            .where(
                Assignment.organisation_id == org_id,
                Submission.review_status == "pending",
                Submission.status == "analyzed",
            )
        )
    ).scalar() or 0

    return OrgStatsOut(
        teachers_count=teachers_count,
        students_count=students_count,
        classes_count=classes_count,
        assignments_count=assignments_count,
        pending_reviews_count=pending_reviews_count,
        total_submissions_count=total_submissions_count,
    )


@router.get("/current/members", response_model=list[OrgMemberOut])
async def list_org_members(
    role: str | None = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    mem = await require_org_membership(db, user, allowed_org_roles=("org_admin", "teacher"))
    stmt = (
        select(OrganisationMembership, User)
        .join(User, User.id == OrganisationMembership.user_id)
        .where(
            OrganisationMembership.organisation_id == mem.organisation_id,
            OrganisationMembership.status == "active",
        )
    )
    if role:
        stmt = stmt.where(OrganisationMembership.role == role)
    stmt = stmt.order_by(OrganisationMembership.joined_at.desc())

    rows = (await db.execute(stmt)).all()
    out: list[OrgMemberOut] = []
    for m, u in rows:
        if m.role == "teacher":
            cc = (
                await db.execute(
                    select(func.count(ClassTeacher.id))
                    .join(PracticeClass, PracticeClass.id == ClassTeacher.class_id)
                    .where(
                        ClassTeacher.teacher_id == u.id,
                        PracticeClass.organisation_id == mem.organisation_id,
                        PracticeClass.archived.is_(False),
                    )
                )
            ).scalar() or 0
        elif m.role == "student":
            cc = (
                await db.execute(
                    select(func.count(ClassStudent.id))
                    .join(PracticeClass, PracticeClass.id == ClassStudent.class_id)
                    .where(
                        ClassStudent.student_id == u.id,
                        ClassStudent.status == "active",
                        PracticeClass.organisation_id == mem.organisation_id,
                    )
                )
            ).scalar() or 0
        else:
            cc = 0

        out.append(
            OrgMemberOut(
                user_id=u.id,
                name=u.name,
                email=u.email,
                role=m.role,
                status=m.status,
                joined_at=m.joined_at,
                class_count=cc,
            )
        )
    return out


@router.patch("/current/members/{target_user_id}", response_model=OrgMemberOut)
async def update_org_member(
    target_user_id: uuid.UUID,
    body: OrgMemberUpdate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    mem = await require_org_membership(db, user, allowed_org_roles=("org_admin",))
    row = (
        await db.execute(
            select(OrganisationMembership, User)
            .join(User, User.id == OrganisationMembership.user_id)
            .where(
                OrganisationMembership.organisation_id == mem.organisation_id,
                OrganisationMembership.user_id == target_user_id,
            )
        )
    ).first()
    if not row:
        raise HTTPException(status_code=404, detail="Organisation member not found")

    target_mem, target_user = row
    if target_user.id == user.id and (
        (body.role and body.role != "org_admin") or body.status == "removed"
    ):
        other_admins = (
            await db.execute(
                select(func.count(OrganisationMembership.id)).where(
                    OrganisationMembership.organisation_id == mem.organisation_id,
                    OrganisationMembership.role == "org_admin",
                    OrganisationMembership.status == "active",
                    OrganisationMembership.user_id != user.id,
                )
            )
        ).scalar() or 0
        if other_admins == 0:
            raise HTTPException(
                status_code=400,
                detail="Cannot demote or remove the only active organisation administrator",
            )

    if body.role is not None:
        target_mem.role = body.role
        target_user.role = body.role
    if body.status is not None:
        target_mem.status = body.status
        if body.status == "removed":
            # Also mark student class enrollments in this org as removed; personal analyses remain untouched
            class_ids = (
                await db.execute(
                    select(PracticeClass.id).where(
                        PracticeClass.organisation_id == mem.organisation_id
                    )
                )
            ).scalars().all()
            if class_ids:
                cs_rows = (
                    await db.execute(
                        select(ClassStudent).where(
                            ClassStudent.student_id == target_user.id,
                            ClassStudent.class_id.in_(class_ids),
                        )
                    )
                ).scalars().all()
                for cs in cs_rows:
                    cs.status = "removed"

    await db.flush()
    return OrgMemberOut(
        user_id=target_user.id,
        name=target_user.name,
        email=target_user.email,
        role=target_mem.role,
        status=target_mem.status,
        joined_at=target_mem.joined_at,
        class_count=0,
    )


@router.post("/current/invitations", response_model=InvitationOut, status_code=status.HTTP_201_CREATED)
async def create_invitation(
    body: InvitationCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    mem = await require_org_membership(db, user, allowed_org_roles=("org_admin", "teacher"))
    if mem.role == "teacher" and body.role != "student":
        raise HTTPException(
            status_code=403,
            detail="Only organisation administrators can invite teachers",
        )

    class_name = None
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
            raise HTTPException(status_code=404, detail="Class not found in this organisation")
        class_name = p_class.name

    inv = Invitation(
        organisation_id=mem.organisation_id,
        class_id=body.class_id,
        email=body.email.strip().lower() if body.email else None,
        role=body.role,
        code=generate_code("INV"),
        invited_by=user.id,
        status="pending",
    )
    db.add(inv)
    await db.flush()

    return InvitationOut(
        id=inv.id,
        organisation_id=inv.organisation_id,
        class_id=inv.class_id,
        class_name=class_name,
        email=inv.email,
        role=inv.role,
        code=inv.code,
        status=inv.status,
        created_at=inv.created_at,
    )


@router.get("/current/invitations", response_model=list[InvitationOut])
async def list_invitations(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    mem = await require_org_membership(db, user, allowed_org_roles=("org_admin", "teacher"))
    stmt = select(Invitation).where(Invitation.organisation_id == mem.organisation_id)
    if mem.role == "teacher":
        stmt = stmt.where(Invitation.invited_by == user.id)
    stmt = stmt.order_by(Invitation.created_at.desc())
    invs = (await db.execute(stmt)).scalars().all()

    class_map: dict[uuid.UUID, str] = {}
    class_ids = [i.class_id for i in invs if i.class_id]
    if class_ids:
        classes = (
            await db.execute(select(PracticeClass).where(PracticeClass.id.in_(class_ids)))
        ).scalars().all()
        class_map = {c.id: c.name for c in classes}

    return [
        InvitationOut(
            id=i.id,
            organisation_id=i.organisation_id,
            class_id=i.class_id,
            class_name=class_map.get(i.class_id) if i.class_id else None,
            email=i.email,
            role=i.role,
            code=i.code,
            status=i.status,
            created_at=i.created_at,
        )
        for i in invs
    ]


@router.delete("/current/invitations/{invite_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_invitation(
    invite_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    mem = await require_org_membership(db, user, allowed_org_roles=("org_admin", "teacher"))
    inv = (
        await db.execute(
            select(Invitation).where(
                Invitation.id == invite_id,
                Invitation.organisation_id == mem.organisation_id,
            )
        )
    ).scalar_one_or_none()
    if not inv:
        raise HTTPException(status_code=404, detail="Invitation not found")
    if mem.role != "org_admin" and inv.invited_by != user.id:
        raise HTTPException(status_code=403, detail="Not permitted to revoke this invitation")
    inv.status = "revoked"
    await db.flush()


@router.post("/join", response_model=JoinResultOut)
async def join_organisation_or_class(
    body: JoinByCodeRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        org, p_class, role = await apply_join_code(db, user, body.code)
    except ValidationError as e:
        raise HTTPException(status_code=400, detail=str(e))

    return JoinResultOut(
        organisation_id=org.id,
        organisation_name=org.name,
        class_id=p_class.id if p_class else None,
        class_name=p_class.name if p_class else None,
        role=role,
    )


@router.post("/leave")
async def leave_organisation(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    mem = await get_user_org_membership(db, user.id)
    if not mem:
        raise HTTPException(status_code=400, detail="You are not in an active organisation")

    if mem.role == "org_admin":
        other_admins = (
            await db.execute(
                select(func.count(OrganisationMembership.id)).where(
                    OrganisationMembership.organisation_id == mem.organisation_id,
                    OrganisationMembership.role == "org_admin",
                    OrganisationMembership.status == "active",
                    OrganisationMembership.user_id != user.id,
                )
            )
        ).scalar() or 0
        if other_admins == 0:
            raise HTTPException(
                status_code=400,
                detail="Assign another administrator before leaving the organisation",
            )

    mem.status = "left"

    # Mark class enrollments in this org as left; personal analyses & submissions stay intact
    class_ids = (
        await db.execute(
            select(PracticeClass.id).where(PracticeClass.organisation_id == mem.organisation_id)
        )
    ).scalars().all()
    if class_ids:
        enrollments = (
            await db.execute(
                select(ClassStudent).where(
                    ClassStudent.student_id == user.id,
                    ClassStudent.class_id.in_(class_ids),
                    ClassStudent.status == "active",
                )
            )
        ).scalars().all()
        for cs in enrollments:
            cs.status = "left"

    if user.role == "org_admin":
        user.role = "student"

    await db.flush()
    return {"message": "Left organisation successfully. Your personal recordings and history remain intact."}
