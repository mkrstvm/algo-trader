"""Waiting orders, the intraday square-off and the close (Mock Trading Design §7.6).

A waiting order fills only on 1-minute bars from its own session: the first trading day (a day
with a Nifty 50 bar) from the day it was placed, or the next day when it was placed at or after
3:30 pm or on a weekend. Bars from before it was placed never fill it, and bars from a later
session never do either: at that session's close the order is cancelled.

The square-off and the close act only on a price fetch made after their moment, so the last
minutes' bars are never missed. All three functions are safe to repeat.
"""

import logging
from collections.abc import Callable
from datetime import date, datetime, time, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from algo_trader.modules.market import universe
from algo_trader.modules.market.quotes import (
    IST,
    MinuteBar,
    last_close_on,
    last_fetched,
    load_quotes,
    minute_bars_after,
    trading_days,
    utcnow,
)
from algo_trader.modules.trading import settings as trading_settings
from algo_trader.modules.trading.models import Holding, Order
from algo_trader.modules.trading.money import to_paise
from algo_trader.modules.trading.orders import MARKET_CLOSE, fill
from algo_trader.modules.trading.savings import WAITING, lock_money

log = logging.getLogger(__name__)

CLOSE_AT = time(15, 35)  # waiting orders are cancelled from here, once prices after it are in
SQUAREOFF_TAG = "Auto square-off"


def _start_day(created_at: datetime) -> date:
    """The first day whose bars may fill an order placed at `created_at`."""
    t = created_at.astimezone(IST)
    if t.weekday() < 5 and t.time() < MARKET_CLOSE:
        return t.date()
    return t.date() + timedelta(days=1)


def _session_day(order: Order, days: list[date]) -> date | None:
    """The order's session: the first trading day from its start day, once there is one."""
    start = _start_day(order.created_at)
    return next((d for d in days if d >= start), None)


async def _waiting(session: AsyncSession, product: str | None = None) -> list[Order]:
    query = select(Order).where(Order.status.in_(WAITING)).order_by(Order.id)
    if product is not None:
        query = query.where(Order.product == product)
    return list((await session.scalars(query)).all())


def _cancel(order: Order, why: str) -> None:
    order.status = "CANCELLED"
    order.status_message = why
    order.blocked_paise = 0


def _first_fill(order: Order, bars: list[MinuteBar]) -> tuple[int, datetime] | None:
    """The price and bar time of the order's first fill. A bar that gaps past the order's price
    fills at its open, not at the price (§7.6)."""
    buy = order.transaction_type == "BUY"
    limit, trigger = order.price_paise, order.trigger_paise
    for b in bars:
        open_ = to_paise(b.open)
        if order.order_type == "MARKET":
            return open_, b.at
        if order.order_type == "LIMIT" and limit is not None:
            if buy and to_paise(b.low) <= limit:
                return min(limit, open_), b.at
            if not buy and to_paise(b.high) >= limit:
                return max(limit, open_), b.at
        if order.order_type == "SL-M" and trigger is not None and to_paise(b.low) <= trigger:
            return min(trigger, open_), b.at
    return None


async def check_waiting(session: AsyncSession, source_id: str, now: datetime) -> list[int]:
    """Fill the waiting orders that new bars meet; returns the filled order ids."""
    await lock_money(session)
    orders = await _waiting(session)
    if not orders:
        await session.commit()
        return []
    days = await trading_days(session, source_id)
    squareoff = await trading_settings.squareoff_at(session)
    sessions = [(o, _session_day(o, days)) for o in orders]
    due = [(o, d) for o, d in sessions if d is not None]
    after: dict[str, datetime] = {}
    for o, _ in due:
        after[o.tradingsymbol] = min(after.get(o.tradingsymbol, o.placed_bar_at), o.placed_bar_at)
    bars = await minute_bars_after(session, source_id, after)

    filled: list[int] = []
    for o, day in due:
        eligible = [
            b
            for b in bars[o.tradingsymbol]
            if b.at > o.placed_bar_at
            and b.at.astimezone(IST).date() == day
            and (o.product != "MIS" or b.at.astimezone(IST).time() < squareoff)
        ]
        found = _first_fill(o, eligible)
        if found is None:
            continue
        price, at = found
        if await fill(session, o, price, at, now) == "COMPLETE":
            filled.append(o.id)
    await session.commit()
    return filled


async def _latest_price(
    session: AsyncSession, source_id: str, daily_source_id: str, symbol: str, day: date
) -> int | None:
    """The last price from a day's session (stale is fine); else that day's official close."""
    last = await last_close_on(session, source_id, symbol, day)
    if last is not None:
        return to_paise(last)
    q = (await load_quotes(session, daily_source_id, [symbol]))[symbol]
    if q.kind == "close" and q.close_date == day and q.price is not None:
        return to_paise(q.price)
    return None


async def square_off(
    session: AsyncSession,
    source_id: str,
    daily_source_id: str,
    now: datetime,
    squareoff_at: time,
) -> None:
    """Cancel waiting intraday orders and sell intraday shares, once a day's square-off time has
    passed and a price fetch has come in after it. A missed day is caught up at once."""
    await lock_money(session)
    days = await trading_days(session, source_id)
    fetched = await last_fetched(session, universe.BENCHMARK)

    def due(day: date) -> bool:
        moment = datetime.combine(day, squareoff_at, IST)
        return now >= moment and fetched is not None and fetched >= moment

    for o in await _waiting(session, "MIS"):
        day = _session_day(o, days)
        if day is not None and due(day):
            _cancel(o, "Cancelled at the intraday square-off")

    held = await session.scalars(
        select(Holding)
        .where(Holding.product == "MIS", Holding.shares > 0)
        .order_by(Holding.tradingsymbol)
    )
    for h in held.all():
        bought = await session.scalar(
            select(func.max(Order.filled_at)).where(
                Order.tradingsymbol == h.tradingsymbol,
                Order.product == "MIS",
                Order.transaction_type == "BUY",
                Order.status == "COMPLETE",
            )
        )
        if bought is None or not due(bought.astimezone(IST).date()):
            continue
        day = bought.astimezone(IST).date()
        price = await _latest_price(session, source_id, daily_source_id, h.tradingsymbol, day)
        if price is None:
            log.warning("square-off: no price for %s on %s", h.tradingsymbol, day)
            continue
        sale = Order(
            created_at=now,
            tradingsymbol=h.tradingsymbol,
            exchange="NSE",
            transaction_type="SELL",
            product="MIS",
            order_type="MARKET",
            quantity=h.shares,
            status="OPEN",
            tag=SQUAREOFF_TAG,
            placed_bar_at=now,
        )
        session.add(sale)
        await session.flush()
        if await fill(session, sale, price, now, now) != "COMPLETE":
            log.warning(
                "square-off: %s could not be sold: %s", h.tradingsymbol, sale.status_message
            )
            await session.delete(sale)  # not one rejected order per minute
            await session.flush()
    await session.commit()


async def close_day(session: AsyncSession, source_id: str, now: datetime) -> None:
    """Cancel waiting orders whose session has closed (3:35 pm, once later prices are in)."""
    await lock_money(session)
    days = await trading_days(session, source_id)
    fetched = await last_fetched(session, universe.BENCHMARK)
    for o in await _waiting(session):
        day = _session_day(o, days)
        if day is None:
            continue
        moment = datetime.combine(day, CLOSE_AT, IST)
        if now >= moment and fetched is not None and fetched >= moment:
            _cancel(o, "Cancelled at market close")
    await session.commit()


async def trading_symbols(session: AsyncSession) -> list[str]:
    """Held stocks first, then stocks in waiting orders: the prices job fetches them first."""
    held = await session.scalars(
        select(Holding.tradingsymbol).where(Holding.shares > 0).order_by(Holding.tradingsymbol)
    )
    waiting = await session.scalars(
        select(Order.tradingsymbol).where(Order.status.in_(WAITING)).order_by(Order.id)
    )
    return list(dict.fromkeys([*held.all(), *waiting.all()]))


class BrokerJob:
    """The every-minute tick: fill waiting orders, then the square-off, then the close."""

    def __init__(
        self,
        sessionmaker: async_sessionmaker[AsyncSession],
        source_id: str,
        daily_source_id: str,
        *,
        clock: Callable[[], datetime] = utcnow,
    ) -> None:
        self.sessionmaker = sessionmaker
        self.source_id = source_id
        self.daily_source_id = daily_source_id
        self.clock = clock

    async def tick(self) -> None:
        # Each step checks its own moment, so a tick after a sleep catches up and a repeat is idle.
        now = self.clock()
        try:
            async with self.sessionmaker() as session:
                await check_waiting(session, self.source_id, now)
            async with self.sessionmaker() as session:
                at = await trading_settings.squareoff_at(session)
                await square_off(session, self.source_id, self.daily_source_id, now, at)
            async with self.sessionmaker() as session:
                await close_day(session, self.source_id, now)
        except Exception:
            log.exception("broker: tick failed")
