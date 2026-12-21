"""BYOK embedding generation for knowledge base chunks and search queries."""

from __future__ import annotations

from typing import Any, List, Optional

import openai
from loguru import logger

TARGET_EMBEDDING_DIMENSION = 1536


def _extract_embedding_params(embeddings_config: Any) -> Optional[dict]:
    if embeddings_config is None:
        return None

    if isinstance(embeddings_config, dict):
        api_key = embeddings_config.get("api_key")
        model = embeddings_config.get("model", "text-embedding-3-small")
        base_url = embeddings_config.get("base_url")
    else:
        api_key = getattr(embeddings_config, "api_key", None)
        model = getattr(embeddings_config, "model", "text-embedding-3-small")
        base_url = getattr(embeddings_config, "base_url", None)

    if isinstance(api_key, list):
        api_key = api_key[0] if api_key else None

    if not api_key or not str(api_key).strip():
        return None

    return {
        "api_key": str(api_key).strip(),
        "model": str(model or "text-embedding-3-small"),
        "base_url": str(base_url).strip() if base_url else None,
    }


def _supports_dimensions_param(model: str) -> bool:
    return model.startswith("text-embedding-3-")


async def generate_embeddings(
    texts: List[str],
    embeddings_config: Any,
    *,
    batch_size: int = 32,
) -> Optional[List[List[float]]]:
    """Generate 1536-dim embeddings for texts, or None if unconfigured/failed."""
    params = _extract_embedding_params(embeddings_config)
    if not params or not texts:
        return None

    client = openai.AsyncOpenAI(
        api_key=params["api_key"],
        base_url=params["base_url"],
    )
    model = params["model"]
    all_vectors: list[list[float]] = []

    try:
        for idx in range(0, len(texts), batch_size):
            batch = texts[idx : idx + batch_size]
            kwargs: dict[str, Any] = {"model": model, "input": batch}
            if _supports_dimensions_param(model):
                kwargs["dimensions"] = TARGET_EMBEDDING_DIMENSION
            resp = await client.embeddings.create(**kwargs)
            ordered = sorted(resp.data, key=lambda item: item.index)
            for item in ordered:
                if len(item.embedding) != TARGET_EMBEDDING_DIMENSION:
                    logger.warning(
                        f"Embedding dimension {len(item.embedding)} != {TARGET_EMBEDDING_DIMENSION}; "
                        "skipping vector storage and using full-text search."
                    )
                    return None
                all_vectors.append(list(item.embedding))
        return all_vectors
    except Exception as exc:
        logger.warning(
            f"Embedding generation failed for model '{model}' ({exc}); "
            "continuing with full-text indexing."
        )
        return None


async def generate_query_embedding(
    query: str, embeddings_config: Any
) -> Optional[List[float]]:
    """Generate a single embedding vector for a retrieval query."""
    vectors = await generate_embeddings([query], embeddings_config, batch_size=1)
    if not vectors:
        return None
    return vectors[0]
