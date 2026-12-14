"""Price cache refresh and reads (spec §5.2).

The first refresh of a symbol loads HISTORY_YEARS of bars. A symbol cached with less (the
cache held 6 years before M3) is backfilled down to HISTORY_YEARS; a young listing just gets
nothing. Later refreshes fetch from the last stored day (inclusive, so a bar stored
mid-session is replaced by the final one). If that overlap day's adj_close/close ratio has
changed, a dividend or split has re-based the whole adjusted history, so the symbol's full
history is reloaded.
"""

import asyncio
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta

import pandas as pd
from sqlalchemy import delete, func, select, tuple_
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from algo_trader.core.plugins import BAR_COLUMNS, PRICE_COLUMNS, DataSource
from algo_trader.modules.market.models import DailyBar

HISTORY_YEARS = 10
HISTORY_DAYS = HISTORY_YEARS * 365
# A first cached bar within this many days of the target start counts as full history.
BACKFILL_GRACE = timedelta(days=10)
# Relative change in adj_close/close that counts as a re-basing. Dividends and splits move it
# by far more; Yahoo's float noise stays far below.
REBASE_TOLERANCE = 1e-4


@dataclass
class RefreshResult:
    rows_written: int = 0
    symbols_updated: list[str] = field(default_factory=list)
    symbols_reloaded: list[str] = field(default_factory=list)
    symbols_failed: list[str] = field(default_factory=list)
    symbols_backfilled: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class SymbolCoverage:
    symbol: str
    first_date: date
    last_date: date
    rows: int


async def _fetch(source: DataSource, symbols: list[str], start: date, end: date) -> pd.DataFrame:
    # Data sources are blocking (network); keep the event loop free.
    return await asyncio.to_thread(source.daily_bars, symbols, start, end)


def _concat(frames: list[pd.DataFrame]) -> pd.DataFrame:
    frames = [f for f in frames if not f.empty]
    if not frames:
        return pd.DataFrame(columns=list(BAR_COLUMNS))
    out: pd.DataFrame = pd.concat(frames, ignore_index=True)
    return out


def _rebased(stored: tuple[float, float], fetched: pd.Series) -> bool:
    old = stored[1] / stored[0]
    new = float(fetched["adj_close"]) / float(fetched["close"])
    return abs(new - old) > REBASE_TOLERANCE * abs(old)


async def refresh(
    session: AsyncSession, source: DataSource, symbols: list[str], today: date
) -> RefreshResult:
    first_start = today - timedelta(days=HISTORY_DAYS)
    rows = await session.execute(
        select(DailyBar.symbol, func.min(DailyBar.date), func.max(DailyBar.date))
        .where(DailyBar.source == source.id, DailyBar.symbol.in_(symbols))
        .group_by(DailyBar.symbol)
    )
    first: dict[str, date] = {}
    last: dict[str, date] = {}
    for s, lo, hi in rows.all():
        first[s], last[s] = lo, hi

    # One call per distinct start date.
    groups: dict[date, list[str]] = defaultdict(list)
    for s in symbols:
        groups[last.get(s, first_start)].append(s)
    fetched = _concat(
        [await _fetch(source, syms, start, today) for start, syms in sorted(groups.items())]
    )

    # Backfill symbols cached with less than HISTORY_YEARS (one call per first date).
    short: dict[date, list[str]] = defaultdict(list)
    for s, lo in first.items():
        if lo > first_start + BACKFILL_GRACE:
            short[lo].append(s)
    older = _concat(
        [
            await _fetch(source, syms, first_start, lo - timedelta(days=1))
            for lo, syms in sorted(short.items())
        ]
    )
    backfilled = sorted(set(older["symbol"]))

    # Dividend / split check on the overlap day.
    stored: dict[str, tuple[float, float]] = {}
    if last:
        res = await session.execute(
            select(DailyBar.symbol, DailyBar.close, DailyBar.adj_close).where(
                DailyBar.source == source.id,
                tuple_(DailyBar.symbol, DailyBar.date).in_(list(last.items())),
            )
        )
        stored = {s: (c, a) for s, c, a in res.all()}
    rebased = []
    for s, day in last.items():
        overlap = fetched[(fetched["symbol"] == s) & (fetched["date"] == day)]
        if s in stored and not overlap.empty and _rebased(stored[s], overlap.iloc[0]):
            rebased.append(s)

    reloaded: list[str] = []
    if rebased:
        full = await _fetch(source, rebased, first_start, today)
        # Only replace a history we actually got back; otherwise keep the old one.
        reloaded = sorted(set(full["symbol"]) & set(rebased))
        if reloaded:
            await session.execute(
                delete(DailyBar).where(DailyBar.source == source.id, DailyBar.symbol.in_(reloaded))
            )
            fetched = _concat([fetched[~fetched["symbol"].isin(reloaded)], full])

    if backfilled:
        fetched = _concat([fetched, older[~older["symbol"].isin(reloaded)]])

    records = [
        {
            "source": source.id,
            "symbol": r["symbol"],
            "date": r["date"],
            **{c: float(r[c]) for c in PRICE_COLUMNS},
            "volume": int(r["volume"]),
        }
        for r in fetched.to_dict("records")
    ]
    if records:
        stmt = insert(DailyBar)
        stmt = stmt.on_conflict_do_update(
            index_elements=["source", "symbol", "date"],
            set_={c: stmt.excluded[c] for c in (*PRICE_COLUMNS, "volume")},
        )
        await session.execute(stmt, records)
    await session.commit()

    got = set(fetched["symbol"])
    return RefreshResult(
        rows_written=len(records),
        symbols_updated=[s for s in symbols if s in got],
        symbols_reloaded=reloaded,
        symbols_failed=[s for s in symbols if s not in got and s not in last],
        symbols_backfilled=[s for s in backfilled if s not in reloaded],
    )


async def load_bars(
    session: AsyncSession, source_id: str, symbols: list[str], start: date, end: date
) -> pd.DataFrame:
    """Cached bars, start and end inclusive, sorted by (symbol, date). Columns BAR_COLUMNS."""
    cols = [getattr(DailyBar, c) for c in BAR_COLUMNS]
    res = await session.execute(
        select(*cols)
        .where(
            DailyBar.source == source_id,
            DailyBar.symbol.in_(symbols),
            DailyBar.date >= start,
            DailyBar.date <= end,
        )
        .order_by(DailyBar.symbol, DailyBar.date)
    )
    return pd.DataFrame([tuple(r) for r in res.all()], columns=list(BAR_COLUMNS))


async def coverage(session: AsyncSession, source_id: str) -> list[SymbolCoverage]:
    res = await session.execute(
        select(DailyBar.symbol, func.min(DailyBar.date), func.max(DailyBar.date), func.count())
        .where(DailyBar.source == source_id)
        .group_by(DailyBar.symbol)
        .order_by(DailyBar.symbol)
    )
    return [SymbolCoverage(s, first, last, n) for s, first, last, n in res.all()]
