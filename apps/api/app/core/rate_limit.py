"""Fixed-window rate limiting.

Uses Redis (INCR + EXPIRE) when available so limits are shared across
API replicas; falls back to an in-process store for development/tests.
Auth endpoints get a stricter limit to slow credential stuffing.
"""
import time
from collections import defaultdict
from threading import Lock

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

from app.core.config import get_settings
from app.core.errors import RateLimitedError


class _MemoryCounter:
    def __init__(self) -> None:
        self._counts: dict[str, tuple[int, float]] = defaultdict(lambda: (0, 0.0))
        self._lock = Lock()

    def incr(self, key: str, window_seconds: int) -> int:
        now = time.monotonic()
        with self._lock:
            count, window_start = self._counts[key]
            if now - window_start >= window_seconds:
                count, window_start = 0, now
            count += 1
            self._counts[key] = (count, window_start)
            return count


class RateLimiter:
    def __init__(self) -> None:
        self._memory = _MemoryCounter()
        self._redis = None
        self._redis_checked = False

    def _get_redis(self):
        if self._redis_checked:
            return self._redis
        self._redis_checked = True
        settings = get_settings()
        try:
            import redis

            client = redis.Redis.from_url(settings.redis_url, socket_connect_timeout=1)
            client.ping()
            self._redis = client
        except Exception:
            self._redis = None
        return self._redis

    def hit(self, key: str, limit: int, window_seconds: int) -> bool:
        """Record a hit; return True if within the limit."""
        redis_client = self._get_redis()
        if redis_client is not None:
            try:
                bucket = f"ratelimit:{key}:{int(time.time()) // window_seconds}"
                pipe = redis_client.pipeline()
                pipe.incr(bucket)
                pipe.expire(bucket, window_seconds + 1)
                count = pipe.execute()[0]
                return int(count) <= limit
            except Exception:
                pass  # fall through to memory on redis failure
        return self._memory.incr(key, window_seconds) <= limit


rate_limiter = RateLimiter()


class RateLimitMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        settings = get_settings()
        if not settings.rate_limit_enabled or request.method == "OPTIONS":
            return await call_next(request)
        client_ip = request.client.host if request.client else "unknown"
        path = request.url.path
        if path.startswith(f"{settings.api_v1_prefix}/auth"):
            allowed = rate_limiter.hit(
                f"auth:{client_ip}",
                settings.auth_rate_limit_requests,
                settings.auth_rate_limit_window_seconds,
            )
        else:
            allowed = rate_limiter.hit(
                f"api:{client_ip}",
                settings.rate_limit_requests,
                settings.rate_limit_window_seconds,
            )
        if not allowed:
            err = RateLimitedError("Too many requests, please slow down")
            return JSONResponse(status_code=err.status_code, content=err.to_payload())
        return await call_next(request)
