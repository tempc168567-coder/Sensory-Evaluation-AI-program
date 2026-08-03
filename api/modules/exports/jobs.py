"""RQ job: export deployment responses as CSV.

Queries v_responses_flat, writes CSV to /tmp, then serves via signed API URL.
(MinIO integration can be added in Sprint 2; for Sprint 1 we store locally
and serve through the API's /exports/{id}/download endpoint.)
"""
import asyncio
import csv
import os
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from uuid import UUID

from sqlalchemy import text

from api.core.db import system_session
from api.core.logging import configure_logging, get_logger
from api.core.storage import upload_and_sign

EXPORT_DIR = Path(os.environ.get("EXPORT_DIR", "/tmp/sensory-exports"))


def run_export(export_id: str) -> None:
    configure_logging()
    asyncio.run(_run_export_async(UUID(export_id)))


async def _run_export_async(export_id: UUID) -> None:
    log = get_logger("exports.job")
    log.info("export_started", export_id=str(export_id))

    EXPORT_DIR.mkdir(parents=True, exist_ok=True)

    async with system_session() as db:
        row = await db.execute(
            text("SELECT * FROM exports WHERE id = :id"),
            {"id": str(export_id)},
        )
        export = row.mappings().first()
        if not export:
            log.error("export_not_found", export_id=str(export_id))
            return

        await db.execute(
            text("UPDATE exports SET status='running' WHERE id=:id"),
            {"id": str(export_id)},
        )

        try:
            org_id = export["organization_id"]
            rtype, etype = export["resource_type"], export["export_type"]
            if rtype == "deployment" and etype == "xlsx":
                file_path = await _export_deployment_xlsx(export["resource_id"], export_id, db)
            elif rtype == "deployment":
                file_path = await _export_deployment_csv(export["resource_id"], export_id, db)
            elif rtype == "analysis" and etype == "pptx":
                file_path = await _export_analysis_pptx(export["resource_id"], export_id, db)
            elif rtype == "analysis" and etype == "pdf":
                file_path = await _export_analysis_pdf(export["resource_id"], export_id, db, org_id)
            elif rtype == "analysis" and etype == "docx":
                file_path = await _export_analysis_docx(export["resource_id"], export_id, db)
            elif rtype == "study_version" and etype == "pdf":
                file_path = await _export_study_version_pdf(export["resource_id"], export_id, db, org_id)
            elif rtype == "study_version" and etype == "docx":
                file_path = await _export_study_version_docx(export["resource_id"], export_id, db)
            elif rtype == "study_version" and etype == "csv":
                file_path = await _export_study_version_csv(export["resource_id"], export_id, db)
            elif rtype == "study_version" and etype == "xlsx":
                file_path = await _export_study_version_xlsx(export["resource_id"], export_id, db)
            else:
                raise ValueError(f"Unsupported combination: resource_type='{rtype}' export_type='{etype}'")

            # Try MinIO upload; fall back to local-file serving if unavailable.
            object_key = f"exports/{export_id}{file_path.suffix}"
            presigned = upload_and_sign(file_path, object_key)
            if presigned:
                download_url = presigned
                file_path.unlink(missing_ok=True)
            else:
                download_url = f"/api/v1/exports/{export_id}/download"

            expires_at = datetime.now(timezone.utc) + timedelta(hours=24)

            await db.execute(
                text(
                    "UPDATE exports SET status='completed', download_url=:url, "
                    "expires_at=:exp, completed_at=:now WHERE id=:id"
                ),
                {
                    "url": download_url,
                    "exp": expires_at,
                    "now": datetime.now(timezone.utc),
                    "id": str(export_id),
                },
            )
            log.info("export_completed", export_id=str(export_id), path=str(file_path))
        except Exception as exc:
            log.exception("export_failed", export_id=str(export_id))
            await db.execute(
                text("UPDATE exports SET status='failed', error_detail=:e WHERE id=:id"),
                {"e": str(exc), "id": str(export_id)},
            )


async def _fetch_org_template(org_id, db) -> dict | None:
    """Return the default report template for an org, or None."""
    row = await db.execute(
        text(
            "SELECT name, css_override, header_html FROM report_templates "
            "WHERE organization_id=:org AND is_default=true LIMIT 1"
        ),
        {"org": str(org_id)},
    )
    t = row.mappings().first()
    return dict(t) if t else None


async def _export_analysis_pdf(
    analysis_id: UUID,
    export_id: UUID,
    db,
    org_id=None,
) -> Path:
    from .report import html_to_pdf, render_analysis_html

    # Fetch analysis + study metadata
    row = await db.execute(
        text(
            "SELECT a.method, a.parameters, a.result, a.created_at, "
            "s.title AS study_title, s.code AS study_code, "
            "d.name AS deployment_name "
            "FROM analyses a "
            "JOIN study_versions sv ON sv.id = a.study_version_id "
            "JOIN studies s ON s.id = sv.study_id "
            "LEFT JOIN deployments d ON d.id = a.deployment_id "
            "WHERE a.id = :id"
        ),
        {"id": str(analysis_id)},
    )
    analysis = row.mappings().first()
    if not analysis:
        raise ValueError(f"Analysis {analysis_id} not found")

    import json as _json
    result_data = analysis["result"]
    if isinstance(result_data, str):
        result_data = _json.loads(result_data)
    params_data = analysis["parameters"]
    if isinstance(params_data, str):
        params_data = _json.loads(params_data)

    org_template = await _fetch_org_template(org_id, db) if org_id else None

    analysis_dict = {
        "method": analysis["method"],
        "parameters": params_data or {},
        "result": result_data or {},
        "created_at": analysis["created_at"].isoformat() if analysis["created_at"] else "",
    }
    html = render_analysis_html(
        analysis_dict,
        study_title=analysis["study_title"] or "",
        study_code=analysis["study_code"] or "",
        deployment_name=analysis["deployment_name"] or "",
        org_template=org_template,
    )
    pdf_bytes = html_to_pdf(html)

    out_path = EXPORT_DIR / f"{export_id}.pdf"
    out_path.write_bytes(pdf_bytes)
    return out_path


async def _export_study_version_pdf(
    study_version_id: UUID,
    export_id: UUID,
    db,
    org_id=None,
) -> Path:
    import json as _json
    from datetime import datetime, timezone as _tz

    from .report import html_to_pdf, render_study_report_html

    sv_row = await db.execute(
        text(
            "SELECT sv.version_no, s.title, s.code, s.method "
            "FROM study_versions sv "
            "JOIN studies s ON s.id = sv.study_id "
            "WHERE sv.id = :id"
        ),
        {"id": str(study_version_id)},
    )
    sv = sv_row.mappings().first()
    if not sv:
        raise ValueError(f"StudyVersion {study_version_id} not found")

    q_rows = await db.execute(
        text(
            "SELECT code, prompt, type, order_no, per_sample "
            "FROM questions WHERE study_version_id = :id ORDER BY order_no"
        ),
        {"id": str(study_version_id)},
    )
    questions = [dict(r) for r in q_rows.mappings().all()]

    s_rows = await db.execute(
        text(
            "SELECT internal_code, default_blind_code "
            "FROM study_samples WHERE study_version_id = :id ORDER BY internal_code"
        ),
        {"id": str(study_version_id)},
    )
    samples = [dict(r) for r in s_rows.mappings().all()]

    a_rows = await db.execute(
        text(
            "SELECT method, parameters, result, created_at "
            "FROM analyses "
            "WHERE study_version_id = :id AND status = 'completed' "
            "ORDER BY created_at"
        ),
        {"id": str(study_version_id)},
    )
    analyses = []
    for row in a_rows.mappings().all():
        result_data = row["result"]
        if isinstance(result_data, str):
            result_data = _json.loads(result_data)
        params_data = row["parameters"]
        if isinstance(params_data, str):
            params_data = _json.loads(params_data)
        analyses.append({
            "method": row["method"],
            "parameters": params_data or {},
            "result": result_data or {},
            "created_at": row["created_at"].isoformat() if row["created_at"] else "",
        })

    org_template = await _fetch_org_template(org_id, db) if org_id else None

    html = render_study_report_html(
        study_title=sv["title"] or "",
        study_code=sv["code"] or "",
        study_method=sv["method"] or "",
        version_no=sv["version_no"],
        generated_at=datetime.now(_tz.utc).isoformat(),
        questions=questions,
        samples=samples,
        analyses=analyses,
        org_template=org_template,
    )
    pdf_bytes = html_to_pdf(html)

    out_path = EXPORT_DIR / f"{export_id}.pdf"
    out_path.write_bytes(pdf_bytes)
    return out_path


async def _export_analysis_docx(
    analysis_id: UUID,
    export_id: UUID,
    db,
) -> Path:
    import json as _json
    from .docx_report import render_analysis_docx

    row = await db.execute(
        text(
            "SELECT a.method, a.parameters, a.result, a.created_at, "
            "s.title AS study_title, s.code AS study_code, "
            "d.name AS deployment_name "
            "FROM analyses a "
            "JOIN study_versions sv ON sv.id = a.study_version_id "
            "JOIN studies s ON s.id = sv.study_id "
            "LEFT JOIN deployments d ON d.id = a.deployment_id "
            "WHERE a.id = :id"
        ),
        {"id": str(analysis_id)},
    )
    analysis = row.mappings().first()
    if not analysis:
        raise ValueError(f"Analysis {analysis_id} not found")

    result_data = analysis["result"]
    if isinstance(result_data, str):
        result_data = _json.loads(result_data)
    params_data = analysis["parameters"]
    if isinstance(params_data, str):
        params_data = _json.loads(params_data)

    docx_bytes = render_analysis_docx(
        {"method": analysis["method"], "parameters": params_data or {},
         "result": result_data or {},
         "created_at": analysis["created_at"].isoformat() if analysis["created_at"] else ""},
        study_title=analysis["study_title"] or "",
        study_code=analysis["study_code"] or "",
        deployment_name=analysis["deployment_name"] or "",
    )
    out_path = EXPORT_DIR / f"{export_id}.docx"
    out_path.write_bytes(docx_bytes)
    return out_path


async def _export_study_version_docx(
    study_version_id: UUID,
    export_id: UUID,
    db,
) -> Path:
    import json as _json
    from datetime import datetime, timezone as _tz
    from .docx_report import render_study_report_docx

    sv_row = await db.execute(
        text(
            "SELECT sv.version_no, s.title, s.code, s.method "
            "FROM study_versions sv "
            "JOIN studies s ON s.id = sv.study_id "
            "WHERE sv.id = :id"
        ),
        {"id": str(study_version_id)},
    )
    sv = sv_row.mappings().first()
    if not sv:
        raise ValueError(f"StudyVersion {study_version_id} not found")

    q_rows = await db.execute(
        text("SELECT code, prompt, type, order_no, per_sample "
             "FROM questions WHERE study_version_id = :id ORDER BY order_no"),
        {"id": str(study_version_id)},
    )
    questions = [dict(r) for r in q_rows.mappings().all()]

    s_rows = await db.execute(
        text("SELECT internal_code, default_blind_code "
             "FROM study_samples WHERE study_version_id = :id ORDER BY internal_code"),
        {"id": str(study_version_id)},
    )
    samples = [dict(r) for r in s_rows.mappings().all()]

    a_rows = await db.execute(
        text("SELECT method, parameters, result, created_at "
             "FROM analyses "
             "WHERE study_version_id = :id AND status = 'completed' "
             "ORDER BY created_at"),
        {"id": str(study_version_id)},
    )
    analyses = []
    for row in a_rows.mappings().all():
        result_data = row["result"]
        if isinstance(result_data, str):
            result_data = _json.loads(result_data)
        params_data = row["parameters"]
        if isinstance(params_data, str):
            params_data = _json.loads(params_data)
        analyses.append({
            "method": row["method"], "status": "completed",
            "parameters": params_data or {}, "result": result_data or {},
            "created_at": row["created_at"].isoformat() if row["created_at"] else "",
        })

    docx_bytes = render_study_report_docx(
        study_title=sv["title"] or "",
        study_code=sv["code"] or "",
        study_method=sv["method"] or "",
        version_no=sv["version_no"],
        generated_at=datetime.now(_tz.utc).isoformat(),
        questions=questions,
        samples=samples,
        analyses=analyses,
    )
    out_path = EXPORT_DIR / f"{export_id}.docx"
    out_path.write_bytes(docx_bytes)
    return out_path


async def _export_study_version_csv(
    study_version_id: UUID,
    export_id: UUID,
    db,
) -> Path:
    rows = await db.execute(
        text(
            "SELECT * FROM v_responses_flat "
            "WHERE study_version_id = :svid "
            "ORDER BY deployment_id, session_id, question_code, serving_position"
        ),
        {"svid": str(study_version_id)},
    )
    data = rows.mappings().all()

    out_path = EXPORT_DIR / f"{export_id}.csv"
    if not data:
        out_path.write_text("no data\n")
        return out_path

    fieldnames = list(data[0].keys())
    with open(out_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in data:
            writer.writerow({k: (str(v) if v is not None else "") for k, v in row.items()})

    return out_path


async def _export_deployment_csv(
    deployment_id: UUID,
    export_id: UUID,
    db,
) -> Path:
    rows = await db.execute(
        text(
            "SELECT * FROM v_responses_flat WHERE deployment_id = :dep ORDER BY session_id, question_code, serving_position"
        ),
        {"dep": str(deployment_id)},
    )
    data = rows.mappings().all()

    out_path = EXPORT_DIR / f"{export_id}.csv"
    if not data:
        out_path.write_text("no data\n")
        return out_path

    fieldnames = list(data[0].keys())
    with open(out_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in data:
            writer.writerow({k: (str(v) if v is not None else "") for k, v in row.items()})

    return out_path


async def _export_deployment_xlsx(
    deployment_id: UUID,
    export_id: UUID,
    db,
) -> Path:
    from .xlsx_export import rows_to_xlsx

    rows = await db.execute(
        text(
            "SELECT * FROM v_responses_flat WHERE deployment_id = :dep ORDER BY session_id, question_code, serving_position"
        ),
        {"dep": str(deployment_id)},
    )
    data = [dict(r) for r in rows.mappings().all()]

    out_path = EXPORT_DIR / f"{export_id}.xlsx"
    out_path.write_bytes(rows_to_xlsx(data))
    return out_path


async def _export_study_version_xlsx(
    study_version_id: UUID,
    export_id: UUID,
    db,
) -> Path:
    from .xlsx_export import rows_to_xlsx

    rows = await db.execute(
        text(
            "SELECT * FROM v_responses_flat "
            "WHERE study_version_id = :svid "
            "ORDER BY deployment_id, session_id, question_code, serving_position"
        ),
        {"svid": str(study_version_id)},
    )
    data = [dict(r) for r in rows.mappings().all()]

    out_path = EXPORT_DIR / f"{export_id}.xlsx"
    out_path.write_bytes(rows_to_xlsx(data))
    return out_path


async def _export_analysis_pptx(
    analysis_id: UUID,
    export_id: UUID,
    db,
) -> Path:
    import json as _json
    from .pptx_report import render_analysis_pptx

    row = await db.execute(
        text(
            "SELECT a.method, a.parameters, a.result, a.created_at, "
            "s.title AS study_title, s.code AS study_code, "
            "d.name AS deployment_name "
            "FROM analyses a "
            "JOIN study_versions sv ON sv.id = a.study_version_id "
            "JOIN studies s ON s.id = sv.study_id "
            "LEFT JOIN deployments d ON d.id = a.deployment_id "
            "WHERE a.id = :id"
        ),
        {"id": str(analysis_id)},
    )
    analysis = row.mappings().first()
    if not analysis:
        raise ValueError(f"Analysis {analysis_id} not found")

    result_data = analysis["result"]
    if isinstance(result_data, str):
        result_data = _json.loads(result_data)
    params_data = analysis["parameters"]
    if isinstance(params_data, str):
        params_data = _json.loads(params_data)

    pptx_bytes = render_analysis_pptx(
        {"method": analysis["method"], "parameters": params_data or {},
         "result": result_data or {},
         "created_at": analysis["created_at"].isoformat() if analysis["created_at"] else ""},
        study_title=analysis["study_title"] or "",
        study_code=analysis["study_code"] or "",
        deployment_name=analysis["deployment_name"] or "",
    )
    out_path = EXPORT_DIR / f"{export_id}.pptx"
    out_path.write_bytes(pptx_bytes)
    return out_path
