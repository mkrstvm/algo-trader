"""A stock's page: price, chart, 52 weeks and day by day (Mock Trading Design §7.4)."""

from datetime import date, datetime, timedelta

import pandas as pd
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from algo_trader.modules.market.models import DailyBar
from algo_trader.modules.market.quotes import store_bars
from tests.market.conftest import IST, NOW, AppClient, record_fetches, record_history
from tests.market.fakes import minute_bars


def bar(
    symbol: str, day: date, close: float, *, low: float | None = None, high: float | None = None
) -> DailyBar:
    """A cached daily bar. adj_close differs from close, so a test sees which one is used."""
    return DailyBar(
        source="fake",
        symbol=symbol,
        date=day,
        open=close,
        high=close + 5 if high is None else high,
        low=close - 5 if low is None else low,
        close=close,
        adj_close=close * 0.9,
        volume=1,
    )


async def test_stock_month_points_and_52_weeks(db: AsyncSession, app_client: AppClient) -> None:
    app, c = app_client
    record_fetches(app)
    days = [d.date() for d in pd.bdate_range("2025-12-10", "2026-12-17")]
    extremes = {
        date(2025, 12, 15): (900.0, 9999.0),  # before the 52 weeks
        date(2025, 12, 16): (1.0, 1100.0),  # before the 52 weeks
        date(2026, 3, 2): (900.0, 5000.0),
        date(2026, 6, 1): (850.0, 1100.0),
    }
    for i, d in enumerate(days):
        low, high = extremes.get(d, (900.0, 1100.0))
        db.add(bar("RELIANCE.NS", d, 1000.0 + i, low=low, high=high))
    await db.commit()

    body = (await c.get("/api/stocks/RELIANCE")).json()
    assert (body["symbol"], body["name"], body["industry"]) == (
        "RELIANCE",
        "Reliance Industries Ltd.",
        "Oil Gas & Consumable Fuels",
    )
    assert (body["range"], body["history_loading"]) == ("1m", False)
    assert (body["week52_low"], body["week52_high"]) == (850, 5000)
    assert body["quote"]["kind"] == "close"

    def expected(days_back: int) -> list[dict[str, object]]:
        start = date(2026, 12, 17) - timedelta(days=days_back)
        return [{"t": d.isoformat(), "close": 1000.0 + i} for i, d in enumerate(days) if d >= start]

    assert body["points"] == expected(30)
    for range_, days_back in (("6m", 182), ("1y", 365)):
        r = await c.get("/api/stocks/RELIANCE", params={"range": range_})
        assert r.json()["points"] == expected(days_back)


async def test_52_weeks_include_today(db: AsyncSession, app_client: AppClient) -> None:
    app, c = app_client
    record_fetches(app)
    db.add(bar("TCS.NS", date(2026, 12, 17), 3400, low=3300, high=3500))
    await db.commit()
    await store_bars(
        db, "fake", minute_bars("TCS", datetime(2026, 12, 18, 10, 58, tzinfo=IST), [3600]), NOW
    )
    body = (await c.get("/api/stocks/TCS")).json()
    assert (body["week52_low"], body["week52_high"]) == (3300, 3601)


async def test_stock_today_points_from_intraday(db: AsyncSession, app_client: AppClient) -> None:
    app, c = app_client
    fetches = record_fetches(app)
    db.add(bar("RELIANCE.NS", date(2026, 12, 17), 1250))
    db.add(bar("TCS.NS", date(2026, 12, 17), 3400))
    await db.commit()
    bars = pd.concat(
        [
            minute_bars("RELIANCE", datetime(2026, 12, 17, 15, 28, tzinfo=IST), [1240, 1250]),
            minute_bars("RELIANCE", datetime(2026, 12, 18, 10, 58, tzinfo=IST), [1260, 1275]),
        ]
    )
    await store_bars(db, "fake", bars, NOW)

    body = (await c.get("/api/stocks/RELIANCE", params={"range": "1d"})).json()
    assert body["points"] == [
        {"t": "2026-12-18T05:28:00Z", "close": 1260},
        {"t": "2026-12-18T05:29:00Z", "close": 1275},
    ]
    assert fetches.calls == []

    body = (await c.get("/api/stocks/TCS", params={"range": "1d"})).json()
    assert body["points"] == []
    assert fetches.calls == [["TCS"]]


async def test_stock_without_history_starts_loading(app_client: AppClient) -> None:
    app, c = app_client
    fetches = record_fetches(app)
    history = record_history(app)
    body = (await c.get("/api/stocks/ABB")).json()
    assert body["history_loading"] is True
    assert (body["points"], body["week52_low"], body["week52_high"]) == ([], None, None)
    assert body["quote"]["kind"] == "none"
    assert history.calls == [["ABB.NS"]]
    assert fetches.calls == [["ABB"]]


async def test_viewed_stocks_are_kept_fresh(app_client: AppClient) -> None:
    """A stock on screen is fetched with the watched stocks, not just once."""
    app, c = app_client
    record_fetches(app)
    record_history(app)
    await c.get("/api/stocks/TCS")
    await c.get("/api/quotes", params={"symbols": "ABB,TCS"})
    assert app.state.prices.recently_viewed() == ["TCS", "ABB"]


async def test_stock_with_ampersand(app_client: AppClient) -> None:
    app, c = app_client
    record_fetches(app)
    record_history(app)
    r = await c.get("/api/stocks/M%26M")
    assert r.status_code == 200
    assert (r.json()["symbol"], r.json()["name"]) == ("M&M", "Mahindra & Mahindra Ltd.")
    assert (await c.get("/api/stocks/bajaj-auto")).json()["symbol"] == "BAJAJ-AUTO"


async def test_stock_unknown_is_404(app_client: AppClient) -> None:
    _, c = app_client
    for path in ("/api/stocks/nope", "/api/stocks/nope/days"):
        r = await c.get(path)
        assert (r.status_code, r.json()["detail"]) == (404, "NOPE isn't in the Nifty 500.")
    assert (await c.get("/api/stocks/TCS", params={"range": "5y"})).status_code == 422


async def test_days_newest_first_with_changes(db: AsyncSession, app_client: AppClient) -> None:
    _, c = app_client
    for d, close in ((15, 100.0), (16, 110.0), (17, 99.0)):
        db.add(bar("TCS.NS", date(2026, 12, d), close))
    await db.commit()
    rows = (await c.get("/api/stocks/TCS/days")).json()
    assert [(r["date"], r["close"], r["so_far"]) for r in rows] == [
        ("2026-12-17", 99, False),
        ("2026-12-16", 110, False),
        ("2026-12-15", 100, False),
    ]
    assert [r["change"] for r in rows] == [-11, 10, None]
    assert [r["change_pct"] for r in rows] == [pytest.approx(-0.1), pytest.approx(0.1), None]


async def test_days_today_row_from_quote_so_far(db: AsyncSession, app_client: AppClient) -> None:
    _, c = app_client
    for d, close in ((16, 1240.0), (17, 1250.0)):
        db.add(bar("RELIANCE.NS", date(2026, 12, d), close))
    await db.commit()
    start = datetime(2026, 12, 18, 10, 58, tzinfo=IST)
    await store_bars(db, "fake", minute_bars("RELIANCE", start, [1260, 1275]), NOW)
    rows = (await c.get("/api/stocks/RELIANCE/days", params={"limit": 2})).json()
    assert [(r["date"], r["close"], r["change"], r["so_far"]) for r in rows] == [
        ("2026-12-18", 1275, 25, True),
        ("2026-12-17", 1250, 10, False),
    ]
    assert rows[0]["change_pct"] == pytest.approx(0.02)


async def test_days_limit_bounds(db: AsyncSession, app_client: AppClient) -> None:
    _, c = app_client
    for d, close in ((15, 100.0), (16, 110.0), (17, 99.0)):
        db.add(bar("TCS.NS", date(2026, 12, d), close))
    await db.commit()
    for limit in (0, 251):
        assert (await c.get("/api/stocks/TCS/days", params={"limit": limit})).status_code == 422
    rows = (await c.get("/api/stocks/TCS/days", params={"limit": 2})).json()
    assert [(r["date"], r["change"]) for r in rows] == [("2026-12-17", -11), ("2026-12-16", 10)]
    assert (await c.get("/api/stocks/ABB/days", params={"limit": 250})).json() == []
