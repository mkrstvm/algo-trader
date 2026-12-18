"""Price cache (spec §5.2) and delayed 1-minute prices (Mock Trading Design §7.2).

Prices are floats: market data, not money.
"""

from datetime import date, datetime

from sqlalchemy import BigInteger, Date, DateTime, Double, String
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


class IntradayBar(Base):
    """1-minute bars, kept for 7 days. Symbols are NSE symbols ("RELIANCE")."""

    __tablename__ = "intraday_bars"

    source: Mapped[str] = mapped_column(String(32), primary_key=True)
    symbol: Mapped[str] = mapped_column(String(32), primary_key=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), primary_key=True, index=True)
    open: Mapped[float] = mapped_column(Double)
    high: Mapped[float] = mapped_column(Double)
    low: Mapped[float] = mapped_column(Double)
    close: Mapped[float] = mapped_column(Double)
    volume: Mapped[int] = mapped_column(BigInteger)


class Quote(Base):
    """Each stock's latest price, from its latest session's 1-minute bars."""

    __tablename__ = "quotes"

    symbol: Mapped[str] = mapped_column(String(32), primary_key=True)
    source: Mapped[str] = mapped_column(String(32))
    price: Mapped[float] = mapped_column(Double)
    open: Mapped[float] = mapped_column(Double)
    high: Mapped[float] = mapped_column(Double)
    low: Mapped[float] = mapped_column(Double)
    volume: Mapped[int] = mapped_column(BigInteger)
    bar_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))  # the latest bar's start
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
