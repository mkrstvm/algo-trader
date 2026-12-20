"""The Savings account (Mock Trading Design §7.5): one account of practice money.

Every change to money, orders or holdings takes MONEY_LOCK first (lock_money), so two changes
can't both spend the same rupees. The balance is the ledger's last `balance_paise`; a check in
the database keeps it at or above zero.
"""

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from algo_trader.modules.trading.models import Order, SavingsEntry
from algo_trader.modules.trading.money import inr_paise

MONEY_LOCK = "algo_trader.money"
MIN_PAISE = 100  # ₹1
MAX_ADD_PAISE = 100 * 10_000_000 * 100  # ₹100 crore
WAITING = ("OPEN", "TRIGGER PENDING")


class TradingError(Exception):
    """A request the rules refuse: `status` is the HTTP status, `message` the words to show."""

    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.message = message


@dataclass(frozen=True)
class Balance:
    balance_paise: int
    blocked_paise: int  # held for waiting buys
    available_paise: int


@dataclass(frozen=True)
class Entry:
    id: int
    at: datetime
    kind: str
    words: str
    amount_paise: int
    balance_paise: int
    order_id: int | None


async def lock_money(session: AsyncSession) -> None:
    """Serialise changes to money, orders and holdings until this transaction ends."""
    await session.execute(text("SELECT pg_advisory_xact_lock(hashtext(:k))"), {"k": MONEY_LOCK})


async def _last_balance(session: AsyncSession) -> int:
    last = await session.scalar(
        select(SavingsEntry.balance_paise).order_by(SavingsEntry.id.desc()).limit(1)
    )
    return last or 0


async def balance(session: AsyncSession) -> Balance:
    total = await _last_balance(session)
    # SUM over BIGINT is NUMERIC in Postgres (a Decimal here): money stays int paise.
    blocked = int(
        await session.scalar(
            select(func.coalesce(func.sum(Order.blocked_paise), 0)).where(Order.status.in_(WAITING))
        )
        or 0
    )
    return Balance(total, blocked, total - blocked)


async def post(
    session: AsyncSession,
    kind: str,
    amount_paise: int,
    words: str,
    now: datetime,
    order_id: int | None = None,
) -> Entry:
    """Append one entry. The caller holds the lock and commits."""
    after = await _last_balance(session) + amount_paise
    if after < 0:
        raise TradingError(409, "Not enough money in Savings.")
    entry = SavingsEntry(
        at=now,
        kind=kind,
        words=words,
        amount_paise=amount_paise,
        balance_paise=after,
        order_id=order_id,
    )
    session.add(entry)
    await session.flush()
    return _entry(entry)


async def add_money(session: AsyncSession, amount_paise: int, now: datetime) -> Balance:
    if amount_paise < MIN_PAISE:
        raise TradingError(422, f"Add at least {inr_paise(MIN_PAISE)}.")
    if amount_paise > MAX_ADD_PAISE:
        raise TradingError(422, "Add at most ₹100 crore at a time.")
    await lock_money(session)
    await post(session, "added", amount_paise, "Added", now)
    out = await balance(session)
    await session.commit()
    return out


async def take_out(session: AsyncSession, amount_paise: int, now: datetime) -> Balance:
    if amount_paise < MIN_PAISE:
        raise TradingError(422, f"Take out at least {inr_paise(MIN_PAISE)}.")
    await lock_money(session)
    available = (await balance(session)).available_paise
    if amount_paise > available:
        raise TradingError(
            422, f"You can take out up to {inr_paise(available)}, your available money."
        )
    await post(session, "taken_out", -amount_paise, "Taken out", now)
    out = await balance(session)
    await session.commit()
    return out


def _entry(e: SavingsEntry) -> Entry:
    return Entry(e.id, e.at, e.kind, e.words, e.amount_paise, e.balance_paise, e.order_id)


async def entries(session: AsyncSession, *, before_id: int | None, limit: int) -> list[Entry]:
    """The history, newest first: up to `limit` entries older than `before_id`."""
    query = select(SavingsEntry).order_by(SavingsEntry.id.desc()).limit(limit)
    if before_id is not None:
        query = query.where(SavingsEntry.id < before_id)
    return [_entry(e) for e in (await session.scalars(query)).all()]
