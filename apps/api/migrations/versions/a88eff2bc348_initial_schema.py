"""initial schema

Revision ID: a88eff2bc348
Revises: 
Create Date: 2026-07-04 21:40:08.545009

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a88eff2bc348'
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema. DDL is copied verbatim from spec.md §3 — the schema
    contract is the source of truth; this migration must not drift from it."""
    op.execute("CREATE EXTENSION IF NOT EXISTS pgcrypto")

    op.execute("""
        CREATE TABLE users (
            id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            email           TEXT UNIQUE NOT NULL,
            role            TEXT NOT NULL DEFAULT 'user',  -- user|admin
            created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
        )
    """)

    op.execute("""
        CREATE TABLE generations (
            id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            user_id         UUID NOT NULL REFERENCES users(id),
            idempotency_key TEXT NOT NULL,
            prompt_raw      TEXT NOT NULL,
            prompt_rewritten TEXT,                     -- never set on zero-tolerance blocks
            audience        TEXT NOT NULL DEFAULT 'general',
            status          TEXT NOT NULL DEFAULT 'queued',  -- queued|processing|complete|blocked|flagged|failed
            trace_id        UUID NOT NULL,
            created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
            UNIQUE (user_id, idempotency_key)
        )
    """)

    op.execute("""
        CREATE TABLE scenes (
            id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            generation_id   UUID NOT NULL REFERENCES generations(id) ON DELETE CASCADE,
            scene_order     INT NOT NULL,
            description     TEXT NOT NULL,
            duration_seconds INT NOT NULL,
            dialogue        TEXT,
            asset_url       TEXT,
            asset_version   INT NOT NULL DEFAULT 1,
            quality_score   NUMERIC(3,2),
            render_source   TEXT,   -- 'stock_assembly' | 'local_diffusion' | 'blender' | 'storyboard_fallback'
            created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
        )
    """)

    op.execute("""
        CREATE TABLE pipeline_trace (
            id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            generation_id   UUID NOT NULL REFERENCES generations(id) ON DELETE CASCADE,
            trace_id        UUID NOT NULL,
            stage           TEXT NOT NULL,
            success         BOOLEAN NOT NULL,
            verdict         TEXT,
            confidence      NUMERIC(3,2),
            reasons         JSONB NOT NULL DEFAULT '[]',
            model_version   TEXT,
            seed            INT,
            retry_count     INT NOT NULL DEFAULT 0,
            created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
        )
    """)

    op.execute("CREATE INDEX idx_generations_user_id ON generations(user_id)")
    op.execute("CREATE INDEX idx_generations_status ON generations(status)")
    op.execute("CREATE INDEX idx_pipeline_trace_generation_id ON pipeline_trace(generation_id)")
    op.execute("CREATE INDEX idx_scenes_generation_id ON scenes(generation_id)")
    op.execute("CREATE INDEX idx_pipeline_trace_reasons_gin ON pipeline_trace USING GIN (reasons)")

    # csam_report_queue (spec.md §3) is intentionally NOT created by this
    # migration — CLAUDE.md requires explicit human confirmation before
    # touching that table's schema/migrations. Add it in its own migration
    # once that confirmation is obtained.


def downgrade() -> None:
    """Downgrade schema."""
    op.execute("DROP INDEX IF EXISTS idx_pipeline_trace_reasons_gin")
    op.execute("DROP INDEX IF EXISTS idx_scenes_generation_id")
    op.execute("DROP INDEX IF EXISTS idx_pipeline_trace_generation_id")
    op.execute("DROP INDEX IF EXISTS idx_generations_status")
    op.execute("DROP INDEX IF EXISTS idx_generations_user_id")
    op.execute("DROP TABLE IF EXISTS pipeline_trace")
    op.execute("DROP TABLE IF EXISTS scenes")
    op.execute("DROP TABLE IF EXISTS generations")
    op.execute("DROP TABLE IF EXISTS users")
