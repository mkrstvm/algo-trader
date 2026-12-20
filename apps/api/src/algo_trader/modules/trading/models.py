"""Practice trading tables (Mock Trading Design §7.10). Money is BIGINT paise; symbols are NSE's.

`savings_entries` is a ledger that is never edited: each entry keeps the balance after it, and a
check keeps that balance at or above zero. Fills are recorded on the order.
"""

from datetime import datetime, time

from sqlalchemy import BigInteger, CheckConstraint, DateTime, ForeignKey, Integer, String, Time
from sqlalchemy.orm import Mapped, mapped_column

from algo_trader.db import Base


class Order(Base):
    __tablename__ = "orders"

    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    tradingsymbol: Mapped[str] = mapped_column(String(32))
    exchange: Mapped[str] = mapped_column(String(8), default="NSE")
    transaction_type: Mapped[str] = mapped_column(String(4))  # BUY, SELL
    product: Mapped[str] = mapped_column(String(3))  # CNC (Delivery), MIS (Intraday)
    order_type: Mapped[str] = mapped_column(String(6))  # MARKET, LIMIT, SL-M
    quantity: Mapped[int] = mapped_column(Integer)
    price_paise: Mapped[int | None] = mapped_column(BigInteger)  # the limit price
    trigger_paise: Mapped[int | None] = mapped_column(BigInteger)  # the stop's trigger
    # OPEN, TRIGGER PENDING, COMPLETE, CANCELLED, REJECTED
    status: Mapped[str] = mapped_column(String(16), index=True)
    status_message: Mapped[str | None] = mapped_column(String(160))
    tag: Mapped[str | None] = mapped_column(String(32))  # "Auto square-off"
    # The latest bar the app had when the order was placed: only later bars can fill it.
    placed_bar_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    blocked_paise: Mapped[int] = mapped_column(BigInteger, default=0)  # held for a waiting buy
    fill_paise: Mapped[int | None] = mapped_column(BigInteger)
    filled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    charges_paise: Mapped[int | None] = mapped_column(BigInteger)


class SavingsEntry(Base):
    __tablename__ = "savings_entries"
    __table_args__ = (CheckConstraint("balance_paise >= 0", name="balance_not_negative"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    kind: Mapped[str] = mapped_column(String(16))  # added, taken_out, buy, sell, charges
    words: Mapped[str] = mapped_column(String(80))  # "Bought 10 RELIANCE"
    amount_paise: Mapped[int] = mapped_column(BigInteger)  # + in, − out
    balance_paise: Mapped[int] = mapped_column(BigInteger)  # the balance after this entry
    order_id: Mapped[int | None] = mapped_column(ForeignKey("orders.id"))


class Holding(Base):
    """Shares held in one product, with the total cost of the buys that remain (not an average)."""

    __tablename__ = "holdings"
    __table_args__ = (
        CheckConstraint("shares >= 0", name="shares_not_negative"),
        CheckConstraint("cost_paise >= 0", name="cost_not_negative"),
    )

    tradingsymbol: Mapped[str] = mapped_column(String(32), primary_key=True)
    product: Mapped[str] = mapped_column(String(3), primary_key=True)
    shares: Mapped[int] = mapped_column(Integer, default=0)
    cost_paise: Mapped[int] = mapped_column(BigInteger, default=0)
    realised_paise: Mapped[int] = mapped_column(BigInteger, default=0)


class TradingSettings(Base):
    """One row (id 1). With no row, the defaults apply."""

    __tablename__ = "trading_settings"
    __table_args__ = (CheckConstraint("id = 1", name="one_row"),)

    id: Mapped[int] = mapped_column(primary_key=True, default=1)
    squareoff_at: Mapped[time] = mapped_column(Time)
