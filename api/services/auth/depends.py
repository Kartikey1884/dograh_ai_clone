from typing import Annotated

from fastapi import Header, HTTPException, Query, WebSocket
from loguru import logger

from api.db import db_client
from api.db.models import UserModel
from api.utils.auth import decode_jwt_token


async def get_user(
    authorization: Annotated[str | None, Header()] = None,
    x_api_key: Annotated[str | None, Header(alias="X-API-Key")] = None,
) -> UserModel:
    if x_api_key:
        return await _handle_api_key_auth(x_api_key)
    return await _handle_oss_auth(authorization)


async def _handle_oss_auth(authorization: str | None) -> UserModel:
    """Validate JWT tokens issued by the email/password auth flow."""
    if not authorization:
        raise HTTPException(status_code=401, detail="Authorization header required")

    token = (
        authorization.replace("Bearer ", "")
        if authorization.startswith("Bearer ")
        else authorization
    )

    if not token:
        raise HTTPException(status_code=401, detail="Invalid authorization token")

    try:
        payload = decode_jwt_token(token)
        user = await db_client.get_user_by_id(int(payload["sub"]))
        if user:
            return user
        raise HTTPException(status_code=401, detail="User not found")
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid or expired token")


async def _handle_api_key_auth(api_key: str) -> UserModel:
    """Handle authentication via X-API-Key header."""
    api_key_model = await db_client.validate_api_key(api_key)

    if not api_key_model:
        raise HTTPException(status_code=401, detail="Invalid or expired API key")

    if not api_key_model.created_by:
        raise HTTPException(status_code=401, detail="API key has no associated user")

    user = await db_client.get_user_by_id(api_key_model.created_by)
    if not user:
        raise HTTPException(status_code=401, detail="API key owner not found")

    user.selected_organization_id = api_key_model.organization_id

    logger.debug(
        f"Authenticated via API key: {api_key_model.key_prefix}... "
        f"(user_id={user.id}, org_id={api_key_model.organization_id})"
    )

    return user


async def get_superuser(
    authorization: Annotated[str | None, Header()] = None,
    x_api_key: Annotated[str | None, Header(alias="X-API-Key")] = None,
) -> UserModel:
    user = await get_user(authorization, x_api_key)

    if not user.is_superuser:
        raise HTTPException(
            status_code=403, detail="Access denied. Superuser privileges required."
        )

    return user


async def get_user_ws(
    websocket: WebSocket,
    token: str = Query(None),
    api_key: str = Query(None, alias="api_key"),
) -> UserModel:
    """WebSocket authentication dependency using token or api_key query params."""
    if not token and not api_key:
        await websocket.close(code=1008, reason="Missing authentication token")
        raise HTTPException(status_code=401, detail="Missing authentication token")

    try:
        if api_key:
            user = await get_user(None, api_key)
        else:
            user = await get_user(f"Bearer {token}", None)
        return user
    except HTTPException as e:
        await websocket.close(code=1008, reason=e.detail)
        raise
