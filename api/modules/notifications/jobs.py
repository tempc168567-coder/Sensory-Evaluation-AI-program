"""RQ job: dispatch pending email-channel notifications."""
import asyncio
import json
import smtplib
from datetime import datetime, timezone
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from sqlalchemy import text

from api.core.config import get_settings
from api.core.db import system_session
from api.core.logging import configure_logging, get_logger


def send_pending_notifications() -> None:
    """RQ entry point — process unsent notifications."""
    configure_logging()
    asyncio.run(_send_pending_async())


async def _send_pending_async() -> None:
    log = get_logger("notifications.job")
    settings = get_settings()

    async with system_session() as db:
        rows = await db.execute(
            text(
                "SELECT n.id, n.channel, n.subject, n.body, n.user_id, "
                "       u.email AS user_email, u.full_name AS user_name "
                "FROM notifications n "
                "LEFT JOIN users u ON u.id = n.user_id "
                "WHERE n.sent_at IS NULL "
                "  AND n.scheduled_for <= NOW() "
                "  AND n.channel IN ('email', 'in_app') "
                "ORDER BY n.scheduled_for "
                "LIMIT 200"
            )
        )
        pending = rows.mappings().all()
        log.info("notifications_pending", count=len(pending))

        now = datetime.now(timezone.utc)

        for notif in pending:
            notif_id = str(notif["id"])
            channel = notif["channel"]

            try:
                if channel == "in_app":
                    # No external dispatch — just mark as sent
                    await db.execute(
                        text("UPDATE notifications SET sent_at = :now WHERE id = :id"),
                        {"now": now, "id": notif_id},
                    )
                    log.info("notification_in_app_sent", notification_id=notif_id)

                elif channel == "email":
                    to_email = notif["user_email"]
                    if not to_email:
                        log.warning("notification_no_email", notification_id=notif_id)
                        continue

                    html = _render_email(
                        recipient_name=notif["user_name"] or to_email,
                        subject=notif["subject"] or "Notification",
                        body=notif["body"],
                    )
                    _smtp_send(
                        to_email=to_email,
                        subject=notif["subject"] or "Sensory Platform Notification",
                        html=html,
                        settings=settings,
                    )
                    await db.execute(
                        text("UPDATE notifications SET sent_at = :now WHERE id = :id"),
                        {"now": now, "id": notif_id},
                    )
                    log.info("notification_email_sent", notification_id=notif_id, to=to_email)

            except Exception as exc:
                log.error(
                    "notification_send_failed",
                    notification_id=notif_id,
                    channel=channel,
                    error=str(exc)[:300],
                )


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


def _render_email(recipient_name: str, subject: str, body: str) -> str:
    return f"""<!DOCTYPE html>
<html lang="en">
<body style="margin:0;padding:0;background:#f8fafc;font-family:Arial,Helvetica,sans-serif;">
<table width="100%" cellpadding="0" cellspacing="0" style="padding:40px 0;">
  <tr><td align="center">
    <table width="560" cellpadding="0" cellspacing="0"
           style="background:#ffffff;border-radius:12px;overflow:hidden;
                  box-shadow:0 2px 12px rgba(0,0,0,0.08);">
      <tr>
        <td style="background:#2563eb;padding:24px 36px;">
          <p style="margin:0;font-size:0.7rem;font-weight:700;letter-spacing:0.1em;
                    text-transform:uppercase;color:#bfdbfe;">
            Sensory Research Platform
          </p>
          <h1 style="margin:6px 0 0;font-size:1.25rem;color:#ffffff;">{subject}</h1>
        </td>
      </tr>
      <tr>
        <td style="padding:32px 36px;">
          <p style="margin:0 0 12px;font-size:0.95rem;color:#374151;">
            Dear <strong>{recipient_name}</strong>,
          </p>
          <p style="margin:0 0 24px;font-size:0.95rem;color:#374151;line-height:1.65;
                    white-space:pre-wrap;">{body}</p>
        </td>
      </tr>
      <tr>
        <td style="background:#f9fafb;border-top:1px solid #e5e7eb;padding:16px 36px;">
          <p style="margin:0;font-size:0.72rem;color:#9ca3af;">
            Sensory Research Platform &middot; This notification was sent to {recipient_name}.
          </p>
        </td>
      </tr>
    </table>
  </td></tr>
</table>
</body>
</html>"""
