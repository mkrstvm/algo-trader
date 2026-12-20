"""Practice trading API (Mock Trading Design §7.9). Money is integer paise in `*_paise` fields."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import datetime

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from algo_trader.modules.trading.savings import (
    Balance,
    Entry,
    TradingError,
    add_money,
    balance,
    entries,
    take_out,
)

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
