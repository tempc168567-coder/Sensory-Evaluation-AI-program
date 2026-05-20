from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1)


class AcceptInviteRequest(BaseModel):
    token: UUID
    full_name: str = Field(min_length=1, max_length=200)
    password: str = Field(min_length=8)


class OrgMembership(BaseModel):
    id: UUID
    name: str
    slug: str
    role: str


class UserPublic(BaseModel):
    id: UUID
    email: EmailStr
    full_name: str
    role: str
    locale: str
    organizations: list[OrgMembership] = []


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "Bearer"
    expires_in: int
    expires_at: datetime
    user: UserPublic
