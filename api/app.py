"""Set up logging before importing anything else"""

from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from loguru import logger

from api.constants import (
    CORS_ALLOWED_ORIGINS,
    DEPLOYMENT_MODE,
)
from api.logging_config import setup_logging

setup_logging()

from api.routes.main import router as main_router
from api.tasks.arq import get_arq_redis

API_PREFIX = "/api/v1"


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Warm up ARQ pool if Redis is configured and reachable
    try:
        await get_arq_redis()
    except Exception as exc:
        logger.warning(
            f"ARQ Redis pool unavailable at startup ({exc}); background tasks will run inline"
        )

    yield

    logger.info("Starting graceful shutdown...")


app = FastAPI(
    title="Dograh Clone API",
    description="Voice AI and Tool-calling workflow platform",
    version="1.0.0",
    openapi_url=f"{API_PREFIX}/openapi.json",
    lifespan=lifespan,
    servers=[
        {"url": "http://localhost:8001", "description": "Local development"},
    ],
)

if DEPLOYMENT_MODE == "oss":
    cors_origins: list[str] = ["*"]
    cors_allow_credentials = False
else:
    if not CORS_ALLOWED_ORIGINS:
        raise RuntimeError(
            "CORS_ALLOWED_ORIGINS must be set to an explicit origin allowlist "
            "when DEPLOYMENT_MODE != 'oss'"
        )
    if "*" in CORS_ALLOWED_ORIGINS:
        raise RuntimeError(
            "CORS_ALLOWED_ORIGINS cannot contain '*' with credentialed requests"
        )
    cors_origins = CORS_ALLOWED_ORIGINS
    cors_allow_credentials = True

app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=cors_allow_credentials,
    allow_methods=["*"],
    allow_headers=["*"],
)

api_router = APIRouter()
api_router.include_router(main_router)
app.include_router(api_router, prefix=API_PREFIX)
