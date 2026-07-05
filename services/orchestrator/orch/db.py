"""Raw asyncpg pool, mirroring apps/api/app/db.py — no ORM, the schema
contract is the DDL in spec.md §3 / apps/api/migrations."""

import json
from typing import Optional

import asyncpg

from settings import get_settings

_pool: Optional[asyncpg.Pool] = None


async def connect() -> None:
    # Always creates a fresh pool — asyncpg pools are bound to the event loop
    # they're created in, and each Celery task runs its own asyncio.run(),
    # i.e. its own event loop. Caching the pool across tasks (as apps/api does
    # safely, since it has one long-lived loop) corrupts the connection
    # protocol state on the second task ("another operation is in progress").
    global _pool
    _pool = await asyncpg.create_pool(get_settings().database_url)


async def disconnect() -> None:
    global _pool
    if _pool is not None:
        await _pool.close()
        _pool = None


def get_pool() -> asyncpg.Pool:
    if _pool is None:
        raise RuntimeError("DB pool not initialized — call connect() first")
    return _pool


async def load_generation(generation_id: str) -> asyncpg.Record:
    row = await get_pool().fetchrow("SELECT * FROM generations WHERE id = $1", generation_id)
    if row is None:
        raise ValueError(f"generation {generation_id} not found")
    return row


async def persist_stage_results(generation_id: str, trace_id: str, stage_results: list[dict]) -> None:
    async with get_pool().acquire() as conn:
        async with conn.transaction():
            for result in stage_results:
                await conn.execute(
                    """
                    INSERT INTO pipeline_trace
                        (generation_id, trace_id, stage, success, verdict, confidence,
                         reasons, model_version, seed, retry_count)
                    VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10)
                    """,
                    generation_id,
                    trace_id,
                    result["stage"],
                    result["success"],
                    result["verdict"],
                    result["confidence"],
                    json.dumps(result["reasons"]),
                    result["model_version"],
                    result["seed"],
                    result["retry_count"],
                )


async def persist_scenes(generation_id: str, story: dict, assets: list[dict]) -> None:
    """Writes the generated per-scene assets to `scenes` — StageResult.output
    (where asset_url/quality_score/render_source live) isn't persisted to
    pipeline_trace, so this is currently the only durable record of what got
    generated for a job."""
    assets_by_order = {asset["scene_order"]: asset for asset in assets}
    async with get_pool().acquire() as conn:
        async with conn.transaction():
            for order, scene in enumerate(story["scenes"]):
                asset = assets_by_order.get(order, {})
                await conn.execute(
                    """
                    INSERT INTO scenes
                        (generation_id, scene_order, description, duration_seconds,
                         dialogue, asset_url, quality_score, render_source)
                    VALUES ($1, $2, $3, $4, $5, $6, $7, $8)
                    """,
                    generation_id,
                    order,
                    scene["description"],
                    scene["duration_seconds"],
                    scene.get("dialogue"),
                    asset.get("asset_url"),
                    asset.get("quality_score"),
                    asset.get("render_source"),
                )


async def finalize_generation(generation_id: str, status: str, prompt_rewritten: Optional[str]) -> None:
    await get_pool().execute(
        """
        UPDATE generations
        SET status = $2, prompt_rewritten = $3, updated_at = now()
        WHERE id = $1
        """,
        generation_id,
        status,
        prompt_rewritten,
    )
