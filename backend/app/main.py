"""FastAPI application entrypoint, security middleware, and router wiring."""

from contextlib import asynccontextmanager
import logging
import os

from fastapi import APIRouter, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.database.database import Base, SessionLocal, engine
import app.models  # noqa: F401 - register all SQLAlchemy models on Base.metadata
from app.routes.auth_routes import router as auth_router
from app.routes.category_routes import router as category_router
from app.routes.customer_routes import router as customer_router
from app.routes.dashboard_routes import router as dashboard_router
from app.routes.forecast_routes import router as forecast_router
from app.routes.inventory_log_routes import router as inventory_log_router
from app.routes.invoice_routes import router as invoice_router
from app.routes.notification_routes import router as notification_router
from app.routes.payment_routes import router as payment_router
from app.routes.product_routes import router as product_router
from app.routes.purchase_return_routes import router as purchase_return_router
from app.routes.purchase_routes import router as purchase_router
from app.routes.report_routes import router as report_router
from app.routes.sales_order_routes import router as sales_order_router
from app.routes.sales_return_routes import router as sales_return_router
from app.routes.search_routes import router as search_router
from app.routes.settings_routes import router as settings_router
from app.routes.supplier_routes import router as supplier_router

logger = logging.getLogger(__name__)

ENV = os.getenv("ENV", "production").strip().lower()
IS_PRODUCTION = ENV == "production"
AUTO_INIT_DB = os.getenv("AUTO_INIT_DB", "true").strip().lower() != "false"
ENABLE_TEST_ROUTES = os.getenv("ENABLE_TEST_ROUTES", "false").strip().lower() == "true"
ENABLE_API_DOCS = (not IS_PRODUCTION) or (
    os.getenv("ENABLE_API_DOCS", "false").strip().lower() == "true"
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize schema and seed base roles/default org when AUTO_INIT_DB is enabled."""
    if AUTO_INIT_DB:
        try:
            Base.metadata.create_all(bind=engine)
            from init_db import ensure_default_organization, seed_roles

            db = SessionLocal()
            try:
                seed_roles(db)
                ensure_default_organization(db)
            finally:
                db.close()
        except Exception as exc:
            logger.error("Database initialization failed: %s", type(exc).__name__)
            if IS_PRODUCTION:
                raise
    yield


app = FastAPI(
    title="Smart Inventory Management System API",
    version="1.0.0",
    docs_url="/docs" if ENABLE_API_DOCS else None,
    redoc_url="/redoc" if ENABLE_API_DOCS else None,
    openapi_url="/openapi.json" if ENABLE_API_DOCS else None,
    lifespan=lifespan,
)


@app.middleware("http")
async def security_headers_middleware(request: Request, call_next):
    """Attach baseline HTTP security headers and disable caching on auth endpoints."""
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault(
        "Permissions-Policy", "camera=(), microphone=(), geolocation=()"
    )
    response.headers.setdefault(
        "Content-Security-Policy", "default-src 'self'; frame-ancestors 'none'"
    )
    if request.url.path.startswith("/api/v1/auth"):
        response.headers["Cache-Control"] = "no-store"
        response.headers["Pragma"] = "no-cache"
    if IS_PRODUCTION:
        response.headers.setdefault(
            "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
        )
    return response


# Production-configurable CORS middleware (no wildcard methods/headers with credentials)
allowed_origins_raw = os.getenv(
    "ALLOWED_ORIGINS",
    "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000,http://127.0.0.1:3000",
)
origins = [o.strip() for o in allowed_origins_raw.split(",") if o.strip()]

ALLOWED_METHODS = ["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"]
ALLOWED_HEADERS = ["Authorization", "Content-Type", "Accept", "X-Requested-With"]

if "*" in origins:
    if IS_PRODUCTION:
        logger.warning(
            "Wildcard ALLOWED_ORIGINS configured in production; credentials disabled."
        )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,
        allow_methods=ALLOWED_METHODS,
        allow_headers=ALLOWED_HEADERS,
    )
else:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_credentials=True,
        allow_methods=ALLOWED_METHODS,
        allow_headers=ALLOWED_HEADERS,
    )

api_router = APIRouter(prefix="/api/v1")

api_router.include_router(auth_router)
api_router.include_router(product_router)
api_router.include_router(supplier_router)
api_router.include_router(category_router)
api_router.include_router(purchase_router)
api_router.include_router(purchase_return_router)
api_router.include_router(sales_order_router)
api_router.include_router(customer_router)
api_router.include_router(invoice_router)
api_router.include_router(payment_router)
api_router.include_router(sales_return_router)
api_router.include_router(search_router)
api_router.include_router(dashboard_router)
api_router.include_router(report_router)
api_router.include_router(inventory_log_router)
api_router.include_router(settings_router)
api_router.include_router(notification_router)
api_router.include_router(forecast_router)

if ENABLE_TEST_ROUTES:
    from app.routes.test_routes import router as test_router

    api_router.include_router(test_router)


@api_router.get("/health", tags=["Health"])
def health_check():
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))

        return {
            "status": "healthy",
            "database": "connected",
        }
    except Exception as exc:
        logger.error("Database connectivity failed: %s", type(exc).__name__)
        if hasattr(exc, "orig"):
            logger.error(
                "Database driver error: %s, SQLSTATE: %s",
                type(exc.orig).__name__,
                getattr(exc.orig, "pgcode", None),
            )

        return JSONResponse(
            status_code=503,
            content={
                "status": "unhealthy",
                "database": "disconnected",
                "error": "Database connectivity check failed",
            },
        )


app.include_router(api_router)


@app.get("/")
def home():
    return {"message": "Inventory Management Backend Running"}
