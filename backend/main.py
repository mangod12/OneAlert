"""
FastAPI main application entry point.
Configures the API, middleware, routers, and startup/shutdown events.
"""

import logging
import os
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from slowapi.middleware import SlowAPIMiddleware

from backend.config import settings
from backend.dependencies.user_dependencies import require_role
from backend.logging_config import setup_logging
from backend.middleware.body_limit import BodyLimitMiddleware
from backend.middleware.metrics import MetricsMiddleware, get_metrics_summary
from backend.middleware.path_id_range import PathIdentifierRangeMiddleware
from backend.middleware.rate_limiter import RateLimitExceeded, limiter, rate_limit_exceeded_handler
from backend.middleware.request_id import RequestIDMiddleware
from backend.middleware.security_headers import SecurityHeadersMiddleware
from backend.routers import (
    alert_notes,
    alerts,
    api_tokens,
    assets,
    auth,
    billing,
    cases,
    compliance,
    events,
    hunt,
    incidents,
    integrations,
    mitre,
    notifications,
    organizations,
    ot,
    reports,
    response_plans,
    saved_views,
    sbom,
    search,
    sensor_ingest,
    suppression_rules,
    topology,
    validation,
)
from backend.scheduler.cron import scheduler

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Initialize structured logging
setup_logging(debug=os.getenv("DEBUG", "").lower() in ("1", "true"))


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan events."""
    # Startup
    logger.info("Starting CyberSec Alert SaaS...")

    # Initialize database tables and seed demo data
    try:
        from backend.database.db import AsyncSessionLocal, Base, get_async_engine
        from backend.database.ensure_columns import ensure_user_security_columns
        from backend.database.seed import seed_database
        from backend.services.compliance_seed import seed_compliance_data

        logger.info("Initializing database tables...")
        async_engine = get_async_engine()

        # NOTE: In production, use `alembic upgrade head` instead of create_all.
        # create_all is kept for development convenience.
        async with async_engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
            await conn.run_sync(ensure_user_security_columns)

        logger.info("Database tables initialized")

        # Seed demo user if needed
        await seed_database()
        logger.info("Database seeding complete")

        # Seed compliance frameworks and controls
        async with AsyncSessionLocal() as session:
            await seed_compliance_data(session)
        logger.info("Compliance data seeding complete")

    except Exception as e:
        logger.error(f"Database initialization error: {e}")
        # Continue startup even if seeding fails

    # Start scheduler
    if not os.getenv("DISABLE_SCHEDULER"):
        scheduler.start()
        logger.info("Scheduler started")

    yield

    # Shutdown
    logger.info("Shutting down...")
    if not os.getenv("DISABLE_SCHEDULER"):
        scheduler.shutdown()
        logger.info("Scheduler stopped")


# Create FastAPI application
app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="CVE and OEM vulnerability notification SaaS for SMBs",
    lifespan=lifespan
)

app.state.limiter = limiter

# Configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.add_middleware(SlowAPIMiddleware)

# Cap request bodies before any endpoint buffers them
app.add_middleware(BodyLimitMiddleware)

# Reject identifiers the database cannot hold before they reach a query
app.add_middleware(PathIdentifierRangeMiddleware)

# Security headers on all responses
app.add_middleware(SecurityHeadersMiddleware)

# Request ID tracing
app.add_middleware(RequestIDMiddleware)

# Request metrics
app.add_middleware(MetricsMiddleware)


# Exception handlers with standardized envelope
@app.exception_handler(HTTPException)
async def http_exception_handler(request, exc):
    """Handle HTTP exceptions with standardized envelope."""
    request_id = getattr(request.state, "request_id", "unknown")
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "success": False,
            "data": None,
            "error": {
                "code": f"HTTP_{exc.status_code}",
                "message": exc.detail,
            },
            "metadata": {"request_id": request_id},
        },
    )


@app.exception_handler(Exception)
async def general_exception_handler(request, exc):
    """Handle general exceptions with standardized envelope."""
    request_id = getattr(request.state, "request_id", "unknown")
    logger.error(f"Unhandled exception [request_id={request_id}]: {exc}")
    return JSONResponse(
        status_code=500,
        content={
            "success": False,
            "data": None,
            "error": {
                "code": "INTERNAL_ERROR",
                "message": "Internal server error",
            },
            "metadata": {"request_id": request_id},
        },
    )


app.add_exception_handler(RateLimitExceeded, rate_limit_exceeded_handler)


# Include routers
app.include_router(auth.router, prefix="/api/v1/auth", tags=["Authentication"])
app.include_router(api_tokens.router, prefix="/api/v1/api-tokens", tags=["API tokens"])
app.include_router(assets.router, prefix="/api/v1/assets", tags=["Assets"])
app.include_router(saved_views.router, prefix="/api/v1", tags=["Saved views"])  # before /alerts/{alert_id}
app.include_router(alerts.router, prefix="/api/v1/alerts", tags=["Alerts"])
app.include_router(alert_notes.router, prefix="/api/v1/alerts", tags=["Alerts"])
app.include_router(ot.router, prefix="/api/v1/ot", tags=["OT/ICS"])
app.include_router(sensor_ingest.router, prefix="/api/v1/ot", tags=["OT/ICS"])
app.include_router(organizations.router, prefix="/api/v1/orgs", tags=["Organizations"])
app.include_router(compliance.router, prefix="/api/v1/compliance", tags=["Compliance"])
app.include_router(sbom.router, prefix="/api/v1/sbom", tags=["SBOM"])
app.include_router(topology.router, prefix="/api/v1/topology", tags=["Network Topology"])
app.include_router(billing.router, prefix="/api/v1/billing", tags=["Billing"])
app.include_router(integrations.router, prefix="/api/v1/integrations", tags=["Integrations"])
app.include_router(events.router, prefix="/api/v1/events", tags=["Security Events"])
app.include_router(cases.router, prefix="/api/v1/cases", tags=["Cases & Investigations"])
app.include_router(incidents.router, prefix="/api/v1/incidents", tags=["Incidents"])
app.include_router(mitre.router, prefix="/api/v1/mitre", tags=["MITRE ATT&CK"])
app.include_router(hunt.router, prefix="/api/v1/hunt", tags=["Threat Hunting"])
app.include_router(response_plans.router, prefix="/api/v1/response-plans", tags=["Response Plans"])
app.include_router(validation.router, prefix="/api/v1/validation", tags=["Purple-Team Validation"])
app.include_router(notifications.router, prefix="/api/v1/notifications", tags=["Notifications"])
app.include_router(search.router, prefix="/api/v1/search", tags=["Search"])
app.include_router(suppression_rules.router, prefix="/api/v1/suppression-rules", tags=["Suppression Rules"])
app.include_router(reports.router, prefix="/api/v1/reports", tags=["Reports"])


# Health check endpoint
@app.get("/health")
async def health_check():
    """Health check endpoint."""
    return {
        "status": "healthy",
        "app_name": settings.app_name,
        "version": settings.app_version
    }


@app.get("/health/live")
async def health_live():
    """Liveness probe — always returns OK if the process is running."""
    return {"status": "ok"}


@app.get("/health/ready")
async def health_ready():
    """Readiness probe — checks database connectivity."""
    try:
        from backend.database.db import get_async_engine
        async_engine = get_async_engine()
        async with async_engine.connect() as conn:
            await conn.execute(
                __import__("sqlalchemy").text("SELECT 1")
            )
        return {"status": "ready", "database": "connected"}
    except Exception as e:
        logger.warning("Readiness check failed: %s", type(e).__name__)
        return JSONResponse(
            status_code=503,
            content={"status": "not_ready", "database": "unavailable"},
        )


@app.get("/metrics")
async def metrics_endpoint(user=Depends(require_role("admin"))):
    """Return in-memory request metrics summary."""
    return {"success": True, "data": get_metrics_summary()}


# Root endpoint - redirect to frontend
@app.get("/")
async def root():
    """Root endpoint - redirects to frontend."""
    from fastapi.responses import RedirectResponse
    return RedirectResponse(url="/app/")


# Serve static files from frontend directory
# Prefer React build (frontend-v2/dist) over legacy vanilla frontend
project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
react_dist_dir = os.path.join(project_root, "frontend-v2", "dist")
legacy_frontend_dir = os.path.join(project_root, "frontend")

if os.path.isdir(react_dist_dir):
    from fastapi.responses import FileResponse
    react_index_path = os.path.join(react_dist_dir, "index.html")

    # Serve static assets (JS, CSS, images)
    app.mount("/app/assets", StaticFiles(directory=os.path.join(react_dist_dir, "assets")), name="frontend-assets")

    # SPA catch-all: serve index.html for all /app/* routes (client-side routing)
    @app.get("/app/{full_path:path}")
    async def serve_spa(full_path: str):
        """Serve React SPA — all non-asset routes return index.html."""
        return FileResponse(react_index_path)

    logger.info(f"Serving React frontend from {react_dist_dir}")
elif os.path.isdir(legacy_frontend_dir):
    app.mount("/app", StaticFiles(directory=legacy_frontend_dir, html=True), name="frontend")
    logger.info(f"Serving legacy frontend from {legacy_frontend_dir}")
else:
    logger.warning("No frontend directory found")
