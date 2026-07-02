"""RQ job: process bulk panelist CSV import row-by-row."""
import asyncio
import csv
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID, uuid4

from sqlalchemy import text

from api.core.db import system_session
from api.core.logging import configure_logging, get_logger

IMPORT_DIR = Path(os.environ.get("IMPORT_DIR", "/tmp/sensory-imports"))

_KNOWN_COLUMNS = {"external_id", "display_name", "email", "phone"}

# Excel on Traditional Chinese Windows exports "CSV" as Big5/ANSI by default,
# not UTF-8, so decode with a fallback rather than failing the whole job.
_CSV_ENCODINGS = ("utf-8-sig", "cp950")


def _read_csv_rows(file_path: Path) -> list[dict]:
    last_error: UnicodeDecodeError | None = None
    for encoding in _CSV_ENCODINGS:
        try:
            with open(file_path, encoding=encoding, newline="") as f:
                reader = csv.DictReader(f)
                if not reader.fieldnames or "external_id" not in reader.fieldnames:
                    raise ValueError("CSV must have an 'external_id' column header")
                return list(reader)
        except UnicodeDecodeError as exc:
            last_error = exc
            continue
    raise ValueError(f"Could not decode CSV as UTF-8 or Big5: {last_error}")


def run_import(job_id: str) -> None:
    configure_logging()
    asyncio.run(_run_import_async(UUID(job_id)))


async def _run_import_async(job_id: UUID) -> None:
    log = get_logger("panelists.import")
    log.info("import_started", job_id=str(job_id))

    async with system_session() as db:
        row = await db.execute(
            text("SELECT * FROM panelist_import_jobs WHERE id = :id"),
            {"id": str(job_id)},
        )
        job = row.mappings().first()
        if not job:
            log.error("import_job_not_found", job_id=str(job_id))
            return

        await db.execute(
            text("UPDATE panelist_import_jobs SET status='running' WHERE id=:id"),
            {"id": str(job_id)},
        )

        file_path = Path(job["file_path"]) if job["file_path"] else None

        try:
            if not file_path or not file_path.exists():
                raise FileNotFoundError("CSV upload file not found")

            csv_rows = _read_csv_rows(file_path)

            org_id = str(job["organization_id"])
            total = len(csv_rows)
            imported = 0
            failed = 0
            errors: list[dict] = []
            now = datetime.now(timezone.utc)

            for i, row_dict in enumerate(csv_rows, start=2):
                external_id = (row_dict.get("external_id") or "").strip()
                if not external_id:
                    errors.append({"row": i, "field": "external_id", "message": "Required field is empty"})
                    failed += 1
                    continue

                display_name = (row_dict.get("display_name") or "").strip() or None
                email = (row_dict.get("email") or "").strip() or None
                phone = (row_dict.get("phone") or "").strip() or None

                contact: dict = {}
                if email:
                    contact["email"] = email
                if phone:
                    contact["phone"] = phone

                demographics = {
                    k: v.strip()
                    for k, v in row_dict.items()
                    if k not in _KNOWN_COLUMNS and k and v and v.strip()
                }

                try:
                    existing = await db.execute(
                        text(
                            "SELECT id FROM panelists "
                            "WHERE organization_id = :org AND external_id = :ext AND deleted_at IS NULL"
                        ),
                        {"org": org_id, "ext": external_id},
                    )
                    existing_row = existing.mappings().first()

                    if existing_row:
                        await db.execute(
                            text(
                                "UPDATE panelists SET "
                                "display_name = COALESCE(:dn, display_name), "
                                "contact = contact || CAST(:contact AS JSONB), "
                                "demographics = demographics || CAST(:demo AS JSONB), "
                                "updated_at = :now "
                                "WHERE id = :id"
                            ),
                            {
                                "dn": display_name,
                                "contact": json.dumps(contact),
                                "demo": json.dumps(demographics),
                                "now": now,
                                "id": str(existing_row["id"]),
                            },
                        )
                    else:
                        await db.execute(
                            text(
                                "INSERT INTO panelists "
                                "(id, organization_id, external_id, display_name, "
                                " contact, demographics, is_active, created_at, updated_at) "
                                "VALUES (:id, :org, :ext, :dn, CAST(:contact AS JSONB), CAST(:demo AS JSONB), TRUE, :now, :now)"
                            ),
                            {
                                "id": str(uuid4()),
                                "org": org_id,
                                "ext": external_id,
                                "dn": display_name,
                                "contact": json.dumps(contact),
                                "demo": json.dumps(demographics),
                                "now": now,
                            },
                        )
                    imported += 1

                except Exception as exc:
                    log.warning("import_row_error", row=i, error=str(exc))
                    errors.append({"row": i, "field": None, "message": str(exc)})
                    failed += 1

            await db.execute(
                text(
                    "UPDATE panelist_import_jobs SET "
                    "status='completed', total_rows=:total, imported_rows=:imp, "
                    "failed_rows=:fail, errors=CAST(:errs AS JSONB), completed_at=:now "
                    "WHERE id=:id"
                ),
                {
                    "total": total,
                    "imp": imported,
                    "fail": failed,
                    "errs": json.dumps(errors),
                    "now": datetime.now(timezone.utc),
                    "id": str(job_id),
                },
            )
            log.info("import_completed", job_id=str(job_id), imported=imported, failed=failed)

        except Exception as exc:
            log.exception("import_job_failed", job_id=str(job_id))
            await db.execute(
                text(
                    "UPDATE panelist_import_jobs SET status='failed', "
                    "errors=CAST(:e AS JSONB) WHERE id=:id"
                ),
                {"e": json.dumps([{"row": 0, "field": None, "message": str(exc)}]), "id": str(job_id)},
            )

        finally:
            if file_path:
                try:
                    file_path.unlink(missing_ok=True)
                except Exception:
                    pass
