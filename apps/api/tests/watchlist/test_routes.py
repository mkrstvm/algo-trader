"""Watchlists API (Mock Trading Design §7.3, §7.9)."""

import asyncio
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from algo_trader.modules.market import universe
from algo_trader.modules.watchlist.models import WatchlistItem
from tests.watchlist.conftest import Api


async def first_list(api: Api) -> dict[str, Any]:
    lists: list[dict[str, Any]] = (await api.client.get("/api/watchlists")).json()
    return lists[0]


async def test_first_get_creates_default_list(api: Api) -> None:
    r = await api.client.get("/api/watchlists")
    assert r.status_code == 200
    [only] = r.json()
    assert (only["name"], only["items"]) == ("My watchlist", [])
    again = (await api.client.get("/api/watchlists")).json()
    assert [w["id"] for w in again] == [only["id"]]


async def test_create_rename_delete(api: Api) -> None:
    await first_list(api)
    r = await api.client.post("/api/watchlists", json={"name": "  Banks  "})
    assert r.status_code == 201
    banks = r.json()
    assert (banks["name"], banks["items"]) == ("Banks", [])
    r = await api.client.patch(f"/api/watchlists/{banks['id']}", json={"name": "Big banks"})
    assert r.status_code == 200 and r.json()["name"] == "Big banks"
    names = [w["name"] for w in (await api.client.get("/api/watchlists")).json()]
    assert names == ["My watchlist", "Big banks"]
    assert (await api.client.delete(f"/api/watchlists/{banks['id']}")).status_code == 204
    names = [w["name"] for w in (await api.client.get("/api/watchlists")).json()]
    assert names == ["My watchlist"]


async def test_name_rules(api: Api) -> None:
    mine = await first_list(api)
    r = await api.client.post("/api/watchlists", json={"name": "   "})
    assert (r.status_code, r.json()["detail"]) == (422, "Give the list a name.")
    r = await api.client.post("/api/watchlists", json={"name": "x" * 41})
    assert (r.status_code, r.json()["detail"]) == (422, "Keep the name to 40 characters.")
    r = await api.client.post("/api/watchlists", json={"name": "my WATCHLIST"})
    assert r.status_code == 409
    assert r.json()["detail"] == 'You already have a list called "my WATCHLIST".'
    # Renaming a list to itself in another case is fine.
    r = await api.client.patch(f"/api/watchlists/{mine['id']}", json={"name": "MY WATCHLIST"})
    assert r.status_code == 200 and r.json()["name"] == "MY WATCHLIST"


async def test_eleventh_list_is_refused(api: Api) -> None:
    await first_list(api)
    for i in range(9):
        assert (await api.client.post("/api/watchlists", json={"name": f"L{i}"})).status_code == 201
    r = await api.client.post("/api/watchlists", json={"name": "One too many"})
    assert (r.status_code, r.json()["detail"]) == (409, "You can have up to 10 watchlists.")


async def test_add_normalises_and_is_idempotent(api: Api) -> None:
    mine = await first_list(api)
    url = f"/api/watchlists/{mine['id']}/items"
    r = await api.client.post(url, json={"symbol": " reliance "})
    assert r.status_code == 201
    assert r.json()["items"] == [{"symbol": "RELIANCE", "name": "Reliance Industries Ltd."}]
    r = await api.client.post(url, json={"symbol": "RELIANCE"})
    assert r.status_code == 200
    assert len(r.json()["items"]) == 1


async def test_items_keep_the_order_added(api: Api) -> None:
    mine = await first_list(api)
    url = f"/api/watchlists/{mine['id']}/items"
    for s in ("TCS", "M&M", "ABB"):
        await api.client.post(url, json={"symbol": s})
    assert [i["symbol"] for i in (await first_list(api))["items"]] == ["TCS", "M&M", "ABB"]


async def test_add_unknown_symbol(api: Api) -> None:
    mine = await first_list(api)
    r = await api.client.post(f"/api/watchlists/{mine['id']}/items", json={"symbol": "nope"})
    assert (r.status_code, r.json()["detail"]) == (422, "NOPE isn't in the Nifty 500.")


async def test_list_full(api: Api) -> None:
    mine = await first_list(api)
    url = f"/api/watchlists/{mine['id']}/items"
    symbols = list(universe.stocks())
    for s in symbols[:50]:
        assert (await api.client.post(url, json={"symbol": s})).status_code == 201
    r = await api.client.post(url, json={"symbol": symbols[50]})
    assert r.status_code == 409
    assert r.json()["detail"] == (
        "This list is full (50 stocks). Remove one first, or use another list."
    )


async def test_unknown_list(api: Api) -> None:
    c = api.client
    for r in (
        await c.patch("/api/watchlists/999", json={"name": "X"}),
        await c.delete("/api/watchlists/999"),
        await c.post("/api/watchlists/999/items", json={"symbol": "TCS"}),
        await c.delete("/api/watchlists/999/items/TCS"),
    ):
        assert (r.status_code, r.json()["detail"]) == (404, "No such watchlist.")


async def test_remove_stock_and_delete_cascades(api: Api, db: AsyncSession) -> None:
    mine = await first_list(api)
    url = f"/api/watchlists/{mine['id']}/items"
    await api.client.post(url, json={"symbol": "TCS"})
    await api.client.post(url, json={"symbol": "M&M"})
    r = await api.client.delete(f"{url}/M%26M")
    assert r.status_code == 200 and [i["symbol"] for i in r.json()["items"]] == ["TCS"]
    assert (await api.client.delete(f"{url}/m%26m")).status_code == 200  # not there: fine
    assert (await api.client.delete(f"/api/watchlists/{mine['id']}")).status_code == 204
    count = (await db.execute(select(func.count()).select_from(WatchlistItem))).scalar_one()
    assert count == 0


async def test_delete_last_list_then_get_recreates_default(api: Api) -> None:
    mine = await first_list(api)
    assert (await api.client.delete(f"/api/watchlists/{mine['id']}")).status_code == 204
    [again] = (await api.client.get("/api/watchlists")).json()
    assert again["name"] == "My watchlist" and again["id"] != mine["id"]


async def test_concurrent_adds_keep_one(api: Api) -> None:
    mine = await first_list(api)
    url = f"/api/watchlists/{mine['id']}/items"
    a, b = await asyncio.gather(
        api.client.post(url, json={"symbol": "TCS"}), api.client.post(url, json={"symbol": "TCS"})
    )
    assert sorted([a.status_code, b.status_code]) == [200, 201]
    assert len((await first_list(api))["items"]) == 1


async def test_add_starts_quote_and_history_fetch(api: Api) -> None:
    mine = await first_list(api)
    url = f"/api/watchlists/{mine['id']}/items"
    await api.client.post(url, json={"symbol": "ABB"})
    await api.client.post(url, json={"symbol": "RELIANCE"})
    await api.client.post(url, json={"symbol": "ABB"})  # already there: nothing new
    assert api.recorded.fetches == [["ABB"], ["RELIANCE"]]
    assert api.recorded.histories == [["ABB.NS"]]  # RELIANCE is in the Nifty 50: already cached


async def test_concurrent_first_gets_make_one_default(api: Api) -> None:
    a, b = await asyncio.gather(
        api.client.get("/api/watchlists"), api.client.get("/api/watchlists")
    )
    assert (a.status_code, b.status_code) == (200, 200)
    assert a.json() == b.json() and len(a.json()) == 1


async def test_watched_stocks_feed_the_prices_job_and_refresh(api: Api) -> None:
    """main.py wiring: the prices job fetches every watched stock; the daily refresh adds the
    watched stocks outside the Nifty 50 (the Nifty 50 is always refreshed)."""
    mine = await first_list(api)
    other = (await api.client.post("/api/watchlists", json={"name": "Other"})).json()
    await api.client.post(f"/api/watchlists/{mine['id']}/items", json={"symbol": "ABB"})
    await api.client.post(f"/api/watchlists/{other['id']}/items", json={"symbol": "RELIANCE"})
    await api.client.post(f"/api/watchlists/{other['id']}/items", json={"symbol": "ABB"})
    assert await api.app.state.prices.symbols() == ["ABB", "RELIANCE"]
    assert await api.app.state.refresher.extra_symbols() == ["ABB.NS"]
