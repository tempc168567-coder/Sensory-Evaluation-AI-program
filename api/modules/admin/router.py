"""Admin console endpoints — org management, member management, invitations, usage stats."""
import smtplib
from datetime import datetime, timezone
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, EmailStr
from sqlalchemy import func, select, text

from api.shared.audit import audit_event

from api.core.config import get_settings
from api.core.db import system_session
from api.core.deps import AuthContext, require_role
from api.core.logging import get_logger
from api.modules.identity.models import Organization, OrganizationMember, User

router = APIRouter(prefix="/admin", tags=["Admin"])

_VALID_ROLES = {"researcher", "panel_manager", "viewer", "admin"}


# ── Schemas ───────────────────────────────────────────────────────────────────

class OrgPublic(BaseModel):
    id: UUID
    name: str
    slug: str
    created_at: datetime


class OrgPatch(BaseModel):
    name: str


class OrgMemberPublic(BaseModel):
    user_id: UUID
    email: str
    full_name: str
    role: str
    is_active: bool
    joined_at: datetime
    last_login_at: datetime | None


class MemberRolePatch(BaseModel):
    role: str


class UserInvitationPublic(BaseModel):
    id: UUID
    email: str
    role: str
    invited_by: UUID | None
    created_at: datetime
    expires_at: datetime
    accepted_at: datetime | None


class UserInvitationCreate(BaseModel):
    email: EmailStr
    role: str = "researcher"


class UsageStatDay(BaseModel):
    date: str
    sessions: int


class UsageStats(BaseModel):
    total_studies: int
    total_panelists: int
    total_sessions: int
    sessions_last_30d: int
    total_analyses: int
    total_exports: int
    total_members: int
    daily_sessions: list[UsageStatDay]


class AuditLogEntry(BaseModel):
    id: int
    actor_id: UUID | None
    action: str
    entity_type: str
    entity_id: UUID
    before: dict | None = None
    after: dict | None = None
    ip_hash: str | None = None
    at: datetime


# ── Org ───────────────────────────────────────────────────────────────────────

@router.get("/org", response_model=OrgPublic)
async def get_org(auth: AuthContext = Depends(require_role("admin"))) -> OrgPublic:
    async with system_session() as db:
        org = await db.get(Organization, auth.org_id)
        if not org:
            raise HTTPException(status_code=404, detail="Organization not found")
        return OrgPublic(id=org.id, name=org.name, slug=org.slug, created_at=org.created_at)


@router.patch("/org", response_model=OrgPublic)
async def patch_org(
    payload: OrgPatch,
    auth: AuthContext = Depends(require_role("admin")),
) -> OrgPublic:
    async with system_session() as db:
        org = await db.get(Organization, auth.org_id)
        if not org:
            raise HTTPException(status_code=404, detail="Organization not found")
        org.name = payload.name.strip()
        await db.flush()
        return OrgPublic(id=org.id, name=org.name, slug=org.slug, created_at=org.created_at)


# ── Members ───────────────────────────────────────────────────────────────────

@router.get("/members", response_model=list[OrgMemberPublic])
async def list_members(
    auth: AuthContext = Depends(require_role("admin")),
) -> list[OrgMemberPublic]:
    async with system_session() as db:
        stmt = (
            select(OrganizationMember, User)
            .join(User, OrganizationMember.user_id == User.id)
            .where(OrganizationMember.organization_id == auth.org_id)
            .order_by(OrganizationMember.joined_at)
        )
        rows = (await db.execute(stmt)).all()
        return [
            OrgMemberPublic(
                user_id=u.id,
                email=u.email,
                full_name=u.full_name,
                role=m.role,
                is_active=u.is_active,
                joined_at=m.joined_at,
                last_login_at=u.last_login_at,
            )
            for m, u in rows
        ]


@router.patch("/members/{user_id}", response_model=OrgMemberPublic)
async def patch_member(
    user_id: UUID,
    payload: MemberRolePatch,
    auth: AuthContext = Depends(require_role("admin")),
) -> OrgMemberPublic:
    if payload.role not in _VALID_ROLES:
        raise HTTPException(status_code=422, detail=f"Invalid role. Must be one of: {', '.join(sorted(_VALID_ROLES))}")
    if user_id == auth.user_id:
        raise HTTPException(status_code=400, detail="Cannot change your own role")
    async with system_session() as db:
        stmt = (
            select(OrganizationMember, User)
            .join(User, OrganizationMember.user_id == User.id)
            .where(
                OrganizationMember.organization_id == auth.org_id,
                OrganizationMember.user_id == user_id,
            )
        )
        row = (await db.execute(stmt)).first()
        if not row:
            raise HTTPException(status_code=404, detail="Member not found")
        m, u = row
        old_role = m.role
        m.role = payload.role
        await db.flush()
        await audit_event(
            db,
            action="member.role_changed",
            entity_type="organization_members",
            entity_id=user_id,
            actor_id=auth.user_id,
            before={"role": old_role},
            after={"role": payload.role},
        )
        return OrgMemberPublic(
            user_id=u.id,
            email=u.email,
            full_name=u.full_name,
            role=m.role,
            is_active=u.is_active,
            joined_at=m.joined_at,
            last_login_at=u.last_login_at,
        )


@router.delete("/members/{user_id}", status_code=204)
async def deactivate_member(
    user_id: UUID,
    auth: AuthContext = Depends(require_role("admin")),
) -> None:
    if user_id == auth.user_id:
        raise HTTPException(status_code=400, detail="Cannot deactivate your own account")
    async with system_session() as db:
        user = await db.get(User, user_id)
        if not user:
            raise HTTPException(status_code=404, detail="User not found")
        member_check = await db.execute(
            select(OrganizationMember).where(
                OrganizationMember.organization_id == auth.org_id,
                OrganizationMember.user_id == user_id,
            )
        )
        if not member_check.scalar_one_or_none():
            raise HTTPException(status_code=404, detail="Member not found in your organization")
        user.is_active = False
        await db.flush()
        await audit_event(
            db,
            action="member.deactivated",
            entity_type="users",
            entity_id=user_id,
            actor_id=auth.user_id,
            before={"is_active": True},
            after={"is_active": False},
        )


# ── Invitations ───────────────────────────────────────────────────────────────

@router.get("/invitations", response_model=list[UserInvitationPublic])
async def list_invitations(
    auth: AuthContext = Depends(require_role("admin")),
) -> list[UserInvitationPublic]:
    async with system_session() as db:
        rows = await db.execute(
            text("""
                SELECT id, email, role, invited_by, created_at, expires_at, accepted_at
                FROM user_invitations
                WHERE organization_id = :org_id
                  AND accepted_at IS NULL
                  AND expires_at > now()
                ORDER BY created_at DESC
            """),
            {"org_id": str(auth.org_id)},
        )
        return [
            UserInvitationPublic(
                id=r.id,
                email=r.email,
                role=r.role,
                invited_by=r.invited_by,
                created_at=r.created_at,
                expires_at=r.expires_at,
                accepted_at=r.accepted_at,
            )
            for r in rows.mappings()
        ]


@router.post("/invitations", response_model=UserInvitationPublic, status_code=201)
async def create_invitation(
    payload: UserInvitationCreate,
    auth: AuthContext = Depends(require_role("admin")),
) -> UserInvitationPublic:
    if payload.role not in _VALID_ROLES:
        raise HTTPException(status_code=422, detail=f"Invalid role. Must be one of: {', '.join(sorted(_VALID_ROLES))}")

    async with system_session() as db:
        # Check for existing pending invitation for same email+org
        existing = await db.execute(
            text("""
                SELECT id FROM user_invitations
                WHERE organization_id = :org_id AND email = :email
                  AND accepted_at IS NULL AND expires_at > now()
            """),
            {"org_id": str(auth.org_id), "email": payload.email},
        )
        if existing.first():
            raise HTTPException(status_code=409, detail="A pending invitation for this email already exists")

        row = await db.execute(
            text("""
                INSERT INTO user_invitations (organization_id, email, role, invited_by)
                VALUES (:org_id, :email, :role, :invited_by)
                RETURNING id, email, role, invited_by, created_at, expires_at, accepted_at, token
            """),
            {
                "org_id": str(auth.org_id),
                "email": payload.email,
                "role": payload.role,
                "invited_by": str(auth.user_id),
            },
        )
        inv = dict(row.mappings().first())
        await audit_event(
            db,
            action="invitation.created",
            entity_type="user_invitations",
            entity_id=inv["id"],
            actor_id=auth.user_id,
            after={"email": inv["email"], "role": inv["role"]},
        )

    settings = get_settings()
    invite_url = f"{settings.app_base_url}/invite?token={inv['token']}"

    try:
        _send_invite_email(
            to_email=inv["email"],
            invite_url=invite_url,
            role=inv["role"],
            settings=settings,
        )
    except Exception as exc:
        get_logger("admin.invitations").warning(
            "invite_email_failed", email=inv["email"], error=str(exc)
        )

    return UserInvitationPublic(
        id=inv["id"],
        email=inv["email"],
        role=inv["role"],
        invited_by=inv["invited_by"],
        created_at=inv["created_at"],
        expires_at=inv["expires_at"],
        accepted_at=inv["accepted_at"],
    )


@router.delete("/invitations/{invitation_id}", status_code=204)
async def revoke_invitation(
    invitation_id: UUID,
    auth: AuthContext = Depends(require_role("admin")),
) -> None:
    async with system_session() as db:
        result = await db.execute(
            text("""
                DELETE FROM user_invitations
                WHERE id = :id AND organization_id = :org_id AND accepted_at IS NULL
            """),
            {"id": str(invitation_id), "org_id": str(auth.org_id)},
        )
        if result.rowcount == 0:
            raise HTTPException(status_code=404, detail="Invitation not found or already accepted")
        await audit_event(
            db,
            action="invitation.revoked",
            entity_type="user_invitations",
            entity_id=invitation_id,
            actor_id=auth.user_id,
        )


# ── Stats ─────────────────────────────────────────────────────────────────────

@router.get("/stats", response_model=UsageStats)
async def get_stats(
    auth: AuthContext = Depends(require_role("admin")),
) -> UsageStats:
    async with system_session() as db:
        org_id = str(auth.org_id)

        counts = await db.execute(
            text("""
                SELECT
                  (SELECT COUNT(*) FROM studies WHERE organization_id = :org) AS total_studies,
                  (SELECT COUNT(*) FROM panelists WHERE organization_id = :org AND deleted_at IS NULL) AS total_panelists,
                  (SELECT COUNT(*) FROM sessions s
                   JOIN deployments d ON d.id = s.deployment_id
                   JOIN study_versions sv ON sv.id = d.study_version_id
                   JOIN studies st ON st.id = sv.study_id
                   WHERE st.organization_id = :org) AS total_sessions,
                  (SELECT COUNT(*) FROM sessions s
                   JOIN deployments d ON d.id = s.deployment_id
                   JOIN study_versions sv ON sv.id = d.study_version_id
                   JOIN studies st ON st.id = sv.study_id
                   WHERE st.organization_id = :org
                     AND s.started_at >= now() - INTERVAL '30 days') AS sessions_last_30d,
                  (SELECT COUNT(*) FROM analyses a
                   JOIN study_versions sv ON sv.id = a.study_version_id
                   JOIN studies st ON st.id = sv.study_id
                   WHERE st.organization_id = :org) AS total_analyses,
                  (SELECT COUNT(*) FROM exports e
                   WHERE e.organization_id = :org) AS total_exports,
                  (SELECT COUNT(*) FROM organization_members WHERE organization_id = :org) AS total_members
            """),
            {"org": org_id},
        )
        c = counts.mappings().first()

        daily = await db.execute(
            text("""
                SELECT DATE(s.started_at) AS date, COUNT(*) AS sessions
                FROM sessions s
                JOIN deployments d ON d.id = s.deployment_id
                JOIN study_versions sv ON sv.id = d.study_version_id
                JOIN studies st ON st.id = sv.study_id
                WHERE st.organization_id = :org
                  AND s.started_at >= now() - INTERVAL '30 days'
                GROUP BY DATE(s.started_at)
                ORDER BY date
            """),
            {"org": org_id},
        )
        daily_sessions = [
            UsageStatDay(date=str(r.date), sessions=r.sessions)
            for r in daily
        ]

        return UsageStats(
            total_studies=c["total_studies"] or 0,
            total_panelists=c["total_panelists"] or 0,
            total_sessions=c["total_sessions"] or 0,
            sessions_last_30d=c["sessions_last_30d"] or 0,
            total_analyses=c["total_analyses"] or 0,
            total_exports=c["total_exports"] or 0,
            total_members=c["total_members"] or 0,
            daily_sessions=daily_sessions,
        )


# ── Audit log ────────────────────────────────────────────────────────────────

@router.get("/audit-log", response_model=list[AuditLogEntry])
async def list_audit_log(
    entity_type: str | None = None,
    actor_id: UUID | None = None,
    limit: int = Query(default=100, le=500),
    offset: int = Query(default=0, ge=0),
    auth: AuthContext = Depends(require_role("admin")),
) -> list[AuditLogEntry]:
    async with system_session() as db:
        rows = await db.execute(
            text("""
                SELECT al.id, al.actor_id, al.action, al.entity_type, al.entity_id,
                       al.before, al.after, al.ip_hash, al.at
                FROM audit_log al
                JOIN organization_members om ON om.user_id = al.actor_id
                WHERE om.organization_id = :org_id
                  AND (:entity_type IS NULL OR al.entity_type = :entity_type)
                  AND (:actor_id IS NULL OR al.actor_id = CAST(:actor_id AS uuid))
                ORDER BY al.at DESC
                LIMIT :limit OFFSET :offset
            """),
            {
                "org_id": str(auth.org_id),
                "entity_type": entity_type,
                "actor_id": str(actor_id) if actor_id else None,
                "limit": limit,
                "offset": offset,
            },
        )
        return [AuditLogEntry(**dict(r)) for r in rows.mappings()]


# ── Email helper ──────────────────────────────────────────────────────────────

def _send_invite_email(to_email: str, invite_url: str, role: str, settings) -> None:
    html = f"""<!DOCTYPE html>
<html lang="en">
<body style="margin:0;padding:0;background:#f8fafc;font-family:Arial,Helvetica,sans-serif;">
<table width="100%" cellpadding="0" cellspacing="0" style="padding:40px 0;">
  <tr><td align="center">
    <table width="600" cellpadding="0" cellspacing="0"
           style="background:#ffffff;border-radius:12px;overflow:hidden;
                  box-shadow:0 2px 12px rgba(0,0,0,0.08);">
      <tr>
        <td style="background:#2563eb;padding:28px 40px;">
          <p style="margin:0;font-size:0.75rem;font-weight:700;letter-spacing:0.1em;
                    text-transform:uppercase;color:#bfdbfe;">
            Sensory Research Platform
          </p>
          <h1 style="margin:8px 0 0;font-size:1.4rem;color:#ffffff;">You've been invited</h1>
        </td>
      </tr>
      <tr>
        <td style="padding:36px 40px;">
          <p style="margin:0 0 16px;font-size:1rem;color:#111827;">
            You have been invited to join the Sensory Research Platform as a
            <strong>{role}</strong>.
          </p>
          <p style="margin:0 0 24px;font-size:0.95rem;color:#374151;line-height:1.6;">
            Click the button below to set up your account. This invitation expires in 7 days.
          </p>
          <table cellpadding="0" cellspacing="0" style="margin:0 0 28px;">
            <tr>
              <td style="background:#2563eb;border-radius:8px;padding:14px 32px;">
                <a href="{invite_url}"
                   style="color:#ffffff;font-size:1rem;font-weight:700;
                          text-decoration:none;display:block;">
                  Accept Invitation →
                </a>
              </td>
            </tr>
          </table>
          <p style="margin:0;font-size:0.85rem;color:#6b7280;line-height:1.5;">
            If the button does not work, copy and paste this link:<br>
            <a href="{invite_url}" style="color:#2563eb;word-break:break-all;">{invite_url}</a>
          </p>
        </td>
      </tr>
      <tr>
        <td style="background:#f9fafb;border-top:1px solid #e5e7eb;padding:20px 40px;">
          <p style="margin:0;font-size:0.75rem;color:#9ca3af;">
            Sensory Research Platform &middot; This email was sent to {to_email}.
            If you were not expecting this, you may ignore it.
          </p>
        </td>
      </tr>
    </table>
  </td></tr>
</table>
</body>
</html>"""

    msg = MIMEMultipart("alternative")
    msg["Subject"] = "You've been invited to the Sensory Research Platform"
    msg["From"] = settings.smtp_from
    msg["To"] = to_email
    msg.attach(MIMEText(html, "html", "utf-8"))

    with smtplib.SMTP(settings.smtp_host, settings.smtp_port) as server:
        if settings.smtp_tls:
            server.starttls()
        if settings.smtp_user and settings.smtp_password:
            server.login(settings.smtp_user, settings.smtp_password)
        server.sendmail(settings.smtp_from, [to_email], msg.as_string())
