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
    organisation_id: uuid.UUID | None = None
    organisation_name: str | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut
