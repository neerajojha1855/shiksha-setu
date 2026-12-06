from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import get_settings
from app.db import engine
from app.routers.ai import router as ai_router
from app.routers.auth import router as auth_router
from app.routers.distributions import router as distributions_router
from app.routers.donations import router as donations_router
from app.routers.impact import router as impact_router
from app.routers.matches import router as matches_router
from app.routers.needs import router as needs_router
from app.routers.reservations import router as reservations_router
from app.routers.schools import admin_router as admin_router
from app.routers.schools import router as schools_router

settings = get_settings()


def validate_startup_settings() -> None:
    """Fail fast on insecure or incomplete production configuration."""
    current = get_settings()
    if current.environment.lower() != "production":
        return
    if current.jwt_secret_key == "development-only-change-this-secret":
        raise RuntimeError("JWT_SECRET_KEY must be changed in production")
    if not current.database_url:
        raise RuntimeError("DATABASE_URL is required in production")
    if current.llm_provider.lower() == "groq" and not current.groq_api_key:
        raise RuntimeError("GROQ_API_KEY is required when LLM_PROVIDER=groq in production")


@asynccontextmanager
async def lifespan(_: FastAPI):
    validate_startup_settings()
    yield


app = FastAPI(title=settings.app_name, lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_origin],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(ai_router, prefix=settings.api_prefix)
app.include_router(auth_router, prefix=settings.api_prefix)
app.include_router(impact_router, prefix=settings.api_prefix)
app.include_router(needs_router, prefix=settings.api_prefix)
app.include_router(matches_router, prefix=settings.api_prefix)
app.include_router(reservations_router, prefix=settings.api_prefix)
app.include_router(distributions_router, prefix=settings.api_prefix)
app.include_router(donations_router, prefix=settings.api_prefix)
app.include_router(schools_router, prefix=settings.api_prefix)
app.include_router(admin_router, prefix=settings.api_prefix)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": settings.app_name}


@app.get("/ready")
def ready() -> dict[str, str]:
    if not settings.database_url:
        return {"status": "degraded", "database": "not_configured"}

    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except SQLAlchemyError:
        return {"status": "degraded", "database": "unavailable"}

    return {"status": "ready", "database": "ok"}
