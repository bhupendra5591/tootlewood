"""Raw asyncpg pool — no ORM. The schema contract is the DDL in spec.md §3 /
apps/api/migrations, so there are no ORM models to keep in sync with it."""

from typing import Optional

import asyncpg

from settings import get_settings

_pool: Optional[asyncpg.Pool] = None


async def connect() -> None:
    global _pool
    if _pool is None:
        _pool = await asyncpg.create_pool(get_settings().database_url)


async def disconnect() -> None:
    global _pool
    if _pool is not None:
        await _pool.close()
        _pool = None


def get_pool() -> asyncpg.Pool:
    if _pool is None:
        raise RuntimeError("DB pool not initialized — call connect() during app startup first")
    return _pool
