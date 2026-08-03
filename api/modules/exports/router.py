"""Exports API."""
import os
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID, uuid4

import httpx
from fastapi import APIRouter, Depends
from fastapi.responses import FileResponse, StreamingResponse
from sqlalchemy import select

from api.core.config import get_settings
from api.core.db import tenant_session
from api.core.deps import AuthContext, require_role
from api.core.errors import NotFound, Validation

from .jobs import EXPORT_DIR
from .models import Export
from .schemas import ExportPublic, ExportRequest

router = APIRouter(prefix="/exports", tags=["Exports"])

ALLOWED_RESOURCE_TYPES = {"deployment", "study_version", "analysis"}

_RESOURCE_EXPORT_TYPES: dict[str, set[str]] = {
    "deployment": {"csv", "xlsx"},
    "study_version": {"csv", "xlsx", "pdf", "docx"},
    "analysis": {"pdf", "docx", "pptx"},
}

_EXTENSION: dict[str, str] = {
    "csv": ".csv", "xlsx": ".xlsx", "pdf": ".pdf", "docx": ".docx", "pptx": ".pptx",
}
_MEDIA_TYPE: dict[str, str] = {
    "csv": "text/csv",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
}


@router.get("", response_model=list[ExportPublic])
async def list_exports(
    resource_id: UUID | None = None,
    auth: AuthContext = Depends(require_role("researcher", "viewer", "panel_manager")),
) -> list[ExportPublic]:
    async with tenant_session(org_id=auth.org_id, user_id=auth.user_id, role=auth.role) as session:
        stmt = select(Export).where(Export.organization_id == auth.org_id)
        if resource_id:
            stmt = stmt.where(Export.resource_id == resource_id)
        result = await session.execute(stmt.order_by(Export.created_at.desc()))
        exports = result.scalars().all()
        return [ExportPublic.model_validate(e, from_attributes=True) for e in exports]


@router.post("", response_model=ExportPublic, status_code=202)
async def create_export(
    payload: ExportRequest,
    auth: AuthContext = Depends(require_role("researcher", "panel_manager")),
) -> ExportPublic:
    if payload.resource_type not in ALLOWED_RESOURCE_TYPES:
        raise Validation(errors=[{"path": "resource_type", "code": "invalid", "message": f"'{payload.resource_type}' is not supported"}])
    allowed_types = _RESOURCE_EXPORT_TYPES.get(payload.resource_type, set())
    effective_type = payload.export_type or next(iter(allowed_types), "csv")
    if effective_type not in allowed_types:
        raise Validation(errors=[{"path": "export_type", "code": "invalid", "message": f"'{effective_type}' is not valid for resource_type '{payload.resource_type}'"}])

    export = Export(
        id=uuid4(),
        organization_id=auth.org_id,
        resource_type=payload.resource_type,
        resource_id=payload.resource_id,
        export_type=effective_type,
        options=payload.options,
        status="queued",
        created_by=auth.user_id,
        created_at=datetime.now(timezone.utc),
    )

    async with tenant_session(org_id=auth.org_id, user_id=auth.user_id, role=auth.role) as session:
        session.add(export)

    # Enqueue RQ job
    import redis as sync_redis
    from rq import Queue
    from .jobs import run_export

    r = sync_redis.from_url(get_settings().redis_url)
    q = Queue("exports", connection=r)
    q.enqueue(run_export, str(export.id), job_timeout=120)

    return ExportPublic.model_validate(export, from_attributes=True)


@router.get("/{export_id}", response_model=ExportPublic)
async def get_export(
    export_id: UUID,
    auth: AuthContext = Depends(require_role("researcher", "viewer", "panel_manager")),
) -> ExportPublic:
    async with tenant_session(org_id=auth.org_id, user_id=auth.user_id, role=auth.role) as session:
        export = await session.get(Export, export_id)
        if not export or export.organization_id != auth.org_id:
            raise NotFound("Export", str(export_id))
        return ExportPublic.model_validate(export, from_attributes=True)


@router.get("/{export_id}/download")
async def download_export(
    export_id: UUID,
    auth: AuthContext = Depends(require_role("researcher", "viewer", "panel_manager")),
):
    async with tenant_session(org_id=auth.org_id, user_id=auth.user_id, role=auth.role) as session:
        export = await session.get(Export, export_id)
        if not export or export.organization_id != auth.org_id:
            raise NotFound("Export", str(export_id))
        if export.status != "completed":
            raise Validation(errors=[{"path": "status", "code": "not_ready", "message": f"Export is {export.status}"}])

    # Presigned URL stored in DB — proxy content through API (MinIO is not publicly reachable)
    if export.download_url and export.download_url.startswith("http"):
        ext = _EXTENSION.get(export.export_type, ".bin")
        media = _MEDIA_TYPE.get(export.export_type, "application/octet-stream")
        filename = f"export_{export_id}{ext}"

        async def _stream():
            async with httpx.AsyncClient() as client:
                async with client.stream("GET", export.download_url) as resp:
                    resp.raise_for_status()
                    async for chunk in resp.aiter_bytes(65536):
                        yield chunk

        return StreamingResponse(
            _stream(),
            media_type=media,
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    ext = _EXTENSION.get(export.export_type, ".csv")
    media = _MEDIA_TYPE.get(export.export_type, "text/csv")
    file_path = EXPORT_DIR / f"{export_id}{ext}"
    if not file_path.exists():
        raise NotFound("Export file", str(export_id))

    return FileResponse(
        path=str(file_path),
        filename=f"export_{export_id}{ext}",
        media_type=media,
    )
