"""Practice trading API (Mock Trading Design §7.9). Money is integer paise in `*_paise` fields."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import date, datetime, time
from typing import Literal

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from algo_trader.modules.market import universe
from algo_trader.modules.trading.orders import OrderIn, OrderView, list_orders
from algo_trader.modules.trading.portfolio import Row, day_pnl, portfolio, stock_position
from algo_trader.modules.trading.savings import (
    Balance,
    Entry,
    TradingError,
    add_money,
    balance,
    entries,
    take_out,
)
from algo_trader.modules.trading.settings import set_squareoff, squareoff_at
from algo_trader.plugins.brokers.paper import PaperBroker

router = APIRouter(prefix="/api")

MAX_ENTRIES = 100


def _sessions(request: Request) -> async_sessionmaker[AsyncSession]:
    maker: async_sessionmaker[AsyncSession] = request.app.state.sessionmaker
    return maker


def _now(request: Request) -> datetime:
    clock: Callable[[], datetime] = request.app.state.clock
    return clock()


@contextmanager
def _as_http() -> Iterator[None]:
    try:
        yield
    except TradingError as e:
        raise HTTPException(e.status, e.message) from e


class BalanceOut(BaseModel):
    balance_paise: int
    blocked_paise: int  # held for waiting buys
    available_paise: int


class EntryOut(BaseModel):
    id: int
    at: datetime
    kind: str  # added, taken_out, buy, sell, charges
    words: str  # "Bought 10 RELIANCE"
    amount_paise: int  # + in, − out
    balance_paise: int  # the balance after
    order_id: int | None


class EntriesOut(BaseModel):
    entries: list[EntryOut]
    next_before_id: int | None  # pass as before_id for older entries; null when there are none


class AmountIn(BaseModel):
    amount_paise: int


def _balance(b: Balance) -> BalanceOut:
    return BalanceOut(
        balance_paise=b.balance_paise,
        blocked_paise=b.blocked_paise,
        available_paise=b.available_paise,
    )


def _entry(e: Entry) -> EntryOut:
    return EntryOut(
        id=e.id,
        at=e.at,
        kind=e.kind,
        words=e.words,
        amount_paise=e.amount_paise,
        balance_paise=e.balance_paise,
        order_id=e.order_id,
    )


@router.get("/savings", response_model=BalanceOut)
async def get_savings(request: Request) -> BalanceOut:
    async with _sessions(request)() as session:
        return _balance(await balance(session))


@router.get("/savings/entries", response_model=EntriesOut)
async def get_entries(
    request: Request,
    before_id: int | None = None,
    limit: int = Query(50, ge=1, le=MAX_ENTRIES),
) -> EntriesOut:
    """The history, newest first, in pages."""
    async with _sessions(request)() as session:
        page = await entries(session, before_id=before_id, limit=limit + 1)
    more = len(page) > limit
    page = page[:limit]
    return EntriesOut(
        entries=[_entry(e) for e in page], next_before_id=page[-1].id if more else None
    )


@router.post(
    "/savings/add", response_model=BalanceOut, responses={422: {"description": "Out of range"}}
)
async def post_add(request: Request, body: AmountIn) -> BalanceOut:
    with _as_http():
        async with _sessions(request)() as session:
            return _balance(await add_money(session, body.amount_paise, _now(request)))


@router.post(
    "/savings/take-out",
    response_model=BalanceOut,
    responses={422: {"description": "Out of range, or more than is available"}},
)
async def post_take_out(request: Request, body: AmountIn) -> BalanceOut:
    with _as_http():
        async with _sessions(request)() as session:
            return _balance(await take_out(session, body.amount_paise, _now(request)))


class OrderBody(BaseModel):
    """An order, in Kite's names; prices in paise."""

    tradingsymbol: str
    transaction_type: Literal["BUY", "SELL"]
    product: Literal["CNC", "MIS"]
    order_type: Literal["MARKET", "LIMIT", "SL-M"]
    quantity: int
    price_paise: int | None = None  # LIMIT
    trigger_price_paise: int | None = None  # SL-M


class PreviewOut(BaseModel):
    price_paise: int | None
    value_paise: int
    charges_paise: int
    total_paise: int  # a buy's cost with charges, or a sell's proceeds after them
    available_paise: int
    free_shares: int
    note: str
    errors: list[str]


class OrderOut(BaseModel):
    order_id: int
    tradingsymbol: str
    name: str
    exchange: str
    transaction_type: str
    product: str
    order_type: str
    quantity: int
    price_paise: int | None
    trigger_price_paise: int | None
    status: str  # OPEN, TRIGGER PENDING, COMPLETE, CANCELLED, REJECTED
    status_message: str | None
    tag: str | None
    placed_at: datetime
    average_price_paise: int | None  # the fill price
    filled_at: datetime | None
    charges_paise: int | None
    blocked_paise: int


def _order_in(body: OrderBody) -> OrderIn:
    return OrderIn(
        tradingsymbol=body.tradingsymbol,
        transaction_type=body.transaction_type,
        product=body.product,
        order_type=body.order_type,
        quantity=body.quantity,
        price_paise=body.price_paise,
        trigger_paise=body.trigger_price_paise,
    )


def _order_out(o: OrderView) -> OrderOut:
    return OrderOut(
        order_id=o.id,
        tradingsymbol=o.tradingsymbol,
        name=o.name,
        exchange=o.exchange,
        transaction_type=o.transaction_type,
        product=o.product,
        order_type=o.order_type,
        quantity=o.quantity,
        price_paise=o.price_paise,
        trigger_price_paise=o.trigger_paise,
        status=o.status,
        status_message=o.status_message,
        tag=o.tag,
        placed_at=o.created_at,
        average_price_paise=o.fill_paise,
        filled_at=o.filled_at,
        charges_paise=o.charges_paise,
        blocked_paise=o.blocked_paise,
    )


def _broker(request: Request) -> PaperBroker:
    broker: PaperBroker = request.app.state.broker
    return broker


@router.post("/orders/preview", response_model=PreviewOut)
async def post_preview(request: Request, body: OrderBody) -> PreviewOut:
    """Cost, charges, money available and when it would fill, with any problems in words."""
    p = await _broker(request).preview_order(_order_in(body))
    return PreviewOut(
        price_paise=p.price_paise,
        value_paise=p.value_paise,
        charges_paise=p.charges_paise,
        total_paise=p.total_paise,
        available_paise=p.available_paise,
        free_shares=p.free_shares,
        note=p.note,
        errors=p.errors,
    )


@router.post(
    "/orders",
    response_model=OrderOut,
    status_code=201,
    responses={422: {"description": "A problem with the order, in words"}},
)
async def post_order(request: Request, body: OrderBody) -> OrderOut:
    with _as_http():
        placed = await _broker(request).place_view(_order_in(body))
    return _order_out(placed)


@router.get("/orders", response_model=list[OrderOut])
async def get_orders(request: Request, limit: int = Query(100, ge=1, le=500)) -> list[OrderOut]:
    """Orders, newest first."""
    async with _sessions(request)() as session:
        return [_order_out(o) for o in await list_orders(session, limit)]


@router.post(
    "/orders/{order_id}/cancel",
    response_model=OrderOut,
    responses={404: {"description": "No such order"}, 409: {"description": "Not waiting"}},
)
async def post_cancel(request: Request, order_id: int) -> OrderOut:
    with _as_http():
        return _order_out(await _broker(request).cancel_view(order_id))


class SummaryOut(BaseModel):
    invested_paise: int
    current_paise: int
    pnl_paise: int
    pnl_pct: float | None  # a fraction: 0.012 is +1.2%
    today_pnl_paise: int
    today_pct: float | None
    realised_paise: int
    charges_paise: int
    overall_paise: int  # realised + unrealised − charges
    available_paise: int


class RowOut(BaseModel):
    tradingsymbol: str
    name: str
    product: str
    shares: int
    avg_paise: int
    price_paise: int
    value_paise: int
    cost_paise: int
    pnl_paise: int
    pnl_pct: float | None
    today_pnl_paise: int
    day_change_pct: float | None


class PortfolioOut(BaseModel):
    summary: SummaryOut
    holdings: list[RowOut]  # Delivery
    intraday: list[RowOut]


class DayOut(BaseModel):
    date: date
    pnl_paise: int
    value_paise: int  # savings at the day's end plus holdings at the close


class PositionDayOut(BaseModel):
    date: date
    shares: int  # at the close
    pnl_paise: int


class PositionOut(BaseModel):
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
    days: list[PositionDayOut]


class SettingsBody(BaseModel):
    squareoff_at: time


class SettingsOut(BaseModel):
    squareoff_at: str  # "15:20"


def _row(r: Row) -> RowOut:
    return RowOut(**vars(r))


def _source_id(request: Request) -> str:
    source_id: str = request.app.state.refresher.source.id
    return source_id


@router.get("/portfolio", response_model=PortfolioOut)
async def get_portfolio(request: Request) -> PortfolioOut:
    async with _sessions(request)() as session:
        summary, holdings, intraday = await portfolio(session, _source_id(request), _now(request))
    return PortfolioOut(
        summary=SummaryOut(**vars(summary)),
        holdings=[_row(r) for r in holdings],
        intraday=[_row(r) for r in intraday],
    )


@router.get("/portfolio/days", response_model=list[DayOut])
async def get_days(request: Request, limit: int = Query(30, ge=1, le=250)) -> list[DayOut]:
    """Your P&L and total value by trading day, newest first."""
    async with _sessions(request)() as session:
        days = await day_pnl(session, _source_id(request), _now(request), limit)
    return [DayOut(date=d.date, pnl_paise=d.pnl_paise, value_paise=d.value_paise) for d in days]


@router.get(
    "/portfolio/stocks/{symbol}",
    response_model=PositionOut,
    responses={404: {"description": "Not a Nifty 500 stock"}},
)
async def get_position(
    request: Request, symbol: str, limit: int = Query(30, ge=1, le=250)
) -> PositionOut:
    """Your shares of one stock, and your P&L on it by day (the stock page)."""
    if universe.stock(symbol) is None:
        raise HTTPException(404, f"{universe.normalise(symbol)} isn't in the Nifty 500.")
    async with _sessions(request)() as session:
        p = await stock_position(session, _source_id(request), symbol, _now(request), limit)
    return PositionOut(
        **{k: v for k, v in vars(p).items() if k != "days"},
        days=[PositionDayOut(**vars(d)) for d in p.days],
    )


@router.get("/trading/settings", response_model=SettingsOut)
async def get_settings(request: Request) -> SettingsOut:
    async with _sessions(request)() as session:
        return SettingsOut(squareoff_at=(await squareoff_at(session)).strftime("%H:%M"))


@router.put(
    "/trading/settings",
    response_model=SettingsOut,
    responses={422: {"description": "A time outside 3:00 pm to 3:25 pm"}},
)
async def put_settings(request: Request, body: SettingsBody) -> SettingsOut:
    with _as_http():
        async with _sessions(request)() as session:
            saved = await set_squareoff(session, body.squareoff_at)
    return SettingsOut(squareoff_at=saved.strftime("%H:%M"))
