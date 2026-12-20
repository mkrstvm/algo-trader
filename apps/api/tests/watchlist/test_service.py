"""Watchlist service: what other modules watch, and two changes at once."""

import asyncio

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from algo_trader.modules.watchlist.models import Watchlist, WatchlistItem
from algo_trader.modules.watchlist.service import (
    LISTS_LOCK,
    MAX_LISTS,
    WatchlistError,
    add_stock,
    create_list,
    get_lists,
    watched_symbols,
)


async def test_watched_symbols_dedupes_in_added_order(db: AsyncSession) -> None:
    [mine] = await get_lists(db)
    other = await create_list(db, "Other")
    await add_stock(db, mine.id, "TCS")
    await add_stock(db, other.id, "ABB")
    await add_stock(db, other.id, "TCS")
    await add_stock(db, mine.id, "M&M")
    assert await watched_symbols(db) == ["TCS", "ABB", "M&M"]


async def test_add_waits_for_another_add_to_the_same_list(db: AsyncSession) -> None:
    [mine] = await get_lists(db)
    async with AsyncSession(db.bind) as first, AsyncSession(db.bind) as second:
        # An add in flight holds the list's row...
        await first.execute(select(Watchlist).where(Watchlist.id == mine.id).with_for_update())
        task = asyncio.create_task(add_stock(second, mine.id, "TCS"))
        await asyncio.sleep(0.3)
        assert not task.done()  # ...so the second add waits for it,
        first.add(WatchlistItem(watchlist_id=mine.id, symbol="TCS"))
        await first.commit()
        view, added = await task  # then sees what it added.
    assert (view.symbols, added) == (["TCS"], False)


async def test_create_waits_for_another_change_to_the_lists(db: AsyncSession) -> None:
    await get_lists(db)
    for i in range(MAX_LISTS - 2):
        await create_list(db, f"L{i}")
    async with AsyncSession(db.bind) as first, AsyncSession(db.bind) as second:
        # A create in flight holds the lock...
        await first.execute(text("SELECT pg_advisory_xact_lock(hashtext(:k))"), {"k": LISTS_LOCK})
        task = asyncio.create_task(create_list(second, "Late"))
        await asyncio.sleep(0.3)
        assert not task.done()  # ...so the second create waits for it,
        first.add(Watchlist(name="Early"))
        await first.commit()
        try:
            await task  # then counts the list it made.
        except WatchlistError as e:
            assert (e.status, e.message) == (409, "You can have up to 10 watchlists.")
        else:
            raise AssertionError("an eleventh list was made")
