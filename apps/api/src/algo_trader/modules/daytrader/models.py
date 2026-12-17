"""Stored day-trader runs (spec day_trader_design §7.3)."""

from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, CheckConstraint, DateTime, Identity, Index, Integer, String, Text
from sqlalchemy import func as sa_func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from algo_trader.db import Base


class DayTraderRun(Base):
    __tablename__ = "daytrader_runs"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    skill: Mapped[str] = mapped_column(String(32))
    action: Mapped[str] = mapped_column(String(32))
    inputs: Mapped[dict[str, Any]] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(String(16))
    exit_code: Mapped[int | None] = mapped_column(Integer)
    stdout: Mapped[str] = mapped_column(Text, server_default="")
    stderr: Mapped[str] = mapped_column(Text, server_default="")
    files_changed: Mapped[list[str]] = mapped_column(JSONB, server_default="[]")
    error: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=sa_func.now()
    )
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        CheckConstraint("status IN ('running', 'done', 'failed', 'timeout')", name="status"),
        Index("ix_daytrader_runs_skill_id", "skill", "id"),
    )
