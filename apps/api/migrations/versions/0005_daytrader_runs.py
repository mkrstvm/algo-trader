"""Day trader runs: daytrader_runs.

Revision ID: 0005_daytrader_runs
Revises: 0004_backtests
Create Date: 2026-12-17
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0005_daytrader_runs"
down_revision: str | None = "0004_backtests"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "daytrader_runs",
        sa.Column("id", sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column("skill", sa.String(32), nullable=False),
        sa.Column("action", sa.String(32), nullable=False),
        sa.Column("inputs", postgresql.JSONB(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("exit_code", sa.Integer(), nullable=True),
        sa.Column("stdout", sa.Text(), server_default="", nullable=False),
        sa.Column("stderr", sa.Text(), server_default="", nullable=False),
        sa.Column("files_changed", postgresql.JSONB(), server_default="[]", nullable=False),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column(
            "started_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('running', 'done', 'failed', 'timeout')",
            name=op.f("ck_daytrader_runs_status"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_daytrader_runs")),
    )
    op.create_index("ix_daytrader_runs_skill_id", "daytrader_runs", ["skill", "id"])


def downgrade() -> None:
    op.drop_index("ix_daytrader_runs_skill_id", table_name="daytrader_runs")
    op.drop_table("daytrader_runs")
