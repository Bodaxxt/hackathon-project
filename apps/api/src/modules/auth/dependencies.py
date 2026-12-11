from uuid import UUID

import redis.asyncio as aioredis
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.db import get_db
from core.redis import get_redis_client
from modules.auth.models import User
from modules.auth.service import JwtPayload, decode_jwt_token
from shared.exceptions import AppError

bearer_scheme = HTTPBearer(auto_error=False)


async def get_current_token_payload(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    redis: aioredis.Redis = Depends(get_redis_client),
) -> JwtPayload:
    """Validate Bearer JWT access token and ensure it has not been blacklisted."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise AppError(
            message="Authentication credentials were not provided.",
            code="not_authenticated",
            status_code=401,
        )

    payload = decode_jwt_token(credentials.credentials)
    if payload["type"] != "access":
        raise AppError(
            message="Invalid access token type.",
            code="invalid_token",
            status_code=401,
        )

    is_blacklisted = await redis.get(f"jwt:blacklist:{payload['jti']}")
    if is_blacklisted is not None:
        raise AppError(
            message="Token has been revoked.",
            code="token_revoked",
            status_code=401,
        )

    return payload


async def get_current_user(
    payload: JwtPayload = Depends(get_current_token_payload),
    db: AsyncSession = Depends(get_db),
) -> User:
    """Load the authenticated User from the database."""
    result = await db.execute(select(User).where(User.id == UUID(payload["sub"])))
    user = result.scalar_one_or_none()
    if user is None:
        raise AppError(
            message="Authenticated user not found.",
            code="user_not_found",
            status_code=401,
        )
    return user


async def require_admin(
    current_user: User = Depends(get_current_user),
) -> User:
    """Enforce role == 'admin' on administrative endpoints."""
    if current_user.role != "admin":
        raise AppError(
            message="Admin privileges required.",
            code="forbidden",
            status_code=403,
        )
    return current_user
