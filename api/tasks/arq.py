"""ARQ worker configuration with safe local in-process fallback when Redis is unavailable."""

import asyncio
import ssl
from urllib.parse import urlparse

from loguru import logger

from api.constants import REDIS_URL
from api.logging_config import setup_logging
from api.tasks.function_names import FunctionNames

setup_logging()

from arq import create_pool, func
from arq.connections import ArqRedis, RedisSettings

from api.tasks.process_document import process_knowledge_base_document_task
from api.tasks.run_integrations import run_integrations_post_workflow_run
from api.tasks.s3_upload import (
    process_workflow_completion,
    upload_voicemail_audio_to_s3,
)

parsed_url = urlparse(REDIS_URL)
use_ssl = parsed_url.scheme == "rediss"

ssl_context = None
if use_ssl:
    ssl_context = ssl.create_default_context(ssl.Purpose.SERVER_AUTH)
    ssl_context.check_hostname = False
    ssl_context.verify_mode = ssl.CERT_NONE

REDIS_SETTINGS = RedisSettings(
    host=parsed_url.hostname or "localhost",
    port=parsed_url.port or 6379,
    password=parsed_url.password,
    conn_timeout=10,
    ssl=use_ssl,
    ssl_ca_certs=None if not use_ssl else None,
    ssl_certfile=None,
    ssl_keyfile=None,
    ssl_check_hostname=False if use_ssl else None,
)


class WorkerSettings:
    functions = [
        run_integrations_post_workflow_run,
        upload_voicemail_audio_to_s3,
        process_workflow_completion,
        func(
            process_knowledge_base_document_task,
            name=FunctionNames.PROCESS_KNOWLEDGE_BASE_DOCUMENT,
        ),
    ]
    cron_jobs = []
    redis_settings = REDIS_SETTINGS
    max_jobs = 10


LOG_CONFIG = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "stream": "ext://sys.stdout",
            "level": "WARNING",
            "formatter": "simple",
        },
    },
    "formatters": {
        "simple": {
            "format": "%(asctime)s | %(levelname)s | %(name)s | %(message)s",
        },
    },
    "root": {
        "handlers": ["console"],
        "level": "WARNING",
    },
    "loggers": {
        "arq": {
            "level": "WARNING",
            "handlers": ["console"],
            "propagate": False,
        },
    },
}

_LOCAL_TASK_HANDLERS = {
    FunctionNames.RUN_INTEGRATIONS_POST_WORKFLOW_RUN: run_integrations_post_workflow_run,
    FunctionNames.PROCESS_WORKFLOW_COMPLETION: process_workflow_completion,
    FunctionNames.UPLOAD_VOICEMAIL_AUDIO_TO_S3: upload_voicemail_audio_to_s3,
    FunctionNames.PROCESS_KNOWLEDGE_BASE_DOCUMENT: process_knowledge_base_document_task,
}

_redis_pool: ArqRedis | None = None


async def get_arq_redis() -> ArqRedis:
    global _redis_pool
    if _redis_pool is None:
        _redis_pool = await create_pool(REDIS_SETTINGS)
    return _redis_pool


async def _run_task_locally(function_name: str, *args) -> None:
    handler = _LOCAL_TASK_HANDLERS.get(function_name)
    if not handler:
        logger.warning(f"Unknown background task '{function_name}'")
        return
    try:
        await handler({}, *args)
    except Exception as exc:
        logger.error(f"Local background task '{function_name}' failed: {exc}")


async def _has_active_arq_worker(redis: ArqRedis) -> bool:
    """Return True if an ARQ worker has an active health-check key in Redis."""
    try:
        return bool(await redis.exists("arq:queue:health-check"))
    except Exception:
        return False


async def enqueue_job(function_name: str, *args) -> None:
    """Enqueue an ARQ background job, falling back to an in-process asyncio task."""
    try:
        redis = await get_arq_redis()
        if not await _has_active_arq_worker(redis):
            logger.info(
                f"No active ARQ worker detected for '{function_name}'; running in-process"
            )
            asyncio.create_task(_run_task_locally(function_name, *args))
            return
        await redis.enqueue_job(function_name, *args)
    except Exception as exc:
        logger.warning(
            f"Redis/ARQ unavailable for '{function_name}' ({exc}); running in-process"
        )
        asyncio.create_task(_run_task_locally(function_name, *args))
