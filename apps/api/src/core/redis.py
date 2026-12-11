from functools import lru_cache

import redis.asyncio as aioredis

from core.config import get_settings


@lru_cache(maxsize=1)
def get_redis_client() -> aioredis.Redis:
    """Return a shared async Redis client."""
    settings = get_settings()
    client: aioredis.Redis = aioredis.Redis.from_url(settings.redis_url, decode_responses=True)
    return client
