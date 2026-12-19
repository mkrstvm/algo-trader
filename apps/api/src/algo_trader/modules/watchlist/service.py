"""Watchlists: up to 10 lists of up to 50 Nifty 500 stocks (Mock Trading Design §7.3).

Symbols are NSE symbols ("RELIANCE", "M&M"). Other modules learn which stocks are watched from
watched_symbols(), wired in main.py, never by reading these tables.
"""

from dataclasses import dataclass

from sqlalchemy import delete, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from algo_trader.modules.market import universe
from algo_trader.modules.watchlist.models import Watchlist, WatchlistItem

MAX_LISTS = 10
MAX_ITEMS = 50
MAX_NAME = 40
DEFAULT_NAME = "My watchlist"
LISTS_LOCK = "algo_trader.watchlists"  # advisory lock taken while the set of lists changes


@dataclass(frozen=True)
class WatchlistView:
    id: int
    name: str
    symbols: list[str]  # in the order added


class WatchlistError(Exception):
    """A request the rules refuse: `status` is the HTTP status, `message` the words to show."""

    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.message = message


def _no_such_list() -> WatchlistError:
    return WatchlistError(404, "No such watchlist.")


async def _lock_lists(session: AsyncSession) -> None:
    """Serialise changes to the set of lists (how many, and their names) until commit."""
    await session.execute(text("SELECT pg_advisory_xact_lock(hashtext(:k))"), {"k": LISTS_LOCK})


def _clean_name(name: str) -> str:
    name = name.strip()
    if not name:
        raise WatchlistError(422, "Give the list a name.")
    if len(name) > MAX_NAME:
        raise WatchlistError(422, f"Keep the name to {MAX_NAME} characters.")
    return name


async def _check_name_free(
    session: AsyncSession, name: str, *, other_than: int | None = None
) -> None:
    query = select(Watchlist.id).where(func.lower(Watchlist.name) == func.lower(name))
    if other_than is not None:
        query = query.where(Watchlist.id != other_than)
    if (await session.execute(query)).first() is not None:
        raise WatchlistError(409, f'You already have a list called "{name}".')


async def _symbols(session: AsyncSession, list_id: int) -> list[str]:
    rows = await session.execute(
        select(WatchlistItem.symbol)
        .where(WatchlistItem.watchlist_id == list_id)
        .order_by(WatchlistItem.id)
    )
    return list(rows.scalars())


async def _views(session: AsyncSession) -> list[WatchlistView]:
    lists = (
        await session.execute(select(Watchlist.id, Watchlist.name).order_by(Watchlist.id))
    ).all()
    items = await session.execute(
        select(WatchlistItem.watchlist_id, WatchlistItem.symbol).order_by(WatchlistItem.id)
    )
    symbols: dict[int, list[str]] = {list_id: [] for list_id, _ in lists}
    for list_id, symbol in items.all():
        if list_id in symbols:  # a list made between the two reads is left for next time
            symbols[list_id].append(symbol)
    return [WatchlistView(list_id, name, symbols[list_id]) for list_id, name in lists]


async def get_lists(session: AsyncSession) -> list[WatchlistView]:
    """Every list, oldest first. With none, makes "My watchlist" first."""
    views = await _views(session)
    if views:
        return views
    await _lock_lists(session)
    if not await session.scalar(select(func.count()).select_from(Watchlist)):
        session.add(Watchlist(name=DEFAULT_NAME))
        await session.flush()
    views = await _views(session)
    await session.commit()
    return views


async def create_list(session: AsyncSession, name: str) -> WatchlistView:
    name = _clean_name(name)
    await _lock_lists(session)
    if (await session.scalar(select(func.count()).select_from(Watchlist)) or 0) >= MAX_LISTS:
        raise WatchlistError(409, f"You can have up to {MAX_LISTS} watchlists.")
    await _check_name_free(session, name)
    watchlist = Watchlist(name=name)
    session.add(watchlist)
    await session.flush()
    view = WatchlistView(watchlist.id, watchlist.name, [])
    await session.commit()
    return view


async def rename_list(session: AsyncSession, list_id: int, name: str) -> WatchlistView:
    name = _clean_name(name)
    await _lock_lists(session)
    watchlist = await session.get(Watchlist, list_id)
    if watchlist is None:
        raise _no_such_list()
    await _check_name_free(session, name, other_than=list_id)
    watchlist.name = name
    view = WatchlistView(list_id, name, await _symbols(session, list_id))
    await session.commit()
    return view


async def delete_list(session: AsyncSession, list_id: int) -> None:
    """Delete a list and its stocks. The next get_lists() makes a new default if none are left."""
    gone = await session.scalar(
        delete(Watchlist).where(Watchlist.id == list_id).returning(Watchlist.id)
    )
    if gone is None:
        raise _no_such_list()
    await session.commit()


async def add_stock(session: AsyncSession, list_id: int, symbol: str) -> tuple[WatchlistView, bool]:
    """Add a stock to the end of a list. Returns the list and whether the stock is new to it."""
    symbol = universe.normalise(symbol)
    if universe.stock(symbol) is None:
        raise WatchlistError(422, f"{symbol} isn't in the Nifty 500.")
    # Lock the list's row, so two adds can't both pass the checks below.
    watchlist = await session.scalar(
        select(Watchlist).where(Watchlist.id == list_id).with_for_update()
    )
    if watchlist is None:
        raise _no_such_list()
    symbols = await _symbols(session, list_id)
    added = symbol not in symbols
    if added:
        if len(symbols) >= MAX_ITEMS:
            raise WatchlistError(
                409, "This list is full (50 stocks). Remove one first, or use another list."
            )
        session.add(WatchlistItem(watchlist_id=list_id, symbol=symbol))
        symbols.append(symbol)
    view = WatchlistView(list_id, watchlist.name, symbols)
    await session.commit()
    return view, added


async def remove_stock(session: AsyncSession, list_id: int, symbol: str) -> WatchlistView:
    """Take a stock off a list. A stock that isn't on it is fine."""
    watchlist = await session.get(Watchlist, list_id)
    if watchlist is None:
        raise _no_such_list()
    await session.execute(
        delete(WatchlistItem).where(
            WatchlistItem.watchlist_id == list_id,
            WatchlistItem.symbol == universe.normalise(symbol),
        )
    )
    view = WatchlistView(list_id, watchlist.name, await _symbols(session, list_id))
    await session.commit()
    return view


async def watched_symbols(session: AsyncSession) -> list[str]:
    """Every list's stocks, first added first, each once."""
    rows = await session.execute(select(WatchlistItem.symbol).order_by(WatchlistItem.id))
    return list(dict.fromkeys(rows.scalars()))
