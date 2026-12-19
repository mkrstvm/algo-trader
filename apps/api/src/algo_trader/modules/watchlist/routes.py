"""Watchlists API (Mock Trading Design §7.3). Symbols are NSE symbols ("RELIANCE", "M&M")."""

from collections.abc import Iterator
from contextlib import contextmanager

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from algo_trader.modules.market import universe
from algo_trader.modules.market.jobs import MarketRefresher
from algo_trader.modules.market.quotes import PricesJob
from algo_trader.modules.watchlist.service import (
    WatchlistError,
    WatchlistView,
    add_stock,
    create_list,
    delete_list,
    get_lists,
    remove_stock,
    rename_list,
)

router = APIRouter(prefix="/api")


class WatchlistItemOut(BaseModel):
    symbol: str
    name: str


class WatchlistOut(BaseModel):
    id: int
    name: str
    items: list[WatchlistItemOut]  # in the order added


class NameIn(BaseModel):
    name: str


class SymbolIn(BaseModel):
    symbol: str


def _sessions(request: Request) -> async_sessionmaker[AsyncSession]:
    maker: async_sessionmaker[AsyncSession] = request.app.state.sessionmaker
    return maker


def _name(symbol: str) -> str:
    known = universe.stock(symbol)
    return known.name if known else symbol


def _out(view: WatchlistView) -> WatchlistOut:
    return WatchlistOut(
        id=view.id,
        name=view.name,
        items=[WatchlistItemOut(symbol=s, name=_name(s)) for s in view.symbols],
    )


@contextmanager
def _as_http() -> Iterator[None]:
    try:
        yield
    except WatchlistError as e:
        raise HTTPException(e.status, e.message) from e


@router.get("/watchlists", response_model=list[WatchlistOut])
async def list_watchlists(request: Request) -> list[WatchlistOut]:
    """Every watchlist, oldest first. The first call makes "My watchlist"."""
    async with _sessions(request)() as session:
        return [_out(v) for v in await get_lists(session)]


@router.post(
    "/watchlists",
    response_model=WatchlistOut,
    status_code=201,
    responses={409: {"description": "Ten lists already, or the name is taken"}},
)
async def new_watchlist(request: Request, body: NameIn) -> WatchlistOut:
    async with _sessions(request)() as session:
        with _as_http():
            return _out(await create_list(session, body.name))


@router.patch(
    "/watchlists/{list_id}",
    response_model=WatchlistOut,
    responses={404: {"description": "No such list"}, 409: {"description": "Name taken"}},
)
async def rename_watchlist(request: Request, list_id: int, body: NameIn) -> WatchlistOut:
    async with _sessions(request)() as session:
        with _as_http():
            return _out(await rename_list(session, list_id, body.name))


@router.delete(
    "/watchlists/{list_id}", status_code=204, responses={404: {"description": "No such list"}}
)
async def delete_watchlist(request: Request, list_id: int) -> Response:
    async with _sessions(request)() as session:
        with _as_http():
            await delete_list(session, list_id)
    return Response(status_code=204)


@router.post(
    "/watchlists/{list_id}/items",
    response_model=WatchlistOut,
    status_code=201,
    responses={
        200: {"model": WatchlistOut, "description": "Already in the list"},
        404: {"description": "No such list"},
        409: {"description": "The list is full"},
        422: {"description": "Not a Nifty 500 stock"},
    },
)
async def add_to_watchlist(
    request: Request, response: Response, list_id: int, body: SymbolIn
) -> WatchlistOut:
    """Add a stock to the end of a list: 201, or 200 if it's already there. A new stock's price
    is fetched in the background, and its daily history too if it's outside the Nifty 50."""
    async with _sessions(request)() as session:
        with _as_http():
            view, added = await add_stock(session, list_id, body.symbol)
    if added:
        symbol = universe.normalise(body.symbol)
        prices: PricesJob = request.app.state.prices
        prices.fetch_soon([symbol])
        if universe.yahoo(symbol) not in universe.nifty50():  # the Nifty 50 is always cached
            refresher: MarketRefresher = request.app.state.refresher
            refresher.load_history([universe.yahoo(symbol)])
    else:
        response.status_code = 200
    return _out(view)


@router.delete(
    "/watchlists/{list_id}/items/{symbol}",
    response_model=WatchlistOut,
    responses={404: {"description": "No such list"}},
)
async def remove_from_watchlist(request: Request, list_id: int, symbol: str) -> WatchlistOut:
    """Take a stock off a list (fine if it isn't on it)."""
    async with _sessions(request)() as session:
        with _as_http():
            return _out(await remove_stock(session, list_id, symbol))
