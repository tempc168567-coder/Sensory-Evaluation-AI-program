"""RQ job: send invitation emails to panelists."""
import asyncio
import smtplib
from datetime import datetime, timezone
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from uuid import UUID

from sqlalchemy import text

from api.core.config import get_settings
from api.core.db import system_session
from api.core.logging import configure_logging, get_logger


def send_invitations(invitation_ids: list[str]) -> None:
    configure_logging()
    asyncio.run(_send_invitations_async([UUID(i) for i in invitation_ids]))


async def _send_invitations_async(invitation_ids: list[UUID]) -> None:
    log = get_logger("invitations.job")
    settings = get_settings()

    async with system_session() as db:
        for inv_id in invitation_ids:
            row = await db.execute(
                text("""
                    SELECT
                      i.id, i.email, i.status,
                      d.name AS deployment_name, d.access_token, d.closes_at,
                      s.title AS study_title,
                      p.display_name AS panelist_name, p.external_id
                    FROM invitations i
                    JOIN deployments d ON d.id = i.deployment_id
                    JOIN study_versions sv ON sv.id = d.study_version_id
                    JOIN studies s ON s.id = sv.study_id
                    JOIN panelists p ON p.id = i.panelist_id
                    WHERE i.id = :id
                """),
                {"id": str(inv_id)},
            )
            inv = row.mappings().first()
            if not inv:
                log.warning("invitation_not_found", invitation_id=str(inv_id))
                continue

            deploy_link = f"{settings.runner_base_url}/?token={inv['access_token']}"
            panelist_name = inv["panelist_name"] or inv["external_id"] or "Panelist"
            closes_at_str = ""
            if inv["closes_at"]:
                closes_at_str = inv["closes_at"].strftime("%B %d, %Y %H:%M")

            html = _render_email(
                panelist_name=panelist_name,
                study_title=inv["study_title"],
                deployment_name=inv["deployment_name"],
                deploy_link=deploy_link,
                closes_at=closes_at_str,
                email=inv["email"],
            )

            try:
                _smtp_send(
                    to_email=inv["email"],
                    subject=f"Invitation: {inv['study_title']} — {inv['deployment_name']}",
                    html=html,
                    settings=settings,
                )
                await db.execute(
                    text("UPDATE invitations SET status='sent', sent_at=:now, error_detail=NULL WHERE id=:id"),
                    {"now": datetime.now(timezone.utc), "id": str(inv_id)},
                )
                log.info("invitation_sent", invitation_id=str(inv_id), email=inv["email"])
            except Exception as exc:
                err = str(exc)[:500]
                await db.execute(
                    text("UPDATE invitations SET status='failed', error_detail=:err WHERE id=:id"),
                    {"err": err, "id": str(inv_id)},
                )
                log.error("invitation_failed", invitation_id=str(inv_id), error=err)


def _smtp_send(to_email: str, subject: str, html: str, settings) -> None:
    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = settings.smtp_from
    msg["To"] = to_email
    msg.attach(MIMEText(html, "html", "utf-8"))

    with smtplib.SMTP(settings.smtp_host, settings.smtp_port) as server:
        if settings.smtp_tls:
            server.starttls()
        if settings.smtp_user and settings.smtp_password:
            server.login(settings.smtp_user, settings.smtp_password)
        server.sendmail(settings.smtp_from, [to_email], msg.as_string())


def _render_email(
    panelist_name: str,
    study_title: str,
    deployment_name: str,
    deploy_link: str,
    closes_at: str,
    email: str,
) -> str:
    return f"""<!DOCTYPE html>
<html lang="en">
<body style="margin:0;padding:0;background:#f8fafc;font-family:Arial,Helvetica,sans-serif;">
<table width="100%" cellpadding="0" cellspacing="0" style="padding:40px 0;">
  <tr><td align="center">
    <table width="600" cellpadding="0" cellspacing="0"
           style="background:#ffffff;border-radius:12px;overflow:hidden;
                  box-shadow:0 2px 12px rgba(0,0,0,0.08);">
      <!-- Header -->
      <tr>
        <td style="background:#2563eb;padding:28px 40px;">
          <p style="margin:0;font-size:0.75rem;font-weight:700;letter-spacing:0.1em;
                    text-transform:uppercase;color:#bfdbfe;">
            Sensory Research Platform
          </p>
          <h1 style="margin:8px 0 0;font-size:1.4rem;color:#ffffff;">{study_title}</h1>
        </td>
      </tr>
      <!-- Body -->
      <tr>
        <td style="padding:36px 40px;">
          <p style="margin:0 0 16px;font-size:1rem;color:#111827;">
            Dear <strong>{panelist_name}</strong>,
          </p>
          <p style="margin:0 0 24px;font-size:0.95rem;color:#374151;line-height:1.6;">
            You have been invited to participate in the sensory evaluation
            <strong>{deployment_name}</strong>.
            Please click the button below to begin.
          </p>
          <!-- CTA -->
          <table cellpadding="0" cellspacing="0" style="margin:0 0 28px;">
            <tr>
              <td style="background:#2563eb;border-radius:8px;padding:14px 32px;">
                <a href="{deploy_link}"
                   style="color:#ffffff;font-size:1rem;font-weight:700;
                          text-decoration:none;display:block;">
                  Begin Evaluation →
                </a>
              </td>
            </tr>
          </table>
          {f'<p style="margin:0 0 24px;font-size:0.85rem;color:#6b7280;">This evaluation closes on <strong>{closes_at}</strong>.</p>' if closes_at else ''}
          <p style="margin:0;font-size:0.85rem;color:#6b7280;line-height:1.5;">
            If the button does not work, copy and paste this link into your browser:<br>
            <a href="{deploy_link}" style="color:#2563eb;word-break:break-all;">{deploy_link}</a>
          </p>
        </td>
      </tr>
      <!-- Footer -->
      <tr>
        <td style="background:#f9fafb;border-top:1px solid #e5e7eb;padding:20px 40px;">
          <p style="margin:0;font-size:0.75rem;color:#9ca3af;">
            Sensory Research Platform &middot; This email was sent to {email}.
            If you were not expecting this invitation, you may ignore it.
          </p>
        </td>
      </tr>
    </table>
  </td></tr>
</table>
</body>
</html>"""
