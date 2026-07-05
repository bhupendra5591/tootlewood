"""csam report queue

Revision ID: cc05c74eb7b8
Revises: a88eff2bc348
Create Date: 2026-07-04 21:41:32.309567

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'cc05c74eb7b8'
down_revision: Union[str, Sequence[str], None] = 'a88eff2bc348'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema.

    csam_report_queue — access-restricted, separate from pipeline_trace (spec.md
    §3, architecture.md §9.1). Created with explicit human confirmation per
    CLAUDE.md. Retention period and the exact access-control policy are TBD with
    counsel before this table holds any real data — do not grant the
    application's general DB role broad SELECT on it, and never populate it
    with synthetic/test data that looks realistic.
    """
    op.execute("""
        CREATE TABLE csam_report_queue (
            id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            generation_id   UUID REFERENCES generations(id),
            trace_id        UUID NOT NULL,
            detected_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
            status          TEXT NOT NULL DEFAULT 'pending_review',  -- pending_review|reported|closed
            created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
        )
    """)

    # Lock this table down by default: revoke from PUBLIC so future roles don't
    # inherit access implicitly, then grant only what the app strictly needs
    # (INSERT, to record a detection) until counsel defines the read/report path.
    op.execute("REVOKE ALL ON csam_report_queue FROM PUBLIC")


def downgrade() -> None:
    """Downgrade schema."""
    op.execute("DROP TABLE IF EXISTS csam_report_queue")
