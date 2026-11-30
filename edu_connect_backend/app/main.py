from contextlib import asynccontextmanager

import secrets

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse
from redis.asyncio import Redis
from sqlalchemy import text
from app.db.database import engine, Base
from app.api.router import api_router
from app.core.config import settings
from app.core.rate_limit import check_rate_limit
from app.core.middleware import (
    TenantMiddleware,
    AuditMiddleware,
    DemoReadOnlyMiddleware,
    RequestBodySizeLimitMiddleware,
    RoleScopeMiddleware,
    SchoolActivationMiddleware,
    SecurityHeadersMiddleware,
)
from app.core.observability import ObservabilityMiddleware, metrics
from app.core.logging_config import RequestLoggingMiddleware, configure_logging
from app.ws_manager import manager
from app.core.background import start_background_jobs, stop_background_jobs

configure_logging(settings.log_level, settings.resolved_log_format)


@asynccontextmanager
async def lifespan(app: FastAPI):
    if not settings.is_production and settings.create_tables_on_startup:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
    if settings.demo_seed_on_startup:
        from scripts.seed_demo_presentation_data import seed_demo_data

        report = await seed_demo_data(
            reset_demo=settings.demo_seed_reset_on_startup,
            accounts_output=None,
            force=False,
        )
        print(report)
    from app.core.bootstrap import bootstrap_superadmin_if_configured

    await bootstrap_superadmin_if_configured()
    await manager.startup()
    jobs = start_background_jobs()
    try:
        yield
    finally:
        await stop_background_jobs(jobs)
        await manager.shutdown()


app = FastAPI(
    title="WaselEdu API",
    description="Private backend for WaselEdu - Local JWT Auth + PostgreSQL data",
    version="1.0.0",
    lifespan=lifespan,
    # The interactive docs map every endpoint; keep them off in production.
    docs_url=None if settings.is_production else "/docs",
    redoc_url=None if settings.is_production else "/redoc",
    openapi_url=None if settings.is_production else "/openapi.json",
)

app.add_middleware(DemoReadOnlyMiddleware)
app.add_middleware(RoleScopeMiddleware)
app.add_middleware(AuditMiddleware)
app.add_middleware(SchoolActivationMiddleware)
app.add_middleware(TenantMiddleware)
app.add_middleware(RequestBodySizeLimitMiddleware)
app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=[
        "Authorization",
        "Content-Type",
        "X-Device-Id",
        "X-Device-Platform",
        "X-Workspace-Role",
        "X-Request-ID",
    ],
    expose_headers=["X-Request-ID", "X-Demo-Read-Only"],
)
app.add_middleware(ObservabilityMiddleware)
# Outermost: request ID + access log for every request, including rejected ones.
app.add_middleware(RequestLoggingMiddleware)


# ── Routers ───────────────────────────────────────────────────────────────────
app.include_router(api_router)


@app.get("/health", tags=["Health"])
async def health():
    return {"status": "ok", "environment": settings.app_env, "version": app.version}


def _db_pool_snapshot() -> dict[str, int | None]:
    pool = engine.sync_engine.pool
    snapshot: dict[str, int | None] = {}
    for attr in ("size", "checkedin", "checkedout", "overflow"):
        value = getattr(pool, attr, None)
        if value is None:
            snapshot[attr] = None
            continue
        try:
            snapshot[attr] = int(value() if callable(value) else value)
        except Exception:
            snapshot[attr] = None
    return snapshot


_readiness_redis: Redis | None = None


def _get_readiness_redis() -> Redis:
    global _readiness_redis
    if _readiness_redis is None:
        _readiness_redis = Redis.from_url(
            settings.redis_url,
            socket_connect_timeout=1.5,
            socket_timeout=1.5,
            decode_responses=True,
        )
    return _readiness_redis


@app.get("/health/ready", tags=["Health"])
async def readiness(request: Request):
    ip_address = getattr(request.state, "ip_address", None) or (
        request.client.host if request.client else "unknown"
    )
    await check_rate_limit(f"health_ready:ip:{ip_address}", limit=60, window_seconds=60)
    checks: dict[str, str] = {}

    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        checks["database"] = "ok"
    except Exception:
        checks["database"] = "error"

    try:
        await _get_readiness_redis().ping()
        checks["redis"] = "ok"
    except Exception:
        checks["redis"] = "error"

    status_code = 200 if all(value == "ok" for value in checks.values()) else 503
    return JSONResponse(
        {
            "status": "ready" if status_code == 200 else "degraded",
            "checks": checks,
            "db_pool": _db_pool_snapshot(),
        },
        status_code=status_code,
    )


@app.get("/metrics", tags=["Operations"], response_class=PlainTextResponse)
async def prometheus_metrics(x_platform_secret: str = Header("", alias="X-Platform-Secret")):
    if not secrets.compare_digest(x_platform_secret, settings.platform_secret):
        raise HTTPException(status_code=403, detail="Invalid platform secret")
    return PlainTextResponse(metrics.render_prometheus(db_pool=_db_pool_snapshot()))
