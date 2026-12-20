"""Practice broker: orders, savings_entries, holdings, trading_settings.

Revision ID: 0009_practice_broker
Revises: 0008_watchlists
Create Date: 2026-12-20
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0009_practice_broker"
down_revision: str | None = "0008_watchlists"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "orders",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("tradingsymbol", sa.String(32), nullable=False),
        sa.Column("exchange", sa.String(8), nullable=False),
        sa.Column("transaction_type", sa.String(4), nullable=False),
        sa.Column("product", sa.String(3), nullable=False),
        sa.Column("order_type", sa.String(6), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("price_paise", sa.BigInteger(), nullable=True),
        sa.Column("trigger_paise", sa.BigInteger(), nullable=True),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("status_message", sa.String(160), nullable=True),
        sa.Column("tag", sa.String(32), nullable=True),
        sa.Column("placed_bar_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("blocked_paise", sa.BigInteger(), nullable=False),
        sa.Column("fill_paise", sa.BigInteger(), nullable=True),
        sa.Column("filled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("charges_paise", sa.BigInteger(), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_orders")),
    )
    op.create_index(op.f("ix_orders_status"), "orders", ["status"])
    op.create_table(
        "savings_entries",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("words", sa.String(80), nullable=False),
        sa.Column("amount_paise", sa.BigInteger(), nullable=False),
        sa.Column("balance_paise", sa.BigInteger(), nullable=False),
        sa.Column("order_id", sa.Integer(), nullable=True),
        sa.CheckConstraint(
            "balance_paise >= 0", name=op.f("ck_savings_entries_balance_not_negative")
        ),
        sa.ForeignKeyConstraint(
            ["order_id"], ["orders.id"], name=op.f("fk_savings_entries_order_id_orders")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_savings_entries")),
    )
    op.create_table(
        "holdings",
        sa.Column("tradingsymbol", sa.String(32), nullable=False),
        sa.Column("product", sa.String(3), nullable=False),
        sa.Column("shares", sa.Integer(), nullable=False),
        sa.Column("cost_paise", sa.BigInteger(), nullable=False),
        sa.Column("realised_paise", sa.BigInteger(), nullable=False),
        sa.CheckConstraint("shares >= 0", name=op.f("ck_holdings_shares_not_negative")),
        sa.CheckConstraint("cost_paise >= 0", name=op.f("ck_holdings_cost_not_negative")),
        sa.PrimaryKeyConstraint("tradingsymbol", "product", name=op.f("pk_holdings")),
    )
    op.create_table(
        "trading_settings",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("squareoff_at", sa.Time(), nullable=False),
        sa.CheckConstraint("id = 1", name=op.f("ck_trading_settings_one_row")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_trading_settings")),
    )


def downgrade() -> None:
    op.drop_table("trading_settings")
    op.drop_table("holdings")
    op.drop_table("savings_entries")
    op.drop_index(op.f("ix_orders_status"), table_name="orders")
    op.drop_table("orders")
