from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from api.core.config import get_settings
from api.core.errors import Unauthorized
from api.core.security import issue_access_token, verify_password
from api.shared.audit import audit_event

from .repository import UserRepo
from .schemas import AuthResponse, OrgMembership, UserPublic


class IdentityService:
    def __init__(self, session: AsyncSession) -> None:
        self.repo = UserRepo(session)

    async def login(self, email: str, password: str) -> AuthResponse:
        user = await self.repo.by_email(email)
        if not user or not user.hashed_password:
            raise Unauthorized("Invalid credentials")
        if not verify_password(password, user.hashed_password):
            raise Unauthorized("Invalid credentials")
        if not user.is_active:
            raise Unauthorized("Account disabled")

        memberships = await self.repo.memberships(user.id)
        if not memberships:
            raise Unauthorized("User has no organization membership")

        primary_membership, primary_org = memberships[0]

        token, expires_at = issue_access_token(
            user_id=user.id,
            org_id=primary_org.id,
            role=primary_membership.role,
        )

        now = datetime.now(timezone.utc)
        user.last_login_at = now

        await audit_event(
            self.repo.session,
            action="user.login",
            entity_type="users",
            entity_id=user.id,
            actor_id=user.id,
            after={"org_id": str(primary_org.id), "role": str(primary_membership.role)},
        )

        return AuthResponse(
            access_token=token,
            expires_in=get_settings().jwt_access_ttl_seconds,
            expires_at=expires_at,
            user=UserPublic(
                id=user.id,
                email=user.email,
                full_name=user.full_name,
                role=user.role,
                locale=user.locale,
                organizations=[
                    OrgMembership(id=o.id, name=o.name, slug=o.slug, role=m.role)
                    for m, o in memberships
                ],
            ),
        )

    async def me(self, user_id) -> UserPublic:
        user = await self.repo.by_id(user_id)
        if not user:
            raise Unauthorized("User not found")
        memberships = await self.repo.memberships(user.id)
        return UserPublic(
            id=user.id,
            email=user.email,
            full_name=user.full_name,
            role=user.role,
            locale=user.locale,
            organizations=[
                OrgMembership(id=o.id, name=o.name, slug=o.slug, role=m.role)
                for m, o in memberships
            ],
        )
