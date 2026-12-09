from __future__ import annotations

import re
import secrets
import uuid
from datetime import datetime, timedelta, timezone

import jwt
from passlib.context import CryptContext
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..config import get_settings
from ..models.education import (
    ClassStudent,
    ClassTeacher,
    Invitation,
    Organisation,
    OrganisationMembership,
    PracticeClass,
)
from ..models.user import User
from ..schemas.user import UserOut

settings = get_settings()
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


class ConflictError(ValueError):
    pass


class ValidationError(ValueError):
    pass


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain: str, hashed: str) -> bool:
    return pwd_context.verify(plain, hashed)


def create_access_token(user_id: uuid.UUID, role: str = "student") -> str:
    expire = datetime.now(timezone.utc) + timedelta(minutes=settings.access_token_expire_minutes)
    payload = {
        "sub": str(user_id),
        "role": role,
        "exp": expire,
        "iat": datetime.now(timezone.utc),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def generate_code(prefix: str) -> str:
    token = secrets.token_hex(3).upper()
    return f"{prefix}-{token}"


def normalize_custom_code(raw_code: str) -> str:
    code = raw_code.strip().upper()
    if not re.fullmatch(r"[A-Z0-9][A-Z0-9_-]{2,23}", code):
        raise ValidationError(
            "Code must be 3–24 characters using letters, numbers, '-' or '_'"
        )
    return code


async def is_join_code_taken(db: AsyncSession, code: str) -> bool:
    norm = code.strip().upper()
    if (await db.execute(select(Organisation.id).where(Organisation.join_code == norm))).first():
        return True
    if (await db.execute(select(PracticeClass.id).where(PracticeClass.join_code == norm))).first():
        return True
    if (await db.execute(select(Invitation.id).where(Invitation.code == norm))).first():
        return True
    return False


def _slugify(name: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "org"
    return f"{base}-{secrets.token_hex(2)}"


async def build_user_out(db: AsyncSession, user: User) -> UserOut:
    stmt = (
        select(OrganisationMembership, Organisation)
        .join(Organisation, Organisation.id == OrganisationMembership.organisation_id)
        .where(
            OrganisationMembership.user_id == user.id,
            OrganisationMembership.status == "active",
        )
        .order_by(OrganisationMembership.joined_at.desc())
    )
    row = (await db.execute(stmt)).first()
    org = row[1] if row else None
    return UserOut(
        id=user.id,
        email=user.email,
        name=user.name,
        credits=user.credits,
        plan_type=user.plan_type,
        role=user.role,
        organisation_id=org.id if org else None,
        organisation_name=org.name if org else None,
        created_at=user.created_at,
    )


async def apply_join_code(
    db: AsyncSession,
    user: User,
    raw_code: str,
) -> tuple[Organisation, PracticeClass | None, str]:
    """Join an organisation or class using an Invitation code, Class join code, or Org join code."""
    code = raw_code.strip().upper()
    if not code:
        raise ValidationError("Invitation or join code is required")

    # 1. Check Invitation table
    inv = (
        await db.execute(select(Invitation).where(Invitation.code == code))
    ).scalar_one_or_none()

    if inv:
        if inv.status != "pending":
            raise ValidationError("This invitation has already been used or revoked")
        if inv.expires_at and inv.expires_at < datetime.now(timezone.utc):
            raise ValidationError("This invitation has expired")
        if inv.email and inv.email.lower() != user.email.lower():
            raise ValidationError("This invitation was issued for a different email address")

        org = (
            await db.execute(select(Organisation).where(Organisation.id == inv.organisation_id))
        ).scalar_one()

        await _upsert_org_membership(db, org.id, user.id, inv.role)
        # Upgrade user role if invited as teacher/org_admin
        if inv.role in ("teacher", "org_admin"):
            user.role = inv.role

        p_class = None
        if inv.class_id:
            p_class = (
                await db.execute(select(PracticeClass).where(PracticeClass.id == inv.class_id))
            ).scalar_one_or_none()
            if p_class:
                if inv.role == "teacher":
                    await _ensure_class_teacher(db, p_class.id, user.id)
                else:
                    await _ensure_class_student(db, p_class.id, user.id)

        inv.status = "accepted"
        inv.accepted_by = user.id
        await db.flush()
        return org, p_class, inv.role

    # 2. Check PracticeClass join_code
    p_class = (
        await db.execute(
            select(PracticeClass).where(
                PracticeClass.join_code == code,
                PracticeClass.archived.is_(False),
            )
        )
    ).scalar_one_or_none()
    if p_class:
        org = (
            await db.execute(select(Organisation).where(Organisation.id == p_class.organisation_id))
        ).scalar_one()
        role_in_org = user.role if user.role in ("teacher", "org_admin") else "student"
        await _upsert_org_membership(db, org.id, user.id, role_in_org)
        if role_in_org == "teacher":
            await _ensure_class_teacher(db, p_class.id, user.id)
        else:
            await _ensure_class_student(db, p_class.id, user.id)
        await db.flush()
        return org, p_class, role_in_org

    # 3. Check Organisation join_code
    org = (
        await db.execute(select(Organisation).where(Organisation.join_code == code))
    ).scalar_one_or_none()
    if org:
        role_in_org = user.role if user.role in ("teacher", "org_admin") else "student"
        await _upsert_org_membership(db, org.id, user.id, role_in_org)
        await db.flush()
        return org, None, role_in_org

    raise ValidationError("Invalid invitation or join code")


async def _upsert_org_membership(
    db: AsyncSession,
    organisation_id: uuid.UUID,
    user_id: uuid.UUID,
    role: str,
) -> OrganisationMembership:
    existing = (
        await db.execute(
            select(OrganisationMembership).where(
                OrganisationMembership.organisation_id == organisation_id,
                OrganisationMembership.user_id == user_id,
            )
        )
    ).scalar_one_or_none()
    if existing:
        existing.status = "active"
        existing.role = role
        return existing
    mem = OrganisationMembership(
        organisation_id=organisation_id,
        user_id=user_id,
        role=role,
        status="active",
    )
    db.add(mem)
    return mem


async def _ensure_class_student(db: AsyncSession, class_id: uuid.UUID, student_id: uuid.UUID) -> None:
    existing = (
        await db.execute(
            select(ClassStudent).where(
                ClassStudent.class_id == class_id,
                ClassStudent.student_id == student_id,
            )
        )
    ).scalar_one_or_none()
    if existing:
        existing.status = "active"
    else:
        db.add(ClassStudent(class_id=class_id, student_id=student_id, status="active"))


async def _ensure_class_teacher(db: AsyncSession, class_id: uuid.UUID, teacher_id: uuid.UUID) -> None:
    existing = (
        await db.execute(
            select(ClassTeacher).where(
                ClassTeacher.class_id == class_id,
                ClassTeacher.teacher_id == teacher_id,
            )
        )
    ).scalar_one_or_none()
    if not existing:
        db.add(ClassTeacher(class_id=class_id, teacher_id=teacher_id))


async def register_user(
    db: AsyncSession,
    email: str,
    name: str,
    password: str,
    role: str = "student",
    organisation_name: str | None = None,
    organisation_description: str | None = None,
    invite_code: str | None = None,
    teacher_code: str | None = None,
    studio_name: str | None = None,
) -> User:
    normalized_email = email.strip().lower()
    existing = await db.execute(select(User).where(User.email == normalized_email))
    if existing.scalar_one_or_none():
        raise ConflictError("Email already registered")

    if role == "org_admin" and not (organisation_name and organisation_name.strip()):
        raise ValidationError("Organisation name is required when registering an organisation")

    resolved_teacher_code: str | None = None
    if role == "teacher" and not (invite_code and invite_code.strip()):
        if teacher_code and teacher_code.strip():
            resolved_teacher_code = normalize_custom_code(teacher_code)
            if await is_join_code_taken(db, resolved_teacher_code):
                raise ConflictError("This code already exists. Please choose a different code.")
        else:
            for _ in range(10):
                candidate = generate_code("TCH")
                if not await is_join_code_taken(db, candidate):
                    resolved_teacher_code = candidate
                    break
            if not resolved_teacher_code:
                resolved_teacher_code = generate_code("TCH")

    user = User(
        email=normalized_email,
        name=name.strip(),
        password_hash=hash_password(password),
        credits=settings.signup_bonus_credits,
        role=role,
    )
    db.add(user)
    await db.flush()

    if role == "org_admin":
        org = Organisation(
            name=organisation_name.strip(),
            slug=_slugify(organisation_name.strip()),
            description=organisation_description,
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
        await db.flush()
    elif invite_code and invite_code.strip():
        await apply_join_code(db, user, invite_code)
    elif role == "teacher":
        s_name = studio_name.strip() if studio_name and studio_name.strip() else f"{user.name}'s Studio"
        org = Organisation(
            name=s_name,
            slug=_slugify(s_name),
            description="Independent teacher studio",
            join_code=resolved_teacher_code or generate_code("TCH"),
            created_by=user.id,
        )
        db.add(org)
        await db.flush()
        db.add(
            OrganisationMembership(
                organisation_id=org.id,
                user_id=user.id,
                role="teacher",
                status="active",
            )
        )
        await db.flush()

    return user


async def authenticate_user(db: AsyncSession, email: str, password: str) -> User:
    normalized_email = email.strip().lower()
    result = await db.execute(select(User).where(User.email == normalized_email))
    user = result.scalar_one_or_none()
    if not user or not verify_password(password, user.password_hash):
        raise ValueError("Invalid email or password")
    return user
