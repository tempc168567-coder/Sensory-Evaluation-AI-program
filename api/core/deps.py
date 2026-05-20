from dataclasses import dataclass
from uuid import UUID

from fastapi import Depends, Header, Request

from api.core.errors import Forbidden, Unauthorized
from api.core.security import InvalidTokenError, decode_token


@dataclass(frozen=True, slots=True)
class AuthContext:
    user_id: UUID
    org_id: UUID
    role: str
    jti: str


async def current_auth(
    request: Request,
    authorization: str | None = Header(default=None),
    x_organization_id: str | None = Header(default=None, alias="X-Organization-Id"),
) -> AuthContext:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise Unauthorized("Missing Bearer token")
    token = authorization[7:]
    try:
        claims = decode_token(token)
    except InvalidTokenError as exc:
        raise Unauthorized(f"Invalid token: {exc}") from exc

    sub = claims.get("sub")
    org_claim = claims.get("org")
    role = claims.get("role")
    jti = claims.get("jti", "")

    if not (sub and org_claim and role):
        raise Unauthorized("Token missing required claims")

    if x_organization_id and x_organization_id != org_claim:
        raise Forbidden("Token org does not match X-Organization-Id header")

    ctx = AuthContext(
        user_id=UUID(sub),
        org_id=UUID(org_claim),
        role=role,
        jti=jti,
    )
    request.state.auth = ctx
    return ctx


def require_role(*allowed: str):
    """Return a dependency that asserts the auth ctx role is in allowed."""
    async def _checker(auth: AuthContext = Depends(current_auth)) -> AuthContext:
        if auth.role not in allowed and auth.role != "admin":
            raise Forbidden(f"Role {auth.role} not allowed; requires one of {allowed}")
        return auth
    return _checker
