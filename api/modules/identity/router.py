from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import text

from api.core.config import get_settings
from api.core.db import system_session, tenant_session
from api.core.deps import AuthContext, current_auth
from api.core.rate_limit import limiter
from api.core.security import hash_password, issue_access_token

from .schemas import AcceptInviteRequest, AuthResponse, LoginRequest, OrgMembership, UserPublic
from .service import IdentityService

router = APIRouter(prefix="/auth", tags=["Auth"])


@router.post("/login", response_model=AuthResponse)
@limiter.limit("10/minute")
async def login(request: Request, payload: LoginRequest) -> AuthResponse:
    async with system_session() as session:
        svc = IdentityService(session)
        return await svc.login(payload.email, payload.password)


@router.post("/accept-invite", response_model=AuthResponse)
async def accept_invite(payload: AcceptInviteRequest) -> AuthResponse:
    async with system_session() as db:
        inv = (await db.execute(
            text("""
                SELECT id, organization_id, email, role, expires_at, accepted_at
                FROM user_invitations
                WHERE token = :token
            """),
            {"token": str(payload.token)},
        )).mappings().first()

        if not inv:
            raise HTTPException(status_code=404, detail="Invitation not found")
        if inv["accepted_at"] is not None:
            raise HTTPException(status_code=410, detail="Invitation already used")
        if inv["expires_at"] < datetime.now(timezone.utc):
            raise HTTPException(status_code=410, detail="Invitation has expired")

        # Reuse existing user or create new one
        existing = (await db.execute(
            text("SELECT id FROM users WHERE email = :email AND deleted_at IS NULL"),
            {"email": inv["email"]},
        )).first()

        now = datetime.now(timezone.utc)
        if existing:
            user_id = existing[0]
            await db.execute(
                text("UPDATE users SET hashed_password = :pw, full_name = :fn, is_active = true, updated_at = :now WHERE id = :id"),
                {"pw": hash_password(payload.password), "fn": payload.full_name, "now": now, "id": str(user_id)},
            )
        else:
            result = await db.execute(
                text("""
                    INSERT INTO users (id, email, hashed_password, full_name, role, locale,
                                       is_active, created_at, updated_at)
                    VALUES (gen_random_uuid(), :email, :pw, :fn, :role, 'en-US', true, :now, :now)
                    RETURNING id
                """),
                {
                    "email": inv["email"],
                    "pw": hash_password(payload.password),
                    "fn": payload.full_name,
                    "role": inv["role"],
                    "now": now,
                },
            )
            user_id = result.scalar_one()

        # Upsert org membership
        await db.execute(
            text("""
                INSERT INTO organization_members (organization_id, user_id, role, joined_at)
                VALUES (:org_id, :user_id, :role, :now)
                ON CONFLICT (organization_id, user_id) DO UPDATE
                  SET role = EXCLUDED.role
            """),
            {"org_id": str(inv["organization_id"]), "user_id": str(user_id), "role": inv["role"], "now": now},
        )

        # Mark invitation accepted
        await db.execute(
            text("UPDATE user_invitations SET accepted_at = :now WHERE id = :id"),
            {"now": now, "id": str(inv["id"])},
        )

        # Fetch org for response
        org = (await db.execute(
            text("SELECT id, name, slug FROM organizations WHERE id = :id"),
            {"id": str(inv["organization_id"])},
        )).mappings().first()

        token, expires_at = issue_access_token(
            user_id=UUID(str(user_id)),
            org_id=UUID(str(inv["organization_id"])),
            role=inv["role"],
        )

        settings = get_settings()
        return AuthResponse(
            access_token=token,
            expires_in=settings.jwt_access_ttl_seconds,
            expires_at=expires_at,
            user=UserPublic(
                id=UUID(str(user_id)),
                email=inv["email"],
                full_name=payload.full_name,
                role=inv["role"],
                locale="en-US",
                organizations=[
                    OrgMembership(
                        id=UUID(str(org["id"])),
                        name=org["name"],
                        slug=org["slug"],
                        role=inv["role"],
                    )
                ],
            ),
        )


@router.get("/me", response_model=UserPublic)
async def me(auth: AuthContext = Depends(current_auth)) -> UserPublic:
    async with tenant_session(
        org_id=auth.org_id, user_id=auth.user_id, role=auth.role
    ) as session:
        svc = IdentityService(session)
        return await svc.me(auth.user_id)
