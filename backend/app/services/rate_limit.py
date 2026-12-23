from __future__ import annotations

import logging
import time
from collections import defaultdict

import redis.asyncio as aioredis

from ..config import get_settings

logger = logging.getLogger("audiocoach.ratelimit")

_memory_cooldowns: dict[str, float] = {}
_memory_windows: dict[str, list[float]] = defaultdict(list)


def clear_memory_limits() -> None:
    """Clear in-memory rate-limit state (useful in tests)."""
    _memory_cooldowns.clear()
    _memory_windows.clear()


async def _get_redis_client():
    settings = get_settings()
    if not settings.redis_url:
        return None
    try:
        client = aioredis.from_url(settings.redis_url, socket_connect_timeout=1.0, socket_timeout=1.0)
        return client
    except Exception:
        return None


async def check_and_set_cooldown(key: str, cooldown_seconds: int) -> bool:
    """Return True if action is allowed (and arm cooldown), False if still cooling down."""
    if cooldown_seconds <= 0:
        return True

    namespaced = f"rl:cd:{key}"
    client = await _get_redis_client()
    if client is not None:
        try:
            acquired = await client.set(namespaced, "1", ex=cooldown_seconds, nx=True)
            return bool(acquired)
        except Exception:
            logger.debug("Redis unavailable for cooldown check; using in-memory fallback.")
        finally:
            try:
                await client.aclose()
            except Exception:
                pass

    now = time.monotonic()
    expires_at = _memory_cooldowns.get(namespaced, 0.0)
    if expires_at > now:
        return False
    _memory_cooldowns[namespaced] = now + cooldown_seconds
    return True


async def check_rate_limit(key: str, max_requests: int, window_seconds: int) -> bool:
    """Return True if within limit, False if rate limit exceeded."""
    if max_requests <= 0 or window_seconds <= 0:
        return True

    namespaced = f"rl:win:{key}"
    client = await _get_redis_client()
    if client is not None:
        try:
            count = await client.incr(namespaced)
            if count == 1:
                await client.expire(namespaced, window_seconds)
            return count <= max_requests
        except Exception:
            logger.debug("Redis unavailable for rate-limit check; using in-memory fallback.")
        finally:
            try:
                await client.aclose()
            except Exception:
                pass

    now = time.monotonic()
    cutoff = now - window_seconds
    bucket = [ts for ts in _memory_windows.get(namespaced, []) if ts > cutoff]
    if len(bucket) >= max_requests:
        _memory_windows[namespaced] = bucket
        return False
    bucket.append(now)
    _memory_windows[namespaced] = bucket
    return True
