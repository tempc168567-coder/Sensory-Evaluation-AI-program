from fastapi import APIRouter, Depends, Request

from api.core.db import system_session, tenant_session
from api.core.deps import AuthContext, current_auth
from api.core.rate_limit import limiter

from .schemas import AuthResponse, LoginRequest, UserPublic
from .service import IdentityService

router = APIRouter(prefix="/auth", tags=["Auth"])


@router.post("/login", response_model=AuthResponse)
@limiter.limit("10/minute")
async def login(request: Request, payload: LoginRequest) -> AuthResponse:
    async with system_session() as session:
        svc = IdentityService(session)
        return await svc.login(payload.email, payload.password)


@router.get("/me", response_model=UserPublic)
async def me(auth: AuthContext = Depends(current_auth)) -> UserPublic:
    async with tenant_session(
        org_id=auth.org_id, user_id=auth.user_id, role=auth.role
    ) as session:
        svc = IdentityService(session)
        return await svc.me(auth.user_id)
