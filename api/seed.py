"""Seed script: create one organization, admin user, and test fixtures.

Idempotent — safe to run multiple times. Each entity is checked before insert.

Run inside the api container:
  docker compose exec api python -m api.seed

Test fixtures created:
  admin email : admin@example.com / admin1234
  Product A   : id = aaaa...0001   (sample id = bbbb...0001)
  Product B   : id = aaaa...0002   (sample id = bbbb...0002)
  Panelist 1  : id = cccc...0001   (external_id = P001)
  Panelist 2  : id = cccc...0002   (external_id = P002)
"""
import asyncio
from datetime import datetime, timezone
from uuid import UUID, uuid4

from sqlalchemy import text

from api.core.db import system_session
from api.core.logging import configure_logging, get_logger
from api.core.security import hash_password

# Fixed IDs — predictable across restarts
_PRODUCT_A  = UUID("aaaaaaaa-0000-0000-0000-000000000001")
_PRODUCT_B  = UUID("aaaaaaaa-0000-0000-0000-000000000002")
_PRODUCT_C  = UUID("aaaaaaaa-0000-0000-0000-000000000003")
_SAMPLE_A   = UUID("bbbbbbbb-0000-0000-0000-000000000001")
_SAMPLE_B   = UUID("bbbbbbbb-0000-0000-0000-000000000002")
_SAMPLE_C   = UUID("bbbbbbbb-0000-0000-0000-000000000003")
_PANELIST_1 = UUID("cccccccc-0000-0000-0000-000000000001")
_PANELIST_2 = UUID("cccccccc-0000-0000-0000-000000000002")


async def seed() -> None:
    configure_logging()
    log = get_logger("seed")
    now = datetime.now(timezone.utc)

    async with system_session() as session:

        # ── 1. Org + admin user ────────────────────────────────────────────

        existing = await session.execute(
            text(
                "SELECT u.id, om.organization_id "
                "FROM users u "
                "LEFT JOIN organization_members om ON om.user_id = u.id "
                "WHERE u.email = :e"
            ),
            {"e": "admin@example.com"},
        )
        row = existing.mappings().first()

        if row:
            org_id: UUID = row["organization_id"]
            log.info("seed_skip_admin", reason="already exists", org_id=str(org_id))
        else:
            org_id = uuid4()
            user_id = uuid4()
            await session.execute(
                text("INSERT INTO organizations (id, name, slug, created_at) VALUES (:id, :name, :slug, :now)"),
                {"id": str(org_id), "name": "Acme Sensory Lab", "slug": "acme", "now": now},
            )
            await session.execute(
                text(
                    "INSERT INTO users "
                    "(id, email, hashed_password, full_name, role, locale, is_active, created_at, updated_at) "
                    "VALUES (:id, :email, :pw, :name, :role, :locale, true, :now, :now)"
                ),
                {
                    "id": str(user_id),
                    "email": "admin@example.com",
                    "pw": hash_password("admin1234"),
                    "name": "Admin User",
                    "role": "admin",
                    "locale": "en-US",
                    "now": now,
                },
            )
            await session.execute(
                text("INSERT INTO organization_members (organization_id, user_id, role, joined_at) VALUES (:o, :u, 'admin', :now)"),
                {"o": str(org_id), "u": str(user_id), "now": now},
            )
            log.info("seed_admin_created", org_id=str(org_id), email="admin@example.com")

        # ── 2. Products ────────────────────────────────────────────────────

        for pid, name in [(_PRODUCT_A, "Product A"), (_PRODUCT_B, "Product B"), (_PRODUCT_C, "Product C")]:
            exists = (await session.execute(text("SELECT 1 FROM products WHERE id = :id"), {"id": str(pid)})).first()
            if not exists:
                await session.execute(
                    text("INSERT INTO products (id, organization_id, name, created_at) VALUES (:id, :org, :name, :now)"),
                    {"id": str(pid), "org": str(org_id), "name": name, "now": now},
                )
                log.info("seed_product_created", id=str(pid), name=name)

        # ── 3. Samples ─────────────────────────────────────────────────────

        for sid, pid, lot in [(_SAMPLE_A, _PRODUCT_A, "LOT-A"), (_SAMPLE_B, _PRODUCT_B, "LOT-B"), (_SAMPLE_C, _PRODUCT_C, "LOT-C")]:
            exists = (await session.execute(text("SELECT 1 FROM samples WHERE id = :id"), {"id": str(sid)})).first()
            if not exists:
                await session.execute(
                    text("INSERT INTO samples (id, product_id, lot_code, created_at) VALUES (:id, :pid, :lot, :now)"),
                    {"id": str(sid), "pid": str(pid), "lot": lot, "now": now},
                )
                log.info("seed_sample_created", id=str(sid), lot=lot)

        # ── 4. Panelists ───────────────────────────────────────────────────

        for pan_id, ext_id, display in [(_PANELIST_1, "P001", "Panelist 1"), (_PANELIST_2, "P002", "Panelist 2")]:
            exists = (await session.execute(text("SELECT 1 FROM panelists WHERE id = :id"), {"id": str(pan_id)})).first()
            if not exists:
                await session.execute(
                    text(
                        "INSERT INTO panelists (id, organization_id, external_id, display_name, is_active, created_at, updated_at) "
                        "VALUES (:id, :org, :ext, :display, true, :now, :now)"
                    ),
                    {"id": str(pan_id), "org": str(org_id), "ext": ext_id, "display": display, "now": now},
                )
                log.info("seed_panelist_created", id=str(pan_id), external_id=ext_id)

    log.info(
        "seed_complete",
        product_a=str(_PRODUCT_A),
        product_b=str(_PRODUCT_B),
        product_c=str(_PRODUCT_C),
        sample_a=str(_SAMPLE_A),
        sample_b=str(_SAMPLE_B),
        sample_c=str(_SAMPLE_C),
        panelist_1=str(_PANELIST_1),
        panelist_2=str(_PANELIST_2),
    )
    print("\n── Test Fixture IDs ─────────────────────────────────────")
    print(f"  Sample A  (Product A / LOT-A) : {_SAMPLE_A}")
    print(f"  Sample B  (Product B / LOT-B) : {_SAMPLE_B}")
    print(f"  Sample C  (Product C / LOT-C) : {_SAMPLE_C}")
    print(f"  Panelist 1 (P001)             : {_PANELIST_1}")
    print(f"  Panelist 2 (P002)             : {_PANELIST_2}")
    print("─────────────────────────────────────────────────────────\n")


if __name__ == "__main__":
    asyncio.run(seed())
