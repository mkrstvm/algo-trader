"""Delayed 1-minute prices (Mock Trading Design §7.2): storing them, reading quotes, and the job
that fetches them every minute while the market is open.

Stocks are NSE symbols here ("RELIANCE"). The data source gets Yahoo's (universe.yahoo), and the
daily price cache keeps them too.
"""

import asyncio
import logging
from collections import defaultdict
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

import pandas as pd
from sqlalchemy import Date, and_, cast, delete, func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from algo_trader.core.plugins import IntradaySource
from algo_trader.modules.market import universe
from algo_trader.modules.market.models import DailyBar, IntradayBar, Quote

log = logging.getLogger(__name__)

IST = ZoneInfo("Asia/Kolkata")
# Every minute in this window (Monday to Friday, India time); every 15 minutes outside it.
WINDOW = (time(9, 14), time(15, 35))
# Minutes to wait before the next scheduled try after the 1st, 2nd, 3rd and later failures.
BACKOFF_MINUTES = (2, 4, 8, 15)
KEEP_DAYS = 7
# A stock on screen (a stock page, a list of picks) is fetched with the watched stocks until
# this long after it was last asked for.
VIEWED_FOR = timedelta(minutes=10)
# An on-demand fetch asks Yahoo for a stock at most this often, however often pages poll.
ON_DEMAND_EVERY = timedelta(minutes=5)
# A price older than this can't fill an order (except the intraday square-off).
FRESH_FOR = timedelta(minutes=3)
BAR_FIELDS = ("open", "high", "low", "close", "volume")
QUOTE_FIELDS = ("source", "price", "open", "high", "low", "volume", "bar_at", "fetched_at")


def utcnow() -> datetime:
    return datetime.now(UTC)


def should_run(now: datetime) -> bool:
    """Whether the prices job fetches at this minute."""
    t = now.astimezone(IST)
    minute = t.time().replace(second=0, microsecond=0)
    if t.weekday() < 5 and WINDOW[0] <= minute <= WINDOW[1]:
        return True
    return t.minute % 15 == 0


@dataclass(frozen=True)
class QuoteView:
    """A stock's latest price, wherever it came from.

    kind "minute": the latest 1-minute bar (as_of is its start), from a day after the latest daily
    close. kind "close": the latest daily close (close_date is its day), when there is no newer
    1-minute price; after the 16:30 refresh it is the exchange's close for the day. kind "none":
    no price at all yet.
    """

    symbol: str
    price: float | None
    prev_close: float | None
    open: float | None
    high: float | None
    low: float | None
    volume: int | None
    as_of: datetime | None
    close_date: date | None
    kind: Literal["minute", "close", "none"]
    fetched_at: datetime | None = None  # when the 1-minute quote was fetched ("minute" only)

    @property
    def change(self) -> float | None:
        if self.price is None or self.prev_close is None:
            return None
        return self.price - self.prev_close

    @property
    def change_pct(self) -> float | None:
        """The change as a fraction: 0.012 is +1.2%."""
        if self.price is None or not self.prev_close:
            return None
        return self.price / self.prev_close - 1


def _py(ts: pd.Timestamp | datetime) -> datetime:
    return pd.Timestamp(ts).to_pydatetime()


def _ist_day(ts: pd.Timestamp | datetime) -> date:
    return _py(ts).astimezone(IST).date()


async def store_bars(
    session: AsyncSession, source_id: str, bars: pd.DataFrame, fetched_at: datetime
) -> list[str]:
    """Save 1-minute bars (NSE symbols) and each stock's quote from its latest session.

    Returns the stocks saved, in the order they first appear.
    """
    if bars.empty:
        return []
    frame = bars.sort_values("at", kind="stable")
    records = [
        {
            "source": source_id,
            "symbol": r["symbol"],
            "at": _py(r["at"]),
            **{c: float(r[c]) for c in ("open", "high", "low", "close")},
            "volume": int(r["volume"]),
        }
        for r in frame.to_dict("records")
    ]
    stmt = insert(IntradayBar)
    await session.execute(
        stmt.on_conflict_do_update(
            index_elements=["source", "symbol", "at"],
            set_={c: stmt.excluded[c] for c in BAR_FIELDS},
        ),
        records,
    )

    quotes: list[dict[str, object]] = []
    stored: list[str] = []
    for symbol, part in frame.groupby("symbol", sort=False):
        days = part["at"].map(_ist_day)
        session_bars = part[days == days.max()]
        quotes.append(
            {
                "symbol": str(symbol),
                "source": source_id,
                "price": float(session_bars["close"].iloc[-1]),
                "open": float(session_bars["open"].iloc[0]),
                "high": float(session_bars["high"].max()),
                "low": float(session_bars["low"].min()),
                "volume": int(session_bars["volume"].sum()),
                "bar_at": _py(session_bars["at"].iloc[-1]),
                "fetched_at": fetched_at,
            }
        )
        stored.append(str(symbol))
    qstmt = insert(Quote)
    await session.execute(
        qstmt.on_conflict_do_update(
            index_elements=["symbol"], set_={c: qstmt.excluded[c] for c in QUOTE_FIELDS}
        ),
        quotes,
    )
    await session.commit()
    return stored


async def prune(session: AsyncSession, before: datetime) -> None:
    await session.execute(delete(IntradayBar).where(IntradayBar.at < before))
    await session.commit()


type DailyRow = tuple[date, float, float, float, float, int]  # date, close, open, high, low, volume


async def _latest_daily(
    session: AsyncSession, source_id: str, symbols: list[str]
) -> dict[str, list[DailyRow]]:
    """Each stock's latest 3 daily bars, newest first: enough for the close before a quote's
    day, and for the fallback when there is no quote."""
    by_yahoo = {universe.yahoo(s): s for s in symbols}
    rn = (
        func.row_number()
        .over(partition_by=DailyBar.symbol, order_by=DailyBar.date.desc())
        .label("rn")
    )
    inner = (
        select(
            DailyBar.symbol,
            DailyBar.date,
            DailyBar.close,
            DailyBar.open,
            DailyBar.high,
            DailyBar.low,
            DailyBar.volume,
            rn,
        )
        .where(DailyBar.source == source_id, DailyBar.symbol.in_(list(by_yahoo)))
        .subquery()
    )
    res = await session.execute(
        select(
            inner.c.symbol,
            inner.c.date,
            inner.c.close,
            inner.c.open,
            inner.c.high,
            inner.c.low,
            inner.c.volume,
        )
        .where(inner.c.rn <= 3)
        .order_by(inner.c.symbol, inner.c.date.desc())
    )
    out: dict[str, list[DailyRow]] = defaultdict(list)
    for sym, day, close, open_, high, low, volume in res.all():
        out[by_yahoo[sym]].append((day, close, open_, high, low, volume))
    return out


async def load_quotes(
    session: AsyncSession, daily_source_id: str, symbols: list[str]
) -> dict[str, QuoteView]:
    """A quote for every stock asked for (NSE symbols); see QuoteView for the three kinds."""
    if not symbols:
        return {}
    rows = await session.execute(select(Quote).where(Quote.symbol.in_(symbols)))
    quotes = {q.symbol: q for q in rows.scalars().all()}
    daily = await _latest_daily(session, daily_source_id, symbols)

    out: dict[str, QuoteView] = {}
    for s in symbols:
        closes = daily.get(s, [])
        q = quotes.get(s)
        day = q.bar_at.astimezone(IST).date() if q is not None else None
        # A daily bar exists only once its day is final (jobs.final_day): then the exchange's
        # close wins over the day's last 1-minute price.
        if q is not None and day is not None and (not closes or closes[0][0] < day):
            prev = next((c for d, c, *_ in closes if d < day), None)
            out[s] = QuoteView(
                s,
                q.price,
                prev,
                q.open,
                q.high,
                q.low,
                q.volume,
                q.bar_at,
                None,
                "minute",
                q.fetched_at,
            )
        elif closes:
            (d, close, open_, high, low, volume), *rest = closes
            prev = rest[0][1] if rest else None
            out[s] = QuoteView(s, close, prev, open_, high, low, volume, None, d, "close")
        else:
            out[s] = QuoteView(s, None, None, None, None, None, None, None, None, "none")
    return out


def is_fresh(q: QuoteView, now: datetime) -> bool:
    """A price orders can fill at: a 1-minute bar from today's session, fetched under
    FRESH_FOR ago (Mock Trading Design §7.6)."""
    if q.kind != "minute" or q.as_of is None or q.fetched_at is None:
        return False
    today = now.astimezone(IST).date()
    return q.as_of.astimezone(IST).date() == today and now - q.fetched_at < FRESH_FOR


async def session_closes(
    session: AsyncSession, source_id: str, symbol: str
) -> list[tuple[datetime, float]]:
    """(bar start, close) for the latest stored session of one stock, oldest first."""
    last = (
        await session.execute(
            select(func.max(IntradayBar.at)).where(
                IntradayBar.source == source_id, IntradayBar.symbol == symbol
            )
        )
    ).scalar_one_or_none()
    if last is None:
        return []
    start = datetime.combine(last.astimezone(IST).date(), time(0), IST)
    res = await session.execute(
        select(IntradayBar.at, IntradayBar.close)
        .where(
            IntradayBar.source == source_id,
            IntradayBar.symbol == symbol,
            IntradayBar.at >= start,
            IntradayBar.at < start + timedelta(days=1),
        )
        .order_by(IntradayBar.at)
    )
    return [(at, close) for at, close in res.all()]


@dataclass(frozen=True)
class MinuteBar:
    at: datetime  # the bar's start
    open: float
    high: float
    low: float
    close: float


async def minute_bars_after(
    session: AsyncSession, source_id: str, after: dict[str, datetime]
) -> dict[str, list[MinuteBar]]:
    """Each stock's 1-minute bars strictly later than its time in `after`, oldest first."""
    out: dict[str, list[MinuteBar]] = {s: [] for s in after}
    if not after:
        return out
    res = await session.execute(
        select(
            IntradayBar.symbol,
            IntradayBar.at,
            IntradayBar.open,
            IntradayBar.high,
            IntradayBar.low,
            IntradayBar.close,
        )
        .where(
            IntradayBar.source == source_id,
            or_(*[and_(IntradayBar.symbol == s, IntradayBar.at > t) for s, t in after.items()]),
        )
        .order_by(IntradayBar.symbol, IntradayBar.at)
    )
    for symbol, at, open_, high, low, close in res.all():
        out[symbol].append(MinuteBar(at, open_, high, low, close))
    return out


async def trading_days(session: AsyncSession, source_id: str) -> list[date]:
    """The days (India) with a Nifty 50 1-minute bar: the days the market traded, oldest first."""
    day = cast(func.timezone("Asia/Kolkata", IntradayBar.at), Date)
    res = await session.scalars(
        select(day)
        .where(IntradayBar.source == source_id, IntradayBar.symbol == universe.BENCHMARK)
        .distinct()
        .order_by(day)
    )
    return list(res.all())


async def traded_on(session: AsyncSession, source_id: str, day: date) -> bool:
    return day in await trading_days(session, source_id)


async def last_fetched(session: AsyncSession, symbol: str) -> datetime | None:
    """When a stock's 1-minute quote was last fetched."""
    return await session.scalar(select(Quote.fetched_at).where(Quote.symbol == symbol))


async def last_close_on(
    session: AsyncSession, source_id: str, symbol: str, day: date
) -> float | None:
    """The close of a stock's last 1-minute bar on a day (India), if it has one."""
    start = datetime.combine(day, time(0), IST)
    return await session.scalar(
        select(IntradayBar.close)
        .where(
            IntradayBar.source == source_id,
            IntradayBar.symbol == symbol,
            IntradayBar.at >= start,
            IntradayBar.at < start + timedelta(days=1),
        )
        .order_by(IntradayBar.at.desc())
        .limit(1)
    )


class NoPrices(Exception):
    """The source answered with no bars at all: yfinance hides a refusal (HTTP 429) this way."""


class PricesJob:
    """Fetches delayed prices for every watched stock and the Nifty 50.

    The scheduler calls tick() every minute; should_run() and the back-off decide whether it
    fetches. The API runs as one process, so one PricesJob guards against overlap.
    """

    def __init__(
        self,
        sessionmaker: async_sessionmaker[AsyncSession],
        source: IntradaySource | None,
        symbols: Callable[[], Awaitable[list[str]]],
        *,
        clock: Callable[[], datetime] = utcnow,
        after_store: Callable[[], Awaitable[None]] | None = None,
    ) -> None:
        self.after_store = after_store  # waiting orders are checked after each store
        self.sessionmaker = sessionmaker
        self.source = source
        self.symbols = symbols
        self.clock = clock
        self.started_at = clock()
        self.running = False
        self.last_run_at: datetime | None = None
        self.last_success_at: datetime | None = None
        self.last_error: str | None = None
        self.last_count = 0
        self.retry_at: datetime | None = None
        self._failures = 0
        self._pruned_on: date | None = None
        self._tasks: set[asyncio.Task[None]] = set()
        self._viewed: dict[str, datetime] = {}  # stock -> when a page last asked for it
        self._asked: dict[str, datetime] = {}  # stock -> its last on-demand fetch

    def viewed(self, symbols: list[str]) -> None:
        """A page is showing these stocks: fetch them with the watched ones for a while."""
        now = self.clock()
        for s in symbols:
            self._viewed[s] = now

    def recently_viewed(self) -> list[str]:
        """Stocks shown in the last VIEWED_FOR, in the order first shown."""
        now = self.clock()
        self._viewed = {s: t for s, t in self._viewed.items() if now - t <= VIEWED_FOR}
        return list(self._viewed)

    def _backing_off(self, now: datetime) -> bool:
        return self.retry_at is not None and now < self.retry_at

    async def tick(self) -> None:
        """The scheduler's call, every minute."""
        now = self.clock()
        if self.running or self._backing_off(now) or not should_run(now):
            return
        try:
            await self.run()
        except Exception:  # noqa: S110 - already logged and kept in last_error
            pass

    async def run(self, symbols: list[str] | None = None) -> list[str]:
        """Fetch and save prices now; returns the stocks saved.

        With no symbols: every watched stock and the Nifty 50. This is the job's run: its result
        is the status, and a failure raises and starts the back-off. With symbols: an on-demand
        fetch, best effort, that leaves the status alone.
        """
        # Check and set with no await between them, so two callers can't both pass.
        if self.source is None or self.running:
            return []
        self.running = True
        try:
            if symbols is None:
                return await self._scheduled()
            return await self._fetch(symbols, self.clock())
        finally:
            self.running = False

    async def _scheduled(self) -> list[str]:
        now = self.clock()
        self.last_run_at = now
        try:
            watched = await self.symbols()
            wanted = list(dict.fromkeys([*watched, *self.recently_viewed(), universe.BENCHMARK]))
            stored = await self._fetch(wanted, now)
            if not stored:
                raise NoPrices("No prices came back from Yahoo.")
        except Exception as e:
            self._failures += 1
            self.last_error = f"{type(e).__name__}: {e}"
            wait = BACKOFF_MINUTES[min(self._failures, len(BACKOFF_MINUTES)) - 1]
            self.retry_at = now + timedelta(minutes=wait)
            log.warning("prices: %s (next try in %d minutes)", self.last_error, wait)
            raise
        self._failures = 0
        self.retry_at = None
        self.last_error = None
        self.last_success_at = now
        self.last_count = len(stored)
        return stored

    async def _fetch(self, symbols: list[str], now: datetime) -> list[str]:
        source = self.source
        if source is None or not symbols:
            return []
        # Data sources are blocking (network); keep the event loop free.
        frame = await asyncio.to_thread(source.intraday_bars, [universe.yahoo(s) for s in symbols])
        if frame.empty:
            return []
        frame = frame.assign(symbol=frame["symbol"].map(universe.nse))
        async with self.sessionmaker() as session:
            stored = set(await store_bars(session, source.id, frame, now))
            today = now.astimezone(IST).date()
            if self._pruned_on != today:
                await prune(session, now - timedelta(days=KEEP_DAYS))
                self._pruned_on = today
        if stored and self.after_store is not None:
            try:
                await self.after_store()
            except Exception:
                log.warning("prices: checking waiting orders failed", exc_info=True)
        return [s for s in symbols if s in stored]

    def fetch_soon(self, symbols: list[str]) -> None:
        """Fetch these stocks in the background (a stock just added or viewed with no price).

        Each stock at most once per ON_DEMAND_EVERY: Yahoo may have nothing for it.
        """
        now = self.clock()
        if self.source is None or self.running or self._backing_off(now):
            return
        symbols = [
            s
            for s in dict.fromkeys(symbols)
            if s not in self._asked or now - self._asked[s] >= ON_DEMAND_EVERY
        ]
        if not symbols:
            return
        for s in symbols:
            self._asked[s] = now

        async def background() -> None:
            try:
                await self.run(list(symbols))
            except Exception:
                log.warning("prices: on-demand fetch failed", exc_info=True)

        task = asyncio.create_task(background())
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def wait(self) -> None:
        """Wait for background fetches (tests)."""
        while self._tasks:
            await asyncio.gather(*self._tasks)
