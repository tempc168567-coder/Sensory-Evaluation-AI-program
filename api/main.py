"""FastAPI application entry point. Assembly only — no business logic here."""
import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from prometheus_fastapi_instrumentator import Instrumentator
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware

from api.core.rate_limit import limiter
from api.core.scheduler import scheduled_reports_loop

from api.core.config import get_settings
from api.core.errors import ProblemDetail, problem_handler
from api.core.logging import configure_logging, get_logger
from api.core.metrics import metrics_background_loop
from api.core.middleware import RequestContextMiddleware
from api.health import router as health_router
import api.shared.stubs  # noqa: F401 — registers stub tables in SQLAlchemy metadata
from api.modules.analytics.router import router as analytics_router
from api.modules.analytics.panel_metrics_router import router as panel_metrics_router
from api.modules.exports.router import router as exports_router
from api.modules.exports.template_router import router as report_templates_router
from api.modules.identity.router import router as identity_router
from api.modules.panelists.router import router as panelists_router
from api.modules.panelists.panels_router import router as panels_router
from api.modules.runtime.router import router as runtime_router
from api.modules.studies.router import router as studies_router
from api.modules.studies.schedule_router import router as schedule_router
from api.modules.studies.dashboard_router import router as dashboard_router
from api.modules.studies.invitation_router import router as invitation_router
from api.modules.runtime.portal_router import router as portal_router
from api.modules.lexicon.router import router as lexicon_router
from api.modules.notifications.router import router as notifications_router
from api.modules.docs_router import router as docs_router
from api.modules.exports.schedule_report_router import router as schedule_report_router
from api.modules.analytics.comparison_router import router as comparison_router
from api.modules.admin.router import router as admin_router
from api.modules.products.router import router as products_router


@asynccontextmanager
async def _lifespan(app: FastAPI):
    settings = get_settings()
    log = get_logger()
    _WEAK_SECRETS = frozenset({
        "dev-secret-change-me",
        "dev-only-change-in-prod",
        "CHANGE_ME_at_least_32_random_chars",
    })
    if settings.app_env == "prod":
        if settings.jwt_secret in _WEAK_SECRETS or len(settings.jwt_secret) < 32:
            raise RuntimeError(
                "FATAL: JWT_SECRET is weak or a known placeholder. "
                "Set a strong JWT_SECRET (≥32 chars) before running in production."
            )
        if settings.smtp_host in ("mailhog", "localhost", "127.0.0.1", ""):
            log.warning("smtp_dev_host_in_prod", smtp_host=settings.smtp_host)
        if settings.runner_base_url in ("http://localhost/run", "https://yourdomain.com/run"):
            log.warning("runner_base_url_not_configured", url=settings.runner_base_url)
        if "*" in settings.cors_origins:
            log.warning("cors_wildcard_in_prod", cors_origins=settings.cors_origins)
    task = asyncio.create_task(metrics_background_loop())
    sched_task = asyncio.create_task(scheduled_reports_loop())
    yield
    task.cancel()
    sched_task.cancel()
    for t in (task, sched_task):
        try:
            await t
        except asyncio.CancelledError:
            pass


_API_DESCRIPTION = """\
REST API for the **Sensory & Consumer Research Platform** — a system for designing,
deploying, and analysing sensory evaluation and consumer research studies.

## Quick links

* **[API Cookbook](/api/v1/docs/cookbook)** — curl recipes for common workflows
* **[ReDoc reference](/redoc)** — full schema explorer
* **[Swagger UI](/docs)** — interactive endpoint tester

## Authentication

All endpoints (except `/auth/token` and `/run/*`) require a JWT Bearer token.

```
Authorization: Bearer <access_token>
```

Obtain a token via `POST /api/v1/auth/token` with email + password.
Tokens expire after 60 minutes; use `POST /api/v1/auth/refresh` to renew.

## Async operations

`POST /analyses` and `POST /exports` return immediately with `status: "queued"`.
Poll the returned resource until `status` is `"completed"` or `"failed"`.

## Roles

| Role | Capabilities |
|------|-------------|
| `researcher` | Full read/write access to studies, analyses, exports |
| `panel_manager` | Manage panelists, schedule slots, view results |
| `viewer` | Read-only access to studies and analyses |
"""

_OPENAPI_TAGS = [
    {"name": "Auth",             "description": "Login, token refresh, user management"},
    {"name": "Studies",          "description": "Studies, study versions, questions, samples, deployments"},
    {"name": "Schedule",         "description": "Booth time-slot management and panelist auto-assignment"},
    {"name": "Invitations",      "description": "Send and manage deployment invitations to panelists"},
    {"name": "Analytics",        "description": "Enqueue and retrieve analysis results (ANOVA, PCA, MFA, PREFMAP, …)"},
    {"name": "Panel Metrics",    "description": "Panelist performance statistics (response time, completion rate)"},
    {"name": "Exports",          "description": "Async CSV and PDF export jobs"},
    {"name": "Report Templates", "description": "Per-organisation PDF branding (CSS override + header HTML)"},
    {"name": "Panelists",        "description": "Panelist profiles, bulk CSV import"},
    {"name": "Panels",           "description": "Panelist groups and membership"},
    {"name": "Products",          "description": "Product and sample catalog (used to populate study sample dropdowns)"},
    {"name": "Lexicons",         "description": "Shared sensory attribute lexicons and vocabulary"},
    {"name": "Notifications",    "description": "In-app notification inbox"},
    {"name": "Dashboard",        "description": "Aggregated researcher dashboard data"},
    {"name": "Run",              "description": "Panelist-facing evaluation session API (used by the runner PWA)"},
    {"name": "Portal",           "description": "Panelist self-service portal (invitation acceptance, session history)"},
    {"name": "Docs",             "description": "Developer documentation and cookbook"},
    {"name": "Admin",            "description": "Organization admin: member management, invitations, usage statistics"},
]


def create_app() -> FastAPI:
    configure_logging()
    settings = get_settings()

    app = FastAPI(
        title="Sensory & Consumer Research Platform API",
        version=settings.app_version,
        description=_API_DESCRIPTION,
        openapi_tags=_OPENAPI_TAGS,
        contact={"name": "Platform Team", "email": "andy.chiang.168@gmail.com"},
        license_info={"name": "Proprietary"},
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
        lifespan=_lifespan,
    )

    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
    app.add_exception_handler(ProblemDetail, problem_handler)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.add_middleware(RequestContextMiddleware)
    app.add_middleware(SlowAPIMiddleware)

    app.include_router(health_router, prefix="/api/v1/health")
    app.include_router(identity_router, prefix="/api/v1")
    app.include_router(studies_router, prefix="/api/v1")
    app.include_router(runtime_router, prefix="/api/v1")
    app.include_router(analytics_router, prefix="/api/v1")
    app.include_router(panel_metrics_router, prefix="/api/v1")
    app.include_router(exports_router, prefix="/api/v1")
    app.include_router(report_templates_router, prefix="/api/v1")
    app.include_router(panelists_router, prefix="/api/v1")
    app.include_router(panels_router, prefix="/api/v1")
    app.include_router(schedule_router, prefix="/api/v1")
    app.include_router(dashboard_router, prefix="/api/v1")
    app.include_router(invitation_router, prefix="/api/v1")
    app.include_router(portal_router, prefix="/api/v1")
    app.include_router(lexicon_router, prefix="/api/v1")
    app.include_router(notifications_router, prefix="/api/v1")
    app.include_router(schedule_report_router, prefix="/api/v1")
    app.include_router(comparison_router, prefix="/api/v1")
    app.include_router(admin_router, prefix="/api/v1")
    app.include_router(products_router, prefix="/api/v1")
    app.include_router(docs_router, prefix="/api/v1")

    Instrumentator().instrument(app).expose(app)

    get_logger().info("app_started", env=settings.app_env, version=settings.app_version)
    return app


app = create_app()
