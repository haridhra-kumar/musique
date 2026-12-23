from __future__ import annotations

import hashlib
import re
import secrets
import uuid
from datetime import datetime, timedelta, timezone

import jwt
from passlib.context import CryptContext
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ..config import get_settings
from ..models.auth_token import AuthToken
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

PURPOSE_EMAIL_VERIFY = "email_verify"
PURPOSE_PASSWORD_RESET = "password_reset"


def _ensure_utc(dt: datetime) -> datetime:
    """Normalize naive datetimes (e.g. SQLite) to UTC for safe comparison."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


class ConflictError(ValueError):
    pass


class ValidationError(ValueError):
    pass


class EmailNotVerifiedError(ValueError):
    pass


class InvalidTokenError(ValueError):
    pass


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain: str, hashed: str) -> bool:
    return pwd_context.verify(plain, hashed)


def hash_auth_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def create_access_token(user_id: uuid.UUID, role: str = "student", token_version: int = 0) -> str:
    cfg = get_settings()
    expire = datetime.now(timezone.utc) + timedelta(minutes=cfg.access_token_expire_minutes)
    payload = {
        "sub": str(user_id),
        "role": role,
        "ver": token_version,
        "exp": expire,
        "iat": datetime.now(timezone.utc),
    }
    return jwt.encode(payload, cfg.jwt_secret, algorithm=cfg.jwt_algorithm)


async def issue_auth_token(
    db: AsyncSession,
    user: User,
    purpose: str,
    ttl: timedelta,
) -> str:
    now = datetime.now(timezone.utc)
    # Invalidate any previously issued unused tokens for the same user + purpose
    await db.execute(
        update(AuthToken)
        .where(
            AuthToken.user_id == user.id,
            AuthToken.purpose == purpose,
            AuthToken.used_at.is_(None),
        )
        .values(used_at=now)
    )
    raw_token = secrets.token_urlsafe(32)
    record = AuthToken(
        user_id=user.id,
        purpose=purpose,
        token_hash=hash_auth_token(raw_token),
        sent_to_email=user.email.strip().lower(),
        expires_at=now + ttl,
    )
    db.add(record)
    await db.flush()
    return raw_token


async def get_valid_auth_token(
    db: AsyncSession,
    raw_token: str,
    purpose: str,
) -> tuple[AuthToken, User]:
    token_value = (raw_token or "").strip()
    if not token_value:
        raise InvalidTokenError("Token is required.")

    token_hash = hash_auth_token(token_value)
    record = (
        await db.execute(
            select(AuthToken).where(
                AuthToken.token_hash == token_hash,
                AuthToken.purpose == purpose,
            )
        )
    ).scalar_one_or_none()
    if not record:
        raise InvalidTokenError("This link is invalid or has expired.")
    if record.used_at is not None:
        raise InvalidTokenError("This link has already been used. Please request a new one.")

    now = datetime.now(timezone.utc)
    if _ensure_utc(record.expires_at) <= now:
        raise InvalidTokenError("This link has expired. Please request a new one.")

    user = (await db.execute(select(User).where(User.id == record.user_id))).scalar_one_or_none()
    if not user:
        raise InvalidTokenError("This link is invalid or has expired.")
    if record.sent_to_email.strip().lower() != user.email.strip().lower():
        raise InvalidTokenError("This link is no longer valid for this account.")

    return record, user


async def verify_email_token(db: AsyncSession, raw_token: str) -> User:
    record, user = await get_valid_auth_token(db, raw_token, PURPOSE_EMAIL_VERIFY)
    now = datetime.now(timezone.utc)
    record.used_at = now
    user.is_email_verified = True
    user.email_verified_at = now
    await db.flush()
    return user


async def reset_password_with_token(db: AsyncSession, raw_token: str, new_password: str) -> User:
    record, user = await get_valid_auth_token(db, raw_token, PURPOSE_PASSWORD_RESET)
    now = datetime.now(timezone.utc)
    record.used_at = now
    user.password_hash = hash_password(new_password)
    user.password_changed_at = now
    user.token_version = (user.token_version or 0) + 1
    # Clicking a link delivered to the user's inbox proves email ownership
    if not user.is_email_verified:
        user.is_email_verified = True
        user.email_verified_at = now
    # Invalidate any other outstanding reset tokens for this user
    await db.execute(
        update(AuthToken)
        .where(
            AuthToken.user_id == user.id,
            AuthToken.purpose == PURPOSE_PASSWORD_RESET,
            AuthToken.used_at.is_(None),
        )
        .values(used_at=now)
    )
    await db.flush()
    return user


async def change_user_password(
    db: AsyncSession,
    user: User,
    current_password: str,
    new_password: str,
) -> User:
    if not verify_password(current_password, user.password_hash):
        raise ValueError("Current password is incorrect")
    if current_password == new_password:
        raise ValidationError("New password must be different from your current password")
    now = datetime.now(timezone.utc)
    user.password_hash = hash_password(new_password)
    user.password_changed_at = now
    user.token_version = (user.token_version or 0) + 1
    await db.flush()
    return user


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
        is_email_verified=bool(user.is_email_verified),
        email_verified_at=user.email_verified_at,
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
    if get_settings().require_email_verification and not user.is_email_verified:
        raise EmailNotVerifiedError("Please verify your email address before signing in.")
    return user
