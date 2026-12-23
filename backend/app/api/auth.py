from __future__ import annotations

import uuid
from datetime import timedelta
from urllib.parse import quote

import jwt
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..config import get_settings
from ..database import get_db
from ..dependencies import get_current_user
from ..models.user import User
from ..schemas.user import (
    ChangePasswordRequest,
    ForgotPasswordRequest,
    LoginRequest,
    MessageResponse,
    RegisterRequest,
    ResendVerificationRequest,
    ResetPasswordRequest,
    ResetTokenStatusResponse,
    TokenResponse,
    UserOut,
    VerifyEmailRequest,
    VerifyEmailResponse,
)
from ..services.auth import (
    PURPOSE_EMAIL_VERIFY,
    PURPOSE_PASSWORD_RESET,
    ConflictError,
    EmailNotVerifiedError,
    InvalidTokenError,
    ValidationError,
    authenticate_user,
    build_user_out,
    change_user_password,
    create_access_token,
    get_valid_auth_token,
    is_join_code_taken,
    issue_auth_token,
    normalize_custom_code,
    register_user,
    reset_password_with_token,
    verify_email_token,
)
from ..services.email import (
    send_password_changed_notice,
    send_password_reset_email,
    send_verification_email,
)
from ..services.rate_limit import check_and_set_cooldown, check_rate_limit

router = APIRouter(prefix="/auth", tags=["auth"])
optional_security = HTTPBearer(auto_error=False)


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def _build_action_url(path: str, token: str) -> str:
    base = get_settings().effective_frontend_url
    return f"{base}{path}?token={quote(token, safe='')}"


async def _try_get_optional_user(
    credentials: HTTPAuthorizationCredentials | None,
    db: AsyncSession,
) -> User | None:
    if not credentials or not credentials.credentials:
        return None
    cfg = get_settings()
    try:
        payload = jwt.decode(credentials.credentials, cfg.jwt_secret, algorithms=[cfg.jwt_algorithm])
        user_id = payload.get("sub")
        if not user_id:
            return None
        user = (await db.execute(select(User).where(User.id == uuid.UUID(user_id)))).scalar_one_or_none()
        if not user:
            return None
        if payload.get("ver", 0) != (user.token_version or 0):
            return None
        return user
    except Exception:
        return None


@router.get("/check-code")
async def check_code_availability(
    code: str = Query(..., min_length=1, max_length=32),
    db: AsyncSession = Depends(get_db),
):
    try:
        normalized = normalize_custom_code(code)
    except ValidationError as e:
        return {"available": False, "normalized": code.strip().upper(), "message": str(e)}

    taken = await is_join_code_taken(db, normalized)
    if taken:
        return {
            "available": False,
            "normalized": normalized,
            "message": "This code already exists. Please choose a different code.",
        }
    return {
        "available": True,
        "normalized": normalized,
        "message": "Code is available.",
    }


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def register(
    body: RegisterRequest,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
):
    try:
        user = await register_user(
            db,
            body.email,
            body.name,
            body.password,
            role=body.role,
            organisation_name=body.organisation_name,
            organisation_description=body.organisation_description,
            invite_code=body.invite_code,
            teacher_code=body.teacher_code,
            studio_name=body.studio_name,
        )
    except ConflictError as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e))
    except ValidationError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))

    cfg = get_settings()
    raw_token = await issue_auth_token(
        db,
        user,
        PURPOSE_EMAIL_VERIFY,
        timedelta(hours=cfg.email_verification_expire_hours),
    )
    await check_and_set_cooldown(
        f"resend_verify:user:{user.id}",
        cfg.auth_email_cooldown_seconds,
    )
    verify_url = _build_action_url("/verify-email", raw_token)
    background_tasks.add_task(
        send_verification_email,
        to_email=user.email,
        name=user.name,
        verify_url=verify_url,
        expires_hours=cfg.email_verification_expire_hours,
    )

    token = create_access_token(user.id, role=user.role, token_version=user.token_version or 0)
    user_out = await build_user_out(db, user)
    return TokenResponse(access_token=token, user=user_out)


@router.post("/login", response_model=TokenResponse)
async def login(body: LoginRequest, db: AsyncSession = Depends(get_db)):
    try:
        user = await authenticate_user(db, body.email, body.password)
    except EmailNotVerifiedError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(e))

    token = create_access_token(user.id, role=user.role, token_version=user.token_version or 0)
    user_out = await build_user_out(db, user)
    return TokenResponse(access_token=token, user=user_out)


@router.get("/me", response_model=UserOut)
async def me(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    return await build_user_out(db, user)


@router.post("/verify-email", response_model=VerifyEmailResponse)
async def verify_email(body: VerifyEmailRequest, db: AsyncSession = Depends(get_db)):
    try:
        await verify_email_token(db, body.token)
    except InvalidTokenError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    return VerifyEmailResponse(
        message="Your email has been verified. You're all set!",
        is_email_verified=True,
    )


@router.post("/resend-verification", response_model=MessageResponse)
async def resend_verification(
    request: Request,
    background_tasks: BackgroundTasks,
    body: ResendVerificationRequest | None = None,
    credentials: HTTPAuthorizationCredentials | None = Depends(optional_security),
    db: AsyncSession = Depends(get_db),
):
    generic_msg = "If that account needs verification, we've sent a new verification link."
    cfg = get_settings()
    ip_ok = await check_rate_limit(
        f"resend_verify:ip:{_client_ip(request)}",
        cfg.auth_email_ip_limit,
        cfg.auth_email_ip_window_seconds,
    )
    if not ip_ok:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many requests. Please wait a few minutes and try again.",
        )

    user = await _try_get_optional_user(credentials, db)
    if not user and body and body.email:
        norm_email = body.email.strip().lower()
        user = (await db.execute(select(User).where(User.email == norm_email))).scalar_one_or_none()

    if not user or user.is_email_verified:
        return MessageResponse(message=generic_msg)

    allowed = await check_and_set_cooldown(
        f"resend_verify:user:{user.id}",
        cfg.auth_email_cooldown_seconds,
    )
    if not allowed:
        if credentials is not None:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Please wait {cfg.auth_email_cooldown_seconds} seconds before requesting another email.",
            )
        return MessageResponse(message=generic_msg)

    raw_token = await issue_auth_token(
        db,
        user,
        PURPOSE_EMAIL_VERIFY,
        timedelta(hours=cfg.email_verification_expire_hours),
    )
    verify_url = _build_action_url("/verify-email", raw_token)
    background_tasks.add_task(
        send_verification_email,
        to_email=user.email,
        name=user.name,
        verify_url=verify_url,
        expires_hours=cfg.email_verification_expire_hours,
    )
    return MessageResponse(message=generic_msg)


@router.post("/forgot-password", response_model=MessageResponse)
async def forgot_password(
    body: ForgotPasswordRequest,
    request: Request,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
):
    generic_msg = "If an account exists for that email, a password reset link has been sent."
    cfg = get_settings()
    ip_ok = await check_rate_limit(
        f"forgot_pwd:ip:{_client_ip(request)}",
        cfg.auth_email_ip_limit,
        cfg.auth_email_ip_window_seconds,
    )
    if not ip_ok:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many requests. Please wait a few minutes and try again.",
        )

    norm_email = body.email.strip().lower()
    user = (await db.execute(select(User).where(User.email == norm_email))).scalar_one_or_none()
    if not user:
        return MessageResponse(message=generic_msg)

    allowed = await check_and_set_cooldown(
        f"forgot_pwd:user:{user.id}",
        cfg.auth_email_cooldown_seconds,
    )
    if not allowed:
        return MessageResponse(message=generic_msg)

    raw_token = await issue_auth_token(
        db,
        user,
        PURPOSE_PASSWORD_RESET,
        timedelta(minutes=cfg.password_reset_expire_minutes),
    )
    reset_url = _build_action_url("/reset-password", raw_token)
    background_tasks.add_task(
        send_password_reset_email,
        to_email=user.email,
        name=user.name,
        reset_url=reset_url,
        expires_minutes=cfg.password_reset_expire_minutes,
    )
    return MessageResponse(message=generic_msg)


@router.get("/reset-password/validate", response_model=ResetTokenStatusResponse)
async def validate_reset_token(
    token: str = Query(..., min_length=1, max_length=256),
    db: AsyncSession = Depends(get_db),
):
    try:
        await get_valid_auth_token(db, token, PURPOSE_PASSWORD_RESET)
    except InvalidTokenError as e:
        return ResetTokenStatusResponse(valid=False, message=str(e))
    return ResetTokenStatusResponse(valid=True)


@router.post("/reset-password", response_model=MessageResponse)
async def reset_password(
    body: ResetPasswordRequest,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
):
    try:
        user = await reset_password_with_token(db, body.token, body.new_password)
    except InvalidTokenError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))

    background_tasks.add_task(
        send_password_changed_notice,
        to_email=user.email,
        name=user.name,
    )
    return MessageResponse(
        message="Your password has been updated. Please sign in with your new password."
    )


@router.post("/change-password", response_model=TokenResponse)
async def change_password(
    body: ChangePasswordRequest,
    background_tasks: BackgroundTasks,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        updated_user = await change_user_password(
            db, user, body.current_password, body.new_password
        )
    except ValidationError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))

    background_tasks.add_task(
        send_password_changed_notice,
        to_email=updated_user.email,
        name=updated_user.name,
    )
    new_token = create_access_token(
        updated_user.id,
        role=updated_user.role,
        token_version=updated_user.token_version or 0,
    )
    user_out = await build_user_out(db, updated_user)
    return TokenResponse(access_token=new_token, user=user_out)
