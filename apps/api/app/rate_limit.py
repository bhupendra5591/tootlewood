"""In-memory fixed-window rate limiter (architecture.md §8: "cheap to add via
FastAPI middleware, expensive to bolt on after abuse happens"). Per-process
only — fine for the single-instance MVP; move to a Redis-backed counter before
running more than one API replica."""

import time
from collections import defaultdict

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware

from settings import get_settings


class RateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(self, app):
        super().__init__(app)
        self._window_start: dict[str, float] = defaultdict(float)
        self._request_count: dict[str, int] = defaultdict(int)

    async def dispatch(self, request: Request, call_next) -> Response:
        limit = get_settings().rate_limit_per_minute
        key = request.client.host if request.client else "unknown"
        now = time.monotonic()

        if now - self._window_start[key] >= 60:
            self._window_start[key] = now
            self._request_count[key] = 0

        self._request_count[key] += 1
        if self._request_count[key] > limit:
            return Response(content="Rate limit exceeded", status_code=429)

        return await call_next(request)
