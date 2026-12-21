from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.api.routes import auth, imports, intelligence, planning, transactions, users
from app.core.config import settings
from app.core.database import Base, SessionLocal, engine
from app.core.exceptions import register_exception_handlers
import app.models  # noqa: F401
from app.services.category_service import ensure_default_categories

logging.basicConfig(level=logging.INFO, format="%(levelname)s [%(name)s] %(message)s")
logger = logging.getLogger("cashbuddy")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Ensure schema exists for local SQLite dev; PostgreSQL production uses Alembic migrations.
    if settings.DATABASE_URL.startswith("sqlite"):
        Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        ensure_default_categories(db)
    except Exception as exc:
        logger.warning("Category seed deferred (run alembic upgrade head first): %s", type(exc).__name__)
    finally:
        db.close()
    yield


app = FastAPI(
    title=f"{settings.APP_NAME} API",
    description="AI-Powered Personal Financial Health and Cash-Flow Copilot API",
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Requested-With"],
)

register_exception_handlers(app)


@app.get("/api/health", tags=["System"])
def health_check():
    db_ok = False
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
            db_ok = True
    except Exception:
        db_ok = False
    return {
        "status": "ok" if db_ok else "degraded",
        "service": settings.APP_NAME,
        "environment": settings.ENVIRONMENT,
        "database_connected": db_ok,
        "email_configured": settings.email_configured,
        "ai_configured": settings.ai_configured,
    }


prefix = settings.API_PREFIX
app.include_router(auth.router, prefix=prefix)
app.include_router(users.router, prefix=prefix)
app.include_router(transactions.router, prefix=prefix)
app.include_router(imports.router, prefix=prefix)
app.include_router(planning.router, prefix=prefix)
app.include_router(intelligence.router, prefix=prefix)
