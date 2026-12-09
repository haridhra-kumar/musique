from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from ..database import get_db
from ..dependencies import get_current_user
from ..models.user import User
from ..schemas.user import LoginRequest, RegisterRequest, TokenResponse, UserOut
from ..services.auth import (
    ConflictError,
    ValidationError,
    authenticate_user,
    build_user_out,
    create_access_token,
    is_join_code_taken,
    normalize_custom_code,
    register_user,
)

router = APIRouter(prefix="/auth", tags=["auth"])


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
async def register(body: RegisterRequest, db: AsyncSession = Depends(get_db)):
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

    token = create_access_token(user.id, role=user.role)
    user_out = await build_user_out(db, user)
    return TokenResponse(access_token=token, user=user_out)


@router.post("/login", response_model=TokenResponse)
async def login(body: LoginRequest, db: AsyncSession = Depends(get_db)):
    try:
        user = await authenticate_user(db, body.email, body.password)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(e))

    token = create_access_token(user.id, role=user.role)
    user_out = await build_user_out(db, user)
    return TokenResponse(access_token=token, user=user_out)


@router.get("/me", response_model=UserOut)
async def me(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    return await build_user_out(db, user)
