"""Portfolio, today's P&L and the day-by-day P&L (Mock Trading Design §7.7). Money is paise.

One formula gives a stock's P&L on a day D, with the previous trading day P:

    (shares at D's close x close(D) + money from D's sells)
      − (shares at P's close x close(P) + money spent on D's buys)

Fill prices exclude charges. A day's close is the raw daily close; today uses the live price, and
a missing close carries the previous one. Trading days come from the Nifty 50's daily bars.
"""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from algo_trader.modules.market import universe
from algo_trader.modules.market.quotes import IST, QuoteView, load_quotes
from algo_trader.modules.market.service import load_bars
from algo_trader.modules.trading.models import Holding, Order, SavingsEntry
from algo_trader.modules.trading.money import to_paise
from algo_trader.modules.trading.savings import balance

CARRY_DAYS = 20  # daily history fetched before a window, so a missing close can carry forward


@dataclass(frozen=True)
class Row:
    tradingsymbol: str
    name: str
    product: str
    shares: int
    avg_paise: int
    price_paise: int
    value_paise: int
    cost_paise: int
    pnl_paise: int
    pnl_pct: float | None  # a fraction: 0.02 is +2%
    today_pnl_paise: int
    day_change_pct: float | None  # the price against the previous close, as a fraction


@dataclass(frozen=True)
class Summary:
    invested_paise: int
    current_paise: int
    pnl_paise: int
    pnl_pct: float | None
    today_pnl_paise: int
    today_pct: float | None
    realised_paise: int
    charges_paise: int
    overall_paise: int  # realised + unrealised − charges
    available_paise: int


@dataclass(frozen=True)
class DayPnl:
    date: date
    pnl_paise: int
    value_paise: int  # savings at the day's end plus holdings at the close


@dataclass(frozen=True)
class PositionDay:
    date: date
    shares: int  # at the close
    pnl_paise: int


@dataclass(frozen=True)
class Position:
    tradingsymbol: str
    name: str
    shares: int  # Delivery and Intraday together
    cost_paise: int
    avg_paise: int | None
    price_paise: int | None
    value_paise: int
    pnl_paise: int
    pnl_pct: float | None
    today_pnl_paise: int
    days: list[PositionDay]


@dataclass(frozen=True)
class _Fill:
    symbol: str
    product: str
    sign: int  # +1 buy, −1 sell
    qty: int
    paise: int
    day: date  # in India


async def _fills(session: AsyncSession, symbol: str | None = None) -> list[_Fill]:
    query = (
        select(Order)
        .where(Order.status == "COMPLETE", Order.filled_at.is_not(None))
        .order_by(Order.filled_at, Order.id)
    )
    if symbol is not None:
        query = query.where(Order.tradingsymbol == symbol)
    out: list[_Fill] = []
    for o in (await session.scalars(query)).all():
        if o.filled_at is None or o.fill_paise is None:
            continue
        sign = 1 if o.transaction_type == "BUY" else -1
        out.append(
            _Fill(
                o.tradingsymbol,
                o.product,
                sign,
                o.quantity,
                o.fill_paise,
                o.filled_at.astimezone(IST).date(),
            )
        )
    return out


def _shares_until(fills: list[_Fill], day: date, *, inclusive: bool = True) -> int:
    return sum(f.sign * f.qty for f in fills if (f.day <= day if inclusive else f.day < day))


def _money(fills: list[_Fill], after: date | None, upto: date) -> tuple[int, int]:
    """(spent on buys, brought in by sells) for fills dated after `after`, up to `upto`."""
    buys = sells = 0
    for f in fills:
        if (after is None or f.day > after) and f.day <= upto:
            if f.sign > 0:
                buys += f.qty * f.paise
            else:
                sells += f.qty * f.paise
    return buys, sells


def _pct(part: int, whole: int) -> float | None:
    return part / whole if whole else None


def _avg(cost: int, shares: int) -> int:
    return (2 * cost + shares) // (2 * shares)  # half up


def _quote_day(q: QuoteView) -> date | None:
    if q.kind == "minute" and q.as_of is not None:
        return q.as_of.astimezone(IST).date()
    return q.close_date if q.kind == "close" else None


def _today_pnl(fills: list[_Fill], q: QuoteView) -> tuple[int, int]:
    """(P&L, value at the previous close) for a stock on its quote's day."""
    day = _quote_day(q)
    if day is None or q.price is None:
        return 0, 0
    price = to_paise(q.price)
    prev_px = to_paise(q.prev_close) if q.prev_close is not None else price
    prev_shares = _shares_until(fills, day, inclusive=False)
    end_shares = _shares_until(fills, day)
    on_day = [f for f in fills if f.day == day]
    buys, sells = _money(on_day, None, day)
    pnl = end_shares * price + sells - (prev_shares * prev_px + buys)
    return pnl, prev_shares * prev_px


async def portfolio(
    session: AsyncSession, daily_source_id: str, now: datetime
) -> tuple[Summary, list[Row], list[Row]]:
    """Summary, the holdings (Delivery), and the intraday shares."""
    held = (
        await session.scalars(
            select(Holding)
            .where(Holding.shares > 0)
            .order_by(Holding.product.desc(), Holding.tradingsymbol)
        )
    ).all()
    fills = await _fills(session)
    by_symbol: dict[str, list[_Fill]] = defaultdict(list)
    for f in fills:
        by_symbol[f.symbol].append(f)
    quotes = await load_quotes(session, daily_source_id, sorted(by_symbol))

    rows: dict[str, list[Row]] = {"CNC": [], "MIS": []}
    for h in held:
        q = quotes[h.tradingsymbol]
        avg = _avg(h.cost_paise, h.shares)
        price = to_paise(q.price) if q.price is not None else avg
        mine = [f for f in by_symbol[h.tradingsymbol] if f.product == h.product]
        today, _ = _today_pnl(mine, q)
        known = universe.stock(h.tradingsymbol)
        value = h.shares * price
        rows[h.product].append(
            Row(
                tradingsymbol=h.tradingsymbol,
                name=known.name if known else h.tradingsymbol,
                product=h.product,
                shares=h.shares,
                avg_paise=avg,
                price_paise=price,
                value_paise=value,
                cost_paise=h.cost_paise,
                pnl_paise=value - h.cost_paise,
                pnl_pct=_pct(value - h.cost_paise, h.cost_paise),
                today_pnl_paise=today,
                day_change_pct=q.change_pct if q.price is not None else None,
            )
        )

    every = rows["CNC"] + rows["MIS"]
    invested = sum(r.cost_paise for r in every)
    current = sum(r.value_paise for r in every)
    today_pnl = prev_value = 0
    for s, mine in by_symbol.items():
        pnl, prev = _today_pnl(mine, quotes[s])
        today_pnl += pnl
        prev_value += prev
    realised = int(
        await session.scalar(select(func.coalesce(func.sum(Holding.realised_paise), 0))) or 0
    )
    charges = int(
        await session.scalar(
            select(func.coalesce(func.sum(Order.charges_paise), 0)).where(
                Order.status == "COMPLETE"
            )
        )
        or 0
    )
    unrealised = current - invested
    summary = Summary(
        invested_paise=invested,
        current_paise=current,
        pnl_paise=unrealised,
        pnl_pct=_pct(unrealised, invested),
        today_pnl_paise=today_pnl,
        today_pct=_pct(today_pnl, prev_value),
        realised_paise=realised,
        charges_paise=charges,
        overall_paise=realised + unrealised - charges,
        available_paise=(await balance(session)).available_paise,
    )
    return summary, rows["CNC"], rows["MIS"]


async def _calendar(
    session: AsyncSession, daily_source_id: str, now: datetime, count: int
) -> tuple[list[date], bool]:
    """The last `count` trading days up to now, and whether the last of them is today, live."""
    today = now.astimezone(IST).date()
    start = today - timedelta(days=count * 2 + 14)
    bars = await load_bars(session, daily_source_id, [universe.BENCHMARK], start, today)
    days: list[date] = [d for d in bars["date"].tolist() if d <= today]
    live = False
    nifty = (await load_quotes(session, daily_source_id, [universe.BENCHMARK]))[universe.BENCHMARK]
    if nifty.kind == "minute" and _quote_day(nifty) == today and today not in days:
        days.append(today)
        live = True
    return days[-count:], live


async def _closes(
    session: AsyncSession, daily_source_id: str, symbols: list[str], start: date, end: date
) -> dict[str, dict[date, int]]:
    out: dict[str, dict[date, int]] = {s: {} for s in symbols}
    if not symbols:
        return out
    bars = await load_bars(
        session, daily_source_id, [universe.yahoo(s) for s in symbols], start, end
    )
    for sym, day, close in zip(bars["symbol"], bars["date"], bars["close"], strict=True):
        out[universe.nse(sym)][day] = to_paise(close)
    return out


class _Prices:
    """A stock's close on a day: the daily close, today's live price, or the last one before."""

    def __init__(
        self,
        closes: dict[str, dict[date, int]],
        quotes: dict[str, QuoteView],
        fills: dict[str, list[_Fill]],
        live_day: date | None,
    ) -> None:
        self.closes, self.quotes, self.fills, self.live_day = closes, quotes, fills, live_day

    def on(self, symbol: str, day: date) -> int:
        if day == self.live_day:
            q = self.quotes.get(symbol)
            if q is not None and q.kind == "minute" and q.price is not None:
                return to_paise(q.price)
        known = self.closes.get(symbol, {})
        before = [d for d in known if d <= day]
        if before:
            return known[max(before)]
        earlier = [f for f in self.fills.get(symbol, []) if f.day <= day]
        return earlier[-1].paise if earlier else 0


async def _series(
    session: AsyncSession,
    daily_source_id: str,
    now: datetime,
    limit: int,
    symbol: str | None,
) -> tuple[list[date], dict[str, list[_Fill]], _Prices]:
    days, live = await _calendar(session, daily_source_id, now, limit + 1)
    fills = await _fills(session, symbol)
    by_symbol: dict[str, list[_Fill]] = defaultdict(list)
    for f in fills:
        by_symbol[f.symbol].append(f)
    symbols = sorted(by_symbol)
    start = (days[0] if days else now.astimezone(IST).date()) - timedelta(days=CARRY_DAYS)
    end = now.astimezone(IST).date()
    closes = await _closes(session, daily_source_id, symbols, start, end)
    quotes = await load_quotes(session, daily_source_id, symbols)
    return days, by_symbol, _Prices(closes, quotes, by_symbol, days[-1] if live else None)


def _stock_day(
    fills: list[_Fill], prices: _Prices, symbol: str, day: date, prev: date | None
) -> int:
    """One stock's P&L on a day, by the formula in the module's docstring."""
    end = _shares_until(fills, day)
    before = _shares_until(fills, prev) if prev is not None else 0
    buys, sells = _money(fills, prev, day)
    prev_value = before * prices.on(symbol, prev) if prev is not None else 0
    return end * prices.on(symbol, day) + sells - (prev_value + buys)


async def _balance_by_day(session: AsyncSession) -> list[tuple[date, int]]:
    rows = await session.execute(
        select(SavingsEntry.at, SavingsEntry.balance_paise).order_by(SavingsEntry.id)
    )
    return [(at.astimezone(IST).date(), bal) for at, bal in rows.all()]


async def day_pnl(
    session: AsyncSession,
    daily_source_id: str,
    now: datetime,
    limit: int = 30,
    symbol: str | None = None,
) -> list[DayPnl]:
    """P&L and total value by trading day, newest first. With a stock: its P&L and its value."""
    days, by_symbol, prices = await _series(session, daily_source_id, now, limit, symbol)
    entries = [] if symbol is not None else await _balance_by_day(session)
    out: list[DayPnl] = []
    for i, day in enumerate(days):
        prev = days[i - 1] if i > 0 else None
        if i == 0 and len(days) > limit:
            continue
        pnl = sum(_stock_day(f, prices, s, day, prev) for s, f in by_symbol.items())
        value = sum(_shares_until(f, day) * prices.on(s, day) for s, f in by_symbol.items())
        if symbol is None:
            cash = [bal for d, bal in entries if d <= day]
            value += cash[-1] if cash else 0
        out.append(DayPnl(day, pnl, value))
    return out[::-1][:limit]


async def stock_position(
    session: AsyncSession,
    daily_source_id: str,
    symbol: str,
    now: datetime,
    limit: int = 30,
) -> Position:
    """What you hold of one stock, in both products, and its P&L by day."""
    symbol = universe.normalise(symbol)
    held = (await session.scalars(select(Holding).where(Holding.tradingsymbol == symbol))).all()
    shares = sum(h.shares for h in held)
    cost = sum(h.cost_paise for h in held if h.shares > 0)
    q = (await load_quotes(session, daily_source_id, [symbol]))[symbol]
    price = to_paise(q.price) if q.price is not None else None
    avg = _avg(cost, shares) if shares else None
    value = shares * (price if price is not None else (avg or 0))
    fills = await _fills(session, symbol)
    today, _ = _today_pnl(fills, q)

    days, by_symbol, prices = await _series(session, daily_source_id, now, limit, symbol)
    mine = by_symbol.get(symbol, [])
    series: list[PositionDay] = []
    for i, day in enumerate(days):
        if i == 0 and len(days) > limit:
            continue
        prev = days[i - 1] if i > 0 else None
        series.append(
            PositionDay(day, _shares_until(mine, day), _stock_day(mine, prices, symbol, day, prev))
        )
    known = universe.stock(symbol)
    return Position(
        tradingsymbol=symbol,
        name=known.name if known else symbol,
        shares=shares,
        cost_paise=cost,
        avg_paise=avg,
        price_paise=price,
        value_paise=value,
        pnl_paise=value - cost,
        pnl_pct=_pct(value - cost, cost),
        today_pnl_paise=today,
        days=series[::-1][:limit],
    )
