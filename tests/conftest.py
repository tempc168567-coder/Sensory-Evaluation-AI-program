"""
pytest configuration for the Sensory Platform test suite.

Prerequisites — run once before testing:
    make test-db-setup   # creates sensory_test DB and runs alembic migrations

Override the test DB URL:
    TEST_DATABASE_URL=postgresql+asyncpg://... pytest
"""
import os

# ── Override env vars BEFORE any 'api' module is imported ─────────────────────
# api.core.db creates the SQLAlchemy engine at import time, so these must be
# set first so the engine points at the test database.
os.environ.update({
    "DATABASE_URL": os.getenv(
        "TEST_DATABASE_URL",
        "postgresql+asyncpg://sensory:sensory@localhost:5432/sensory_test",
    ),
    "JWT_SECRET": "test-jwt-secret-32-characters-min!!",
    "REDIS_URL": os.getenv("REDIS_URL", "redis://localhost:6379/15"),
    "LOG_FORMAT": "console",
    "LOG_LEVEL": "WARNING",
    "SMTP_HOST": "localhost",
    "SMTP_PORT": "19999",
    "RUNNER_BASE_URL": "http://localhost/run",
})

from api.core.config import get_settings  # noqa: E402
get_settings.cache_clear()

# ── Standard imports (after env override) ─────────────────────────────────────
import pytest  # noqa: E402
from datetime import datetime, timezone  # noqa: E402
from uuid import UUID  # noqa: E402

from httpx import ASGITransport, AsyncClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from api.core.db import SessionFactory  # noqa: E402
from api.core.security import hash_password, issue_access_token  # noqa: E402
from api.main import create_app  # noqa: E402

# ── Fixed test IDs — deterministic across runs ────────────────────────────────

ORG_ID     = UUID("a0000000-0000-0000-0000-000000000001")
USER_ID    = UUID("a0000000-0000-0000-0000-000000000002")
PRODUCT_A  = UUID("a0000000-0000-0000-0000-000000000003")
PRODUCT_B  = UUID("a0000000-0000-0000-0000-000000000004")
SAMPLE_A   = UUID("a0000000-0000-0000-0000-000000000005")
SAMPLE_B   = UUID("a0000000-0000-0000-0000-000000000006")
PANELIST_1 = UUID("a0000000-0000-0000-0000-000000000007")  # has email
PANELIST_2 = UUID("a0000000-0000-0000-0000-000000000008")  # no email

_TEST_EMAIL = "testadmin@example.com"
_TEST_PW    = "testpassword123"


# ── Session-scoped: one app instance per pytest run ───────────────────────────

@pytest.fixture(scope="session")
def _app():
    return create_app()


@pytest.fixture(scope="session", autouse=True)
async def seed_db():
    """Insert org / user / products / samples / panelists once per test session."""
    now = datetime.now(timezone.utc)

    async with SessionFactory() as db:
        async with db.begin():
            await db.execute(text("SET LOCAL app.role = 'system'"))

            await db.execute(text("""
                INSERT INTO organizations (id, name, slug, created_at)
                VALUES (:id, 'Test Org', 'test-org', :now)
                ON CONFLICT (id) DO NOTHING
            """), {"id": str(ORG_ID), "now": now})

            await db.execute(text("""
                INSERT INTO users
                  (id, email, hashed_password, full_name, role, locale,
                   is_active, created_at, updated_at)
                VALUES (:id, :email, :pw, 'Test Admin', 'admin', 'en-US',
                        true, :now, :now)
                ON CONFLICT (id) DO NOTHING
            """), {
                "id": str(USER_ID), "email": _TEST_EMAIL,
                "pw": hash_password(_TEST_PW), "now": now,
            })

            await db.execute(text("""
                INSERT INTO organization_members (organization_id, user_id, role, joined_at)
                VALUES (:org, :user, 'admin', :now)
                ON CONFLICT DO NOTHING
            """), {"org": str(ORG_ID), "user": str(USER_ID), "now": now})

            for pid, pname in [(PRODUCT_A, "Test Product A"), (PRODUCT_B, "Test Product B")]:
                await db.execute(text("""
                    INSERT INTO products (id, organization_id, name, created_at)
                    VALUES (:id, :org, :name, :now)
                    ON CONFLICT (id) DO NOTHING
                """), {"id": str(pid), "org": str(ORG_ID), "name": pname, "now": now})

            for sid, pid, lot in [
                (SAMPLE_A, PRODUCT_A, "T-LOT-A"),
                (SAMPLE_B, PRODUCT_B, "T-LOT-B"),
            ]:
                await db.execute(text("""
                    INSERT INTO samples (id, product_id, lot_code, created_at)
                    VALUES (:id, :pid, :lot, :now)
                    ON CONFLICT (id) DO NOTHING
                """), {"id": str(sid), "pid": str(pid), "lot": lot, "now": now})

            # Panelist 1 has email; Panelist 2 does not
            for pan_id, ext_id, display, contact_json in [
                (PANELIST_1, "TP001", "Test Panelist 1", '{"email":"p1@test.com"}'),
                (PANELIST_2, "TP002", "Test Panelist 2", "{}"),
            ]:
                await db.execute(text("""
                    INSERT INTO panelists
                      (id, organization_id, external_id, display_name, contact,
                       is_active, created_at, updated_at)
                    VALUES (:id, :org, :ext, :display, CAST(:contact AS jsonb),
                            true, :now, :now)
                    ON CONFLICT (id) DO NOTHING
                """), {
                    "id": str(pan_id), "org": str(ORG_ID), "ext": ext_id,
                    "display": display, "contact": contact_json, "now": now,
                })


# ── Function-scoped: clean study tables before each test ─────────────────────

@pytest.fixture(autouse=True)
async def clean_studies():
    async with SessionFactory() as db:
        async with db.begin():
            await db.execute(text("SET LOCAL app.role = 'system'"))
            await db.execute(text("""
                TRUNCATE TABLE
                  responses, sessions, session_plans, servings,
                  invitations, schedule_slots,
                  deployments, design_matrices, study_samples,
                  question_options, questions,
                  study_versions, studies
                RESTART IDENTITY CASCADE
            """))


# ── HTTP client and auth helpers ──────────────────────────────────────────────

@pytest.fixture
async def client(_app):
    async with AsyncClient(
        transport=ASGITransport(app=_app),
        base_url="http://test",
    ) as c:
        yield c


@pytest.fixture
def researcher_token():
    token, _ = issue_access_token(
        user_id=USER_ID,
        org_id=ORG_ID,
        role="researcher",
    )
    return token


@pytest.fixture
def auth(researcher_token):
    return {"Authorization": f"Bearer {researcher_token}"}


# ── Shared IDs exposed to tests ───────────────────────────────────────────────

@pytest.fixture(scope="session")
def ids():
    return {
        "org_id":     ORG_ID,
        "user_id":    USER_ID,
        "sample_a":   SAMPLE_A,
        "sample_b":   SAMPLE_B,
        "panelist_1": PANELIST_1,
        "panelist_2": PANELIST_2,
    }


# ── Study scaffold helper ─────────────────────────────────────────────────────

async def build_triangle_deployment(client, auth, ids, mode="online", code="TRI01"):
    """Create a triangle study through lock + deployment open. Returns deployment dict."""
    from datetime import timedelta

    # Study
    r = await client.post("/api/v1/studies", json={
        "code": code, "title": "Triangle Test Study",
        "method": "discrimination",
    }, headers=auth)
    assert r.status_code == 201, r.text
    study_id = r.json()["id"]

    # Version (auto-creates v1)
    r = await client.post(f"/api/v1/studies/{study_id}/versions", json={}, headers=auth)
    assert r.status_code == 201, r.text
    version_no = r.json()["version_no"]

    base = f"/api/v1/studies/{study_id}/versions/{version_no}"

    # Question (config.sample_pair filled after design matrix is created)
    r = await client.post(f"{base}/questions", json={
        "order_no": 1, "type": "triangle", "prompt": "Which sample is odd?",
        "config": {}, "per_sample": False, "is_required": True,
    }, headers=auth)
    assert r.status_code == 201, r.text
    question_id = r.json()["id"]

    # Samples
    for sid, sample_code in [(str(ids["sample_a"]), "SA"), (str(ids["sample_b"]), "SB")]:
        r = await client.post(f"{base}/samples", json={
            "sample_id": sid, "internal_code": sample_code,
        }, headers=auth)
        assert r.status_code == 201, r.text

    # Design matrix — generates sample_pair in its parameters
    r = await client.post(f"{base}/design-matrices", json={
        "design_type": "triangle", "n_panelists": 6,
    }, headers=auth)
    assert r.status_code == 201, r.text
    sample_pair = r.json().get("parameters", {}).get("sample_pair", [])

    # Patch question with sample_pair so lock validation passes
    r = await client.patch(f"{base}/questions/{question_id}", json={
        "config": {"sample_pair": sample_pair},
    }, headers=auth)
    assert r.status_code == 200, r.text

    # Lock
    r = await client.post(f"{base}/lock", headers=auth)
    assert r.status_code == 200, r.text

    # Deployment
    now = datetime.now(timezone.utc)
    r = await client.post(f"{base}/deployments", json={
        "name": "Test Run",
        "mode": mode,
        "opens_at": now.isoformat(),
        "closes_at": (now + timedelta(days=7)).isoformat(),
    }, headers=auth)
    assert r.status_code == 201, r.text
    dep_id = r.json()["id"]

    # Open
    r = await client.post(f"/api/v1/deployments/{dep_id}/open", headers=auth)
    assert r.status_code == 200, r.text
    dep = r.json()

    return dep
