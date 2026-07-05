"""Raw asyncpg pool — no ORM. The schema contract is the DDL in spec.md §3 /
apps/api/migrations, so there are no ORM models to keep in sync with it."""

import json
from typing import Optional

import asyncpg

from settings import get_settings

_pool: Optional[asyncpg.Pool] = None


async def _register_jsonb_codec(conn: asyncpg.Connection) -> None:
    # asyncpg returns jsonb columns as raw text by default, not parsed
    # objects — without this, pipeline_trace.reasons comes back as a str.
    await conn.set_type_codec("jsonb", encoder=json.dumps, decoder=json.loads, schema="pg_catalog")


async def connect() -> None:
    global _pool
    if _pool is None:
        _pool = await asyncpg.create_pool(get_settings().database_url, init=_register_jsonb_codec)


async def disconnect() -> None:
    global _pool
    if _pool is not None:
        await _pool.close()
        _pool = None


def get_pool() -> asyncpg.Pool:
    if _pool is None:
        raise RuntimeError("DB pool not initialized — call connect() during app startup first")
    return _pool
