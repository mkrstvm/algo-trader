"""Stored backtests (spec §5.3)."""

from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Date,
    DateTime,
    Double,
    ForeignKey,
    Identity,
    String,
    Text,
)
from sqlalchemy import func as sa_func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from algo_trader.db import Base


class BacktestRun(Base):
    __tablename__ = "backtest_runs"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    strategy_id: Mapped[str] = mapped_column(String(64))
    params: Mapped[dict[str, Any]] = mapped_column(JSONB)
    start: Mapped[date] = mapped_column(Date)
    end: Mapped[date] = mapped_column(Date)
    rebalance: Mapped[str] = mapped_column(String(16), server_default="monthly")
    status: Mapped[str] = mapped_column(String(16))
    summary: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    error: Mapped[str | None] = mapped_column(Text)
    data_source: Mapped[str] = mapped_column(String(32))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=sa_func.now()
    )
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    periods: Mapped[list["BacktestPeriod"]] = relationship(
        order_by="BacktestPeriod.as_of", cascade="all, delete-orphan", lazy="selectin"
    )

    __table_args__ = (CheckConstraint("status IN ('running', 'done', 'failed')", name="status"),)


class BacktestPeriod(Base):
    __tablename__ = "backtest_periods"

    run_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("backtest_runs.id", ondelete="CASCADE"), primary_key=True
    )
    as_of: Mapped[date] = mapped_column(Date, primary_key=True)
    exit_date: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(8))  # closed | open | cash
    picks: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    pick_return: Mapped[float | None] = mapped_column(Double)
    benchmark_return: Mapped[float | None] = mapped_column(Double)
