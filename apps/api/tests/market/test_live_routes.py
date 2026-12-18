"""Quotes and the market session over HTTP (Mock Trading Design §7.2, §7.9)."""

from collections.abc import AsyncIterator
from datetime import date, datetime
from zoneinfo import ZoneInfo

import pandas as pd
import pytest
from asgi_lifespan import LifespanManager
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from algo_trader.main import create_app
from algo_trader.modules.market.models import DailyBar
from algo_trader.modules.market.quotes import store_bars
from tests.conftest import make_settings
from tests.market.fakes import FakeSource, minute_bars

IST = ZoneInfo("Asia/Kolkata")
NOW = datetime(2026, 12, 18, 11, 0, tzinfo=IST)  # a Friday, market open

type AppClient = tuple[FastAPI, AsyncClient]


@pytest.fixture
async def app_client(db: AsyncSession, migrated_url: str) -> AsyncIterator[AppClient]:
    app = create_app(
        make_settings(database_url=migrated_url), data_source=FakeSource([]), clock=lambda: NOW
    )
    async with (
        LifespanManager(app),
        AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c,
    ):
        yield app, c


class Recorder:
    def __init__(self) -> None:
        self.calls: list[list[str]] = []

    def __call__(self, symbols: list[str]) -> None:
        self.calls.append(list(symbols))


def record_fetches(app: FastAPI) -> Recorder:
    rec = Recorder()
    app.state.prices.fetch_soon = rec
    return rec


async def seed(db: AsyncSession) -> None:
    for symbol, close in (("RELIANCE.NS", 1250.0), ("TCS.NS", 3400.0)):
        db.add(
            DailyBar(
                source="fake",
                symbol=symbol,
                date=date(2026, 12, 17),
                open=close,
                high=close,
                low=close,
                close=close,
                adj_close=close,
                volume=1,
            )
        )
    await db.commit()
    bars = pd.concat(
        [
            minute_bars("RELIANCE", datetime(2026, 12, 18, 10, 58, tzinfo=IST), [1260, 1275]),
            minute_bars("TCS", datetime(2026, 12, 18, 10, 58, tzinfo=IST), [3366]),
            minute_bars("^NSEI", datetime(2026, 12, 18, 10, 58, tzinfo=IST), [24600, 24612.3]),
        ]
    )
    await store_bars(db, "fake", bars, NOW)


async def test_quotes_route(db: AsyncSession, app_client: AppClient) -> None:
    app, c = app_client
    record_fetches(app)
    await seed(db)
    r = await c.get("/api/quotes", params={"symbols": "reliance,TCS,RELIANCE"})
    assert r.status_code == 200
    rows = r.json()
    assert [q["symbol"] for q in rows] == ["RELIANCE", "TCS"]
    rel = rows[0]
    assert rel["name"] == "Reliance Industries Ltd."
    assert (rel["kind"], rel["price"], rel["prev_close"], rel["change"]) == (
        "minute",
        1275,
        1250,
        25,
    )
    assert rel["change_pct"] == pytest.approx(0.02)
    assert rel["as_of"] == "2026-12-18T05:29:00Z"
    assert rows[1]["change"] == -34


async def test_quotes_rejects_unknown(app_client: AppClient) -> None:
    _, c = app_client
    r = await c.get("/api/quotes", params={"symbols": "RELIANCE,nope"})
    assert r.status_code == 422
    assert r.json()["detail"] == "NOPE isn't in the Nifty 500."


async def test_quotes_limit(app_client: AppClient) -> None:
    _, c = app_client
    from algo_trader.modules.market import universe

    many = ",".join(list(universe.stocks())[:101])
    assert (await c.get("/api/quotes", params={"symbols": many})).status_code == 422
    assert (await c.get("/api/quotes", params={"symbols": " , "})).status_code == 422


async def test_quotes_fetch_missing_soon(db: AsyncSession, app_client: AppClient) -> None:
    app, c = app_client
    rec = record_fetches(app)
    await seed(db)
    r = await c.get("/api/quotes", params={"symbols": "RELIANCE,ABB"})
    assert [q["kind"] for q in r.json()] == ["minute", "none"]
    assert rec.calls == [["ABB"]]


async def test_session_route(db: AsyncSession, app_client: AppClient) -> None:
    _, c = app_client
    await seed(db)
    body = (await c.get("/api/market/session")).json()
    assert (body["status"], body["label"], body["stale"]) == ("open", "Open", False)
    assert body["last_update_at"] is None
    assert body["nifty"]["name"] == "Nifty 50"
    assert body["nifty"]["price"] == 24612.3


async def test_market_status_has_prices_job(app_client: AppClient) -> None:
    _, c = app_client
    prices = (await c.get("/api/market/status")).json()["prices"]
    assert prices == {
        "last_run_at": None,
        "last_success_at": None,
        "last_error": None,
        "symbols": 0,
        "retry_at": None,
    }


def test_yahoo_is_an_intraday_source() -> None:
    from algo_trader.core.plugins import IntradaySource
    from algo_trader.plugins.data.yahoo import YahooDataSource

    assert isinstance(YahooDataSource(), IntradaySource)
    assert not isinstance(FakeSource([]), IntradaySource)
