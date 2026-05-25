"""Notifications API — in-app feed for researcher users."""
from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy import text

from api.core.db import system_session
from api.core.deps import AuthContext, require_role
from api.core.errors import Forbidden, NotFound

from .schemas import NotificationCreate, NotificationPublic

router = APIRouter(prefix="/notifications", tags=["Notifications"])


@router.get("", response_model=list[NotificationPublic])
async def list_notifications(
    unread_only: bool = Query(default=False),
    limit: int = Query(default=50, le=200),
    auth: AuthContext = Depends(require_role("researcher", "viewer", "admin")),
) -> list[NotificationPublic]:
    """Return recent notifications for the current user."""
    async with system_session() as db:
        clauses = ["user_id = :uid"]
        bind: dict = {"uid": str(auth.user_id), "lim": limit}

        if unread_only:
            clauses.append("read_at IS NULL")

        where = " AND ".join(clauses)
        rows = await db.execute(
            text(
                f"SELECT id, channel, subject, body, related_type, related_id, "
                f"       scheduled_for, sent_at, read_at "
                f"FROM notifications "
                f"WHERE {where} "
                f"ORDER BY scheduled_for DESC "
                f"LIMIT :lim"
            ),
            bind,
        )
        return [NotificationPublic(**dict(r)) for r in rows.mappings()]


@router.patch("/{notification_id}/read", response_model=NotificationPublic)
async def mark_read(
    notification_id: UUID,
    auth: AuthContext = Depends(require_role("researcher", "viewer", "admin")),
) -> NotificationPublic:
    """Mark a notification as read."""
    async with system_session() as db:
        # Verify ownership
        row = await db.execute(
            text(
                "SELECT id, user_id FROM notifications WHERE id = :id"
            ),
            {"id": str(notification_id)},
        )
        notif = row.mappings().first()
        if not notif:
            raise NotFound("Notification", str(notification_id))
        if str(notif["user_id"]) != str(auth.user_id):
            raise Forbidden("Not your notification")

        now = datetime.now(timezone.utc)
        await db.execute(
            text("UPDATE notifications SET read_at = :now WHERE id = :id"),
            {"now": now, "id": str(notification_id)},
        )

        updated = await db.execute(
            text(
                "SELECT id, channel, subject, body, related_type, related_id, "
                "       scheduled_for, sent_at, read_at "
                "FROM notifications WHERE id = :id"
            ),
            {"id": str(notification_id)},
        )
        return NotificationPublic(**dict(updated.mappings().first()))


@router.post("", response_model=NotificationPublic, status_code=201)
async def create_notification(
    payload: NotificationCreate,
    auth: AuthContext = Depends(require_role("researcher", "admin")),
) -> NotificationPublic:
    """Create a notification (for testing or manual system alerts)."""
    import json
    from uuid import uuid4

    if not payload.user_id and not payload.panelist_id:
        from api.core.errors import Validation
        raise Validation(errors=[{"path": "user_id", "code": "required", "message": "user_id or panelist_id is required"}])

    now = datetime.now(timezone.utc)
    notif_id = uuid4()

    # in_app notifications are immediately "sent"
    sent_at = now if payload.channel == "in_app" else None

    async with system_session() as db:
        await db.execute(
            text(
                "INSERT INTO notifications "
                "(id, user_id, panelist_id, channel, subject, body, "
                " related_type, related_id, scheduled_for, sent_at, delivery_meta) "
                "VALUES (:id, :uid, :pid, :ch, :sub, :body, "
                "        :rtype, :rid, :now, :sent_at, CAST(:meta AS JSONB))"
            ),
            {
                "id": str(notif_id),
                "uid": str(payload.user_id) if payload.user_id else None,
                "pid": str(payload.panelist_id) if payload.panelist_id else None,
                "ch": payload.channel,
                "sub": payload.subject,
                "body": payload.body,
                "rtype": payload.related_type,
                "rid": str(payload.related_id) if payload.related_id else None,
                "now": now,
                "sent_at": sent_at,
                "meta": json.dumps(payload.delivery_meta),
            },
        )
        row = await db.execute(
            text(
                "SELECT id, channel, subject, body, related_type, related_id, "
                "       scheduled_for, sent_at, read_at "
                "FROM notifications WHERE id = :id"
            ),
            {"id": str(notif_id)},
        )
        return NotificationPublic(**dict(row.mappings().first()))
