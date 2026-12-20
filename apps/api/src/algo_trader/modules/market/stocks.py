"""Stocks you can watch and trade: search, prices and the market session.

Mock Trading Design §7.2 to §7.4.

Routes take and return NSE symbols ("RELIANCE", "M&M"), never Yahoo's.
"""

from datetime import UTC, date, datetime, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel
from sqlalchemy import func, select

from algo_trader.modules.market import universe
from algo_trader.modules.market.jobs import MarketRefresher
from algo_trader.modules.market.models import DailyBar
from algo_trader.modules.market.quotes import (
    IST,
    PricesJob,
    QuoteView,
    load_quotes,
    session_closes,
)
from algo_trader.modules.market.service import load_bars
from algo_trader.modules.market.session import session_at

router = APIRouter(prefix="/api")

MAX_QUOTES = 100
# Chart ranges in calendar days, up to the latest daily bar. "1d" is the latest session.
RANGE_DAYS = {"1m": 30, "6m": 182, "1y": 365}
YEAR_DAYS = 365
MAX_DAYS = 250

type ChartRange = Literal["1d", "1m", "6m", "1y"]


class StockHit(BaseModel):
    symbol: str
    name: str
    industry: str


@router.get("/stocks/search", response_model=list[StockHit])
async def search_stocks(q: str = Query("", max_length=40)) -> list[StockHit]:
    """Up to 20 Nifty 500 stocks whose symbol or name matches `q`, best first."""
    return [StockHit(symbol=s.symbol, name=s.name, industry=s.industry) for s in universe.search(q)]


class QuoteOut(BaseModel):
    """A stock's latest price. Floats in rupees: market data, not money.

    kind "minute": from the latest 1-minute bar, which started at `as_of`. kind "close": the
    latest daily close, from `close_date`. kind "none": no price yet.
    """

    symbol: str
    name: str
    price: float | None
    prev_close: float | None
    change: float | None
    change_pct: float | None  # a fraction: 0.012 is +1.2%
    open: float | None
    high: float | None
    low: float | None
    volume: int | None
    kind: Literal["minute", "close", "none"]
    as_of: datetime | None
    close_date: date | None


class SessionOut(BaseModel):
    status: Literal["open", "closed", "no_trading"]
    label: str
    stale: bool
    last_update_at: datetime | None
    nifty: QuoteOut


def prices_job(request: Request) -> PricesJob:
    job: PricesJob = request.app.state.prices
    return job


def daily_source_id(request: Request) -> str:
    refresher: MarketRefresher = request.app.state.refresher
    return refresher.source.id


def stock_name(symbol: str) -> str:
    if symbol == universe.BENCHMARK:
        return "Nifty 50"
    known = universe.stock(symbol)
    return known.name if known else symbol


def quote_out(v: QuoteView) -> QuoteOut:
    return QuoteOut(
        symbol=v.symbol,
        name=stock_name(v.symbol),
        price=v.price,
        prev_close=v.prev_close,
        change=v.change,
        change_pct=v.change_pct,
        open=v.open,
        high=v.high,
        low=v.low,
        volume=v.volume,
        kind=v.kind,
        as_of=v.as_of,
        close_date=v.close_date,
    )


def known_stock(symbol: str, status: int = 422) -> universe.Stock:
    """The stock, or `status` if it isn't one you can watch or trade."""
    known = universe.stock(symbol)
    if known is None:
        raise HTTPException(status, f"{universe.normalise(symbol)} isn't in the Nifty 500.")
    return known


def known_symbol(symbol: str) -> str:
    """The NSE symbol, or 422 if it isn't one you can watch or trade."""
    return known_stock(symbol).symbol


@router.get(
    "/quotes",
    response_model=list[QuoteOut],
    responses={422: {"description": "Unknown stock, or none or too many"}},
)
async def get_quotes(
    request: Request, symbols: str = Query(..., max_length=2500)
) -> list[QuoteOut]:
    """Latest prices for comma-separated NSE symbols, in the order asked. A stock with no
    1-minute price yet is fetched in the background; ask again for it."""
    wanted = list(dict.fromkeys(known_symbol(s) for s in symbols.split(",") if s.strip()))
    if not wanted:
        raise HTTPException(422, "Give at least one stock.")
    if len(wanted) > MAX_QUOTES:
        raise HTTPException(422, f"Ask for at most {MAX_QUOTES} stocks at a time.")
    job = prices_job(request)
    async with job.sessionmaker() as session:
        views = await load_quotes(session, daily_source_id(request), wanted)
    job.viewed(wanted)
    missing = [s for s in wanted if views[s].kind != "minute"]
    if missing:
        job.fetch_soon(missing)
    return [quote_out(views[s]) for s in wanted]


@router.get("/market/session", response_model=SessionOut)
async def market_session(request: Request) -> SessionOut:
    """Whether the market is open, whether prices are updating, and the Nifty 50."""
    job = prices_job(request)
    async with job.sessionmaker() as session:
        views = await load_quotes(session, daily_source_id(request), [universe.BENCHMARK])
    nifty = views[universe.BENCHMARK]
    s = session_at(
        request.app.state.clock(),
        last_success_at=job.last_success_at,
        nifty_bar_at=nifty.as_of,
        since=job.started_at,
    )
    return SessionOut(
        status=s.status,
        label=s.label,
        stale=s.stale,
        last_update_at=job.last_success_at,
        nifty=quote_out(nifty),
    )


class ChartPoint(BaseModel):
    t: str  # an ISO date; for "1d", the minute's start as an ISO time in UTC
    close: float


class StockOut(BaseModel):
    symbol: str
    name: str
    industry: str
    quote: QuoteOut
    week52_low: float | None
    week52_high: float | None
    range: ChartRange
    points: list[ChartPoint]
    history_loading: bool  # no daily bars yet: they are being fetched, ask again


class DayRow(BaseModel):
    date: date
    close: float
    change: float | None
    change_pct: float | None  # a fraction: 0.012 is +1.2%
    so_far: bool  # today, from the latest delayed price


def _ist_date(at: datetime) -> date:
    return at.astimezone(IST).date()


def _utc(at: datetime) -> str:
    return at.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _intraday_source_id(request: Request) -> str:
    job = prices_job(request)
    return job.source.id if job.source is not None else daily_source_id(request)


def _live_day(quote: QuoteView, last: date | None) -> date | None:
    """The quote's day, if it is a 1-minute price from a day after the latest daily bar."""
    if quote.kind != "minute" or quote.as_of is None:
        return None
    day = _ist_date(quote.as_of)
    return day if last is None or day > last else None


@router.get(
    "/stocks/{symbol}",
    response_model=StockOut,
    responses={404: {"description": "Not a Nifty 500 stock"}},
)
async def get_stock(
    request: Request,
    symbol: str,
    range_: Annotated[ChartRange, Query(alias="range")] = "1m",
) -> StockOut:
    """A stock's price, its 52-week range and chart points. Prices are raw closes.

    A stock with no daily bars starts loading them (`history_loading`); ask again. A stock with
    no 1-minute price is fetched in the background. Either way it is kept fresh while viewed.
    """
    stock = known_stock(symbol, 404)
    job = prices_job(request)
    source_id = daily_source_id(request)
    yahoo = universe.yahoo(stock.symbol)
    async with job.sessionmaker() as session:
        quote = (await load_quotes(session, source_id, [stock.symbol]))[stock.symbol]
        last = await session.scalar(
            select(func.max(DailyBar.date)).where(
                DailyBar.source == source_id, DailyBar.symbol == yahoo
            )
        )
        year = (
            await load_bars(session, source_id, [yahoo], last - timedelta(days=YEAR_DAYS), last)
            if last is not None
            else None
        )
        minutes = (
            await session_closes(session, _intraday_source_id(request), stock.symbol)
            if range_ == "1d"
            else []
        )

    job.viewed([stock.symbol])
    if quote.kind != "minute" or (range_ == "1d" and not minutes):
        job.fetch_soon([stock.symbol])
    if last is None:
        refresher: MarketRefresher = request.app.state.refresher
        refresher.load_history([yahoo])

    low = high = None
    points: list[ChartPoint] = []
    if range_ == "1d":
        points = [ChartPoint(t=_utc(at), close=close) for at, close in minutes]
    if year is not None and last is not None and not year.empty:
        low, high = float(year["low"].min()), float(year["high"].max())
        # A new high or low today counts before tonight's refresh stores the day.
        if _live_day(quote, last) is not None:
            low = min(low, quote.low) if quote.low is not None else low
            high = max(high, quote.high) if quote.high is not None else high
        if range_ != "1d":
            start = last - timedelta(days=RANGE_DAYS[range_])
            points = [
                ChartPoint(t=day.isoformat(), close=float(close))
                for day, close in zip(year["date"], year["close"], strict=True)
                if day >= start
            ]
    return StockOut(
        symbol=stock.symbol,
        name=stock.name,
        industry=stock.industry,
        quote=quote_out(quote),
        week52_low=low,
        week52_high=high,
        range=range_,
        points=points,
        history_loading=last is None,
    )


def _day_row(day: date, close: float, prev: float | None, *, so_far: bool) -> DayRow:
    return DayRow(
        date=day,
        close=close,
        change=None if prev is None else close - prev,
        change_pct=close / prev - 1 if prev else None,
        so_far=so_far,
    )


@router.get(
    "/stocks/{symbol}/days",
    response_model=list[DayRow],
    responses={404: {"description": "Not a Nifty 500 stock"}},
)
async def stock_days(
    request: Request, symbol: str, limit: int = Query(30, ge=1, le=MAX_DAYS)
) -> list[DayRow]:
    """Day by day, newest first: each close (raw) and its change from the day before.

    Today comes first, marked `so_far`, while the latest 1-minute price is newer than the last
    daily close. `limit` counts every row.
    """
    stock = known_stock(symbol, 404)
    job = prices_job(request)
    source_id = daily_source_id(request)
    async with job.sessionmaker() as session:
        quote = (await load_quotes(session, source_id, [stock.symbol]))[stock.symbol]
        rows = await session.execute(
            select(DailyBar.date, DailyBar.close)
            .where(DailyBar.source == source_id, DailyBar.symbol == universe.yahoo(stock.symbol))
            .order_by(DailyBar.date.desc())
            .limit(limit + 1)  # one more, for the oldest row's change
        )
        closes: list[tuple[date, float]] = [(d, c) for d, c in rows.all()]

    out: list[DayRow] = []
    today = _live_day(quote, closes[0][0] if closes else None)
    if today is not None and quote.price is not None:
        out.append(_day_row(today, quote.price, closes[0][1] if closes else None, so_far=True))
    for i, (day, close) in enumerate(closes):
        prev = closes[i + 1][1] if i + 1 < len(closes) else None
        out.append(_day_row(day, close, prev, so_far=False))
    return out[:limit]
