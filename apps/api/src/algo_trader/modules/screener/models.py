"""Stored screen runs and their picks (spec §5.3)."""

from datetime import date, datetime
from typing import Any

from sqlalchemy import BigInteger, Date, DateTime, Double, ForeignKey, Identity, Index, String
from sqlalchemy import func as sa_func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from algo_trader.db import Base


class ScreenRun(Base):
    __tablename__ = "screen_runs"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    strategy_id: Mapped[str] = mapped_column(String(64))
    params: Mapped[dict[str, Any]] = mapped_column(JSONB)
    as_of: Mapped[date] = mapped_column(Date)
    data_source: Mapped[str] = mapped_column(String(32))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=sa_func.now()
    )
    picks: Mapped[list["ScreenPick"]] = relationship(
        order_by="ScreenPick.rank", cascade="all, delete-orphan", lazy="selectin"
    )

    __table_args__ = (Index("ix_screen_runs_strategy_as_of", "strategy_id", "as_of"),)


class ScreenPick(Base):
    __tablename__ = "screen_picks"

    run_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("screen_runs.id", ondelete="CASCADE"), primary_key=True
    )
    rank: Mapped[int] = mapped_column(primary_key=True)
    symbol: Mapped[str] = mapped_column(String(32))
    score: Mapped[float] = mapped_column(Double)
    price: Mapped[float] = mapped_column(Double)  # raw close on as_of, for display
    metrics: Mapped[dict[str, float]] = mapped_column(JSONB)
    reasons: Mapped[list[str]] = mapped_column(JSONB)
