import uuid
from datetime import datetime

from pydantic import BaseModel, EmailStr, Field, field_validator

from app.schemas.common import ORMModel


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=1, max_length=200)
    organization_name: str = Field(min_length=1, max_length=200)

    @field_validator("password")
    @classmethod
    def password_strength(cls, v: str) -> str:
        if v.lower() == v or v.upper() == v or not any(c.isdigit() for c in v):
            raise ValueError(
                "Password must contain upper and lower case letters and at least one digit"
            )
        return v


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class RefreshRequest(BaseModel):
    refresh_token: str


class TokenPair(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int


class UserOut(ORMModel):
    id: uuid.UUID
    email: str
    full_name: str
    is_active: bool
    is_email_verified: bool
    avatar_url: str | None = None
    created_at: datetime


class MembershipOut(ORMModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    role: str
    title: str | None = None
    client_id: uuid.UUID | None = None


class MeResponse(BaseModel):
    user: UserOut
    memberships: list["MembershipWithOrg"]


class OrganizationOut(ORMModel):
    id: uuid.UUID
    name: str
    slug: str
    industry: str | None = None
    currency: str
    logo_url: str | None = None


class MembershipWithOrg(MembershipOut):
    organization: OrganizationOut
    permissions: list[str] = []


class PasswordResetRequest(BaseModel):
    email: EmailStr


class PasswordResetConfirm(BaseModel):
    token: str
    new_password: str = Field(min_length=8, max_length=128)
