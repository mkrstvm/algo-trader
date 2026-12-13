"""Price cache (spec §5.2). Prices are floats for analysis in Phase 0."""

from datetime import date

from sqlalchemy import BigInteger, Date, Double, String
from sqlalchemy.orm import Mapped, mapped_column

from algo_trader.db import Base


class DailyBar(Base):
    __tablename__ = "daily_bars"

    source: Mapped[str] = mapped_column(String(32), primary_key=True)
    symbol: Mapped[str] = mapped_column(String(32), primary_key=True)
    date: Mapped[date] = mapped_column(Date, primary_key=True)
    open: Mapped[float] = mapped_column(Double)
    high: Mapped[float] = mapped_column(Double)
    low: Mapped[float] = mapped_column(Double)
    close: Mapped[float] = mapped_column(Double)
    adj_close: Mapped[float] = mapped_column(Double)
    volume: Mapped[int] = mapped_column(BigInteger)
