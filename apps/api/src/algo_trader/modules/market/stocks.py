"""Stocks you can watch and trade: search, prices and the market session.

Mock Trading Design §7.2 to §7.4.

Routes take and return NSE symbols ("RELIANCE", "M&M"), never Yahoo's.
"""

from datetime import date, datetime
from typing import Literal

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel

from algo_trader.modules.market import universe
from algo_trader.modules.market.jobs import MarketRefresher
from algo_trader.modules.market.quotes import PricesJob, QuoteView, load_quotes
from algo_trader.modules.market.session import session_at

router = APIRouter(prefix="/api")

MAX_QUOTES = 100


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


def known_symbol(symbol: str) -> str:
    """The NSE symbol, or 422 if it isn't one you can watch or trade."""
    s = universe.normalise(symbol)
    if universe.stock(s) is None:
        raise HTTPException(422, f"{s} isn't in the Nifty 500.")
    return s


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
