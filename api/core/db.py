"""Database engine, session factory, and RLS context manager.

Every request runs inside a transaction with RLS GUC variables set via SET LOCAL.
`tenant_session()` is the contract for application code.
Background jobs use `system_session()` which bypasses RLS.
"""
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Literal
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from api.core.config import get_settings

# Import all ORM models so SQLAlchemy metadata is complete regardless of entry point.
# The worker process imports api.core.db but not api.main, so models must be
# registered here to avoid NoReferencedTableError on FK resolution.
import api.shared.stubs  # noqa: F401, E402
import api.modules.identity.models  # noqa: F401, E402
import api.modules.studies.models  # noqa: F401, E402
import api.modules.runtime.models  # noqa: F401, E402
import api.modules.analytics.models  # noqa: F401, E402
import api.modules.exports.models  # noqa: F401, E402
import api.modules.panelists.models  # noqa: F401, E402


_settings = get_settings()

engine = create_async_engine(
    _settings.database_url,
    pool_size=_settings.database_pool_size,
    max_overflow=_settings.database_max_overflow,
    pool_pre_ping=True,
    echo=False,
)

SessionFactory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)


Role = Literal["admin", "researcher", "panel_manager", "viewer", "panelist", "system"]


@asynccontextmanager
async def tenant_session(
    *,
    org_id: UUID,
    user_id: UUID,
    role: Role,
    extra: dict[str, str] | None = None,
) -> AsyncIterator[AsyncSession]:
    """Yield an AsyncSession with SET LOCAL applied for the duration of one tx."""
    async with SessionFactory() as session:
        async with session.begin():
            # SET LOCAL does not support bind parameters in asyncpg — embed values directly.
            # All inputs are internal (UUID / Literal role), not user-supplied strings.
            await session.execute(text(f"SET LOCAL \"app.org_id\" = '{org_id}'"))
            await session.execute(text(f"SET LOCAL \"app.user_id\" = '{user_id}'"))
            await session.execute(text(f"SET LOCAL \"app.role\" = '{role}'"))
            if extra:
                for k, v in extra.items():
                    await session.execute(text(f"SET LOCAL \"app.{k}\" = '{v}'"))
            yield session


@asynccontextmanager
async def system_session() -> AsyncIterator[AsyncSession]:
    """For background jobs / migrations / seed scripts. Bypasses tenant scoping."""
    async with SessionFactory() as session:
        async with session.begin():
            await session.execute(text("SET LOCAL app.role = 'system'"))
            yield session


@asynccontextmanager
async def panelist_session(
    *,
    session_id: UUID,
    panelist_id: UUID,
    deployment_id: UUID,
    org_id: UUID,
) -> AsyncIterator[AsyncSession]:
    """Panelist run-time context — different RLS keys."""
    async with SessionFactory() as session:
        async with session.begin():
            await session.execute(text("SET LOCAL \"app.role\" = 'panelist'"))
            await session.execute(text(f"SET LOCAL \"app.org_id\" = '{org_id}'"))
            await session.execute(text(f"SET LOCAL \"app.session_id\" = '{session_id}'"))
            await session.execute(text(f"SET LOCAL \"app.panelist_id\" = '{panelist_id}'"))
            await session.execute(text(f"SET LOCAL \"app.deployment_id\" = '{deployment_id}'"))
            yield session
