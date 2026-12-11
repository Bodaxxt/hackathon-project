import time
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from typing import Literal
from uuid import uuid4

import redis.asyncio as aioredis
from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from prometheus_fastapi_instrumentator import Instrumentator
from sqlalchemy import text

from core.config import get_settings
from core.db import async_session_factory, engine
from core.logging import configure_logging, get_logger
from modules.auth.router import router as auth_router
from modules.decision.router import router as decision_router
from modules.farms.router import router as farms_router
from modules.weather.router import router as weather_router
from shared.exceptions import register_exception_handlers
from shared.schemas import HealthResponse
from shared.utils import load_design_tokens

settings = get_settings()
configure_logging(settings.log_level)
logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Manage startup and shutdown lifecycle for the API service."""
    tokens = load_design_tokens()
    logger.info(
        "api_startup app=%s version=%s tokens_colors=%d",
        settings.app_name,
        settings.app_version,
        len(tokens["color"]),
    )
    yield
    await engine.dispose()
    logger.info("api_shutdown app=%s", settings.app_name)


app = FastAPI(
    title="SWDIAS API",
    version=settings.app_version,
    lifespan=lifespan,
)

origins = [o.strip() for o in settings.cors_origins.split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def request_id_logging_middleware(
    request: Request,
    call_next: Callable[[Request], Awaitable[Response]],
) -> Response:
    """Attach X-Request-ID and emit structured per-request logs."""
    request_id = request.headers.get("X-Request-ID") or str(uuid4())
    started = time.perf_counter()
    response = await call_next(request)
    duration_ms = round((time.perf_counter() - started) * 1000, 2)
    response.headers["X-Request-ID"] = request_id
    logger.info(
        "http_request method=%s path=%s status=%d duration_ms=%.2f request_id=%s",
        request.method,
        request.url.path,
        response.status_code,
        duration_ms,
        request_id,
    )
    return response


register_exception_handlers(app)
app.include_router(auth_router)
app.include_router(farms_router)
app.include_router(weather_router)
app.include_router(decision_router)
Instrumentator().instrument(app).expose(app, endpoint="/metrics", include_in_schema=False)


async def check_database() -> Literal["ok", "error"]:
    """Verify PostgreSQL connectivity via a lightweight SELECT 1."""
    try:
        async with async_session_factory() as session:
            await session.execute(text("SELECT 1"))
        return "ok"
    except Exception:
        logger.exception("health_db_check_failed")
        return "error"


async def check_redis() -> Literal["ok", "error"]:
    """Verify Redis connectivity via PING."""
    client: aioredis.Redis | None = None
    try:
        redis_client: aioredis.Redis = aioredis.Redis.from_url(
            settings.redis_url, decode_responses=True
        )
        client = redis_client
        pong = await redis_client.ping()
        return "ok" if pong else "error"
    except Exception:
        logger.exception("health_redis_check_failed")
        return "error"
    finally:
        if client is not None:
            await client.aclose()


@app.get("/health", response_model=HealthResponse, tags=["system"])
async def health() -> HealthResponse:
    """Return service health including PostgreSQL and Redis readiness."""
    db_status = await check_database()
    redis_status = await check_redis()
    overall: Literal["ok", "degraded"] = (
        "ok" if db_status == "ok" and redis_status == "ok" else "degraded"
    )
    return HealthResponse(
        status=overall,
        version=settings.app_version,
        db=db_status,
        redis=redis_status,
    )
