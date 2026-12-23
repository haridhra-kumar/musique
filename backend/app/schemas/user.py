from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, Field


class RegisterRequest(BaseModel):
    email: EmailStr
    name: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=6)
    role: Literal["student", "teacher", "org_admin"] = "student"
    organisation_name: str | None = Field(default=None, max_length=150)
    organisation_description: str | None = None
    invite_code: str | None = Field(default=None, max_length=32)
    teacher_code: str | None = Field(default=None, max_length=32)
    studio_name: str | None = Field(default=None, max_length=150)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class UserOut(BaseModel):
    id: uuid.UUID
    email: str
    name: str
    credits: int
    plan_type: str
    role: str = "student"
    is_email_verified: bool = False
    email_verified_at: datetime | None = None
    organisation_id: uuid.UUID | None = None
    organisation_name: str | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class MessageResponse(BaseModel):
    message: str


class VerifyEmailRequest(BaseModel):
    token: str = Field(min_length=1, max_length=256)


class VerifyEmailResponse(BaseModel):
    message: str
    is_email_verified: bool = True


class ResendVerificationRequest(BaseModel):
    email: EmailStr | None = None


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetTokenStatusResponse(BaseModel):
    valid: bool
    message: str | None = None


class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=1, max_length=256)
    new_password: str = Field(min_length=6)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1)
    new_password: str = Field(min_length=6)
