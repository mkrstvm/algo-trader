"""Portfolio, today's P&L and the day-by-day P&L (Mock Trading Design §7.7).

16 Dec 2026 is a Wednesday, 17 a Thursday, 18 a Friday, 19 a Saturday.
"""

from datetime import date, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from algo_trader.modules.market.models import DailyBar
from algo_trader.modules.market.quotes import store_bars
from algo_trader.modules.trading.models import SavingsEntry
from algo_trader.modules.trading.orders import Market, OrderIn, place
from algo_trader.modules.trading.portfolio import day_pnl, portfolio, stock_position
from algo_trader.modules.trading.savings import add_money, balance, take_out
from tests.market.fakes import minute_bars
from tests.trading.conftest import Api, ist

SRC = "fake"
SQ = ist(18, 15, 20).timetz().replace(tzinfo=None)
SATURDAY = ist(19, 12, 0)


async def closes(db: AsyncSession, symbol: str, by_day: dict[int, float]) -> None:
    for d, close in by_day.items():
        db.add(
            DailyBar(
                source=SRC,
                symbol=symbol,
                date=date(2026, 12, d),
                open=close,
                high=close,
                low=close,
                close=close,
                adj_close=close,
                volume=1,
            )
        )
    await db.commit()


async def calendar(db: AsyncSession, *days: int) -> None:
    await closes(db, "^NSEI", {d: 26_000.0 + d for d in days})


async def trade(
    db: AsyncSession,
    side: str,
    qty: int,
    paise: int,
    at: datetime,
    *,
    product: str = "CNC",
    symbol: str = "RELIANCE",
) -> None:
    """A market order that fills at once at `paise`."""
    market = Market(price_paise=paise, bar_at=at, fresh=True, open=True)
    order = OrderIn(symbol, side, product, "MARKET", qty)  # type: ignore[arg-type]
    await place(db, order, market, at, SQ)


async def two_days(db: AsyncSession) -> None:
    """Day 1 (Thu): buy 10 at ₹1,000; close ₹1,010. Day 2 (Fri): sell 4 at ₹1,030, buy 2 at
    ₹1,020; close ₹1,040."""
    await calendar(db, 16, 17, 18)
    await closes(db, "RELIANCE.NS", {16: 1000.0, 17: 1010.0, 18: 1040.0})
    await add_money(db, 10_000_000, ist(16, 10, 0))
    await trade(db, "BUY", 10, 100_000, ist(17, 11, 0))
    await trade(db, "SELL", 4, 103_000, ist(18, 11, 0))
    await trade(db, "BUY", 2, 102_000, ist(18, 11, 5))


async def test_day_pnl_with_buys_and_sells(db: AsyncSession) -> None:
    await two_days(db)
    days = await day_pnl(db, SRC, SATURDAY, limit=3)
    assert [(d.date, d.pnl_paise) for d in days] == [
        (date(2026, 12, 18), 30_000),  # (8x104,000 + 4x103,000) − (10x101,000 + 2x102,000)
        (date(2026, 12, 17), 10_000),  # 10x101,000 − 10x100,000
        (date(2026, 12, 16), 0),
    ]
    only = await day_pnl(db, SRC, SATURDAY, limit=2, symbol="RELIANCE")
    assert [d.pnl_paise for d in only] == [30_000, 10_000]
    nothing = await day_pnl(db, SRC, SATURDAY, limit=2, symbol="TCS")
    assert [(d.pnl_paise, d.value_paise) for d in nothing] == [(0, 0), (0, 0)]


async def test_days_value_includes_savings(db: AsyncSession) -> None:
    await two_days(db)
    fri, thu = (await day_pnl(db, SRC, SATURDAY, limit=2))[:2]
    assert fri.value_paise == (await balance(db)).balance_paise + 8 * 104_000
    last_thu = await db.scalar(
        select(SavingsEntry.balance_paise)
        .where(SavingsEntry.at < ist(18, 0, 0))
        .order_by(SavingsEntry.id.desc())
        .limit(1)
    )
    assert last_thu is not None
    assert thu.value_paise == last_thu + 10 * 101_000
    stock_only = await day_pnl(db, SRC, SATURDAY, limit=1, symbol="RELIANCE")
    assert stock_only[0].value_paise == 8 * 104_000


async def test_stock_position_days(db: AsyncSession) -> None:
    await two_days(db)
    p = await stock_position(db, SRC, "RELIANCE", SATURDAY, limit=2)
    assert p.shares == 8
    assert [(d.date, d.shares, d.pnl_paise) for d in p.days] == [
        (date(2026, 12, 18), 8, 30_000),
        (date(2026, 12, 17), 10, 10_000),
    ]
    none = await stock_position(db, SRC, "TCS", SATURDAY, limit=2)
    assert (none.shares, none.avg_paise, none.pnl_paise) == (0, None, 0)


async def test_summary_and_rows(db: AsyncSession) -> None:
    await calendar(db, 16, 17)
    await closes(db, "RELIANCE.NS", {16: 1000.0, 17: 1010.0})
    await add_money(db, 10_000_000, ist(18, 9, 0))
    await trade(db, "BUY", 10, 100_000, ist(18, 10, 0))
    await store_bars(db, SRC, minute_bars("RELIANCE", ist(18, 11, 0), [1020.0]), ist(18, 11, 1))
    summary, rows, intraday = await portfolio(db, SRC, ist(18, 11, 1))
    assert intraday == []
    [r] = rows
    assert (r.tradingsymbol, r.name, r.product, r.shares) == (
        "RELIANCE",
        "Reliance Industries Ltd.",
        "CNC",
        10,
    )
    assert (r.avg_paise, r.price_paise, r.value_paise, r.cost_paise) == (
        100_000,
        102_000,
        1_020_000,
        1_000_000,
    )
    assert (r.pnl_paise, r.today_pnl_paise) == (20_000, 20_000)
    assert r.pnl_pct is not None and abs(r.pnl_pct - 0.02) < 1e-9
    assert r.day_change_pct is not None and abs(r.day_change_pct - (1020 / 1010 - 1)) < 1e-9
    assert (summary.invested_paise, summary.current_paise, summary.pnl_paise) == (
        1_000_000,
        1_020_000,
        20_000,
    )
    assert summary.today_pnl_paise == 20_000
    assert summary.today_pct is None  # nothing held at the previous close
    assert summary.available_paise == (await balance(db)).available_paise


async def test_intraday_rows_are_separate(db: AsyncSession) -> None:
    await calendar(db, 17)
    await closes(db, "RELIANCE.NS", {17: 1010.0})
    await add_money(db, 10_000_000, ist(18, 9, 0))
    await trade(db, "BUY", 3, 100_000, ist(18, 10, 0))
    await trade(db, "BUY", 5, 100_000, ist(18, 10, 1), product="MIS")
    summary, rows, intraday = await portfolio(db, SRC, ist(18, 16, 0))
    assert [(r.product, r.shares) for r in rows] == [("CNC", 3)]
    assert [(r.product, r.shares) for r in intraday] == [("MIS", 5)]
    assert summary.invested_paise == 800_000


async def test_overall_identity(db: AsyncSession) -> None:
    await two_days(db)
    await add_money(db, 500_000, ist(18, 12, 0))
    await take_out(db, 200_000, ist(18, 12, 1))
    await trade(db, "BUY", 5, 101_000, ist(18, 12, 2), product="MIS")
    await trade(db, "SELL", 2, 105_000, ist(18, 12, 3), product="MIS")
    summary, *_ = await portfolio(db, SRC, SATURDAY)
    added_net = 10_000_000 + 500_000 - 200_000
    bal = (await balance(db)).balance_paise
    assert summary.charges_paise > 0
    assert summary.overall_paise == bal + summary.current_paise - added_net
    assert summary.overall_paise == (
        summary.realised_paise + summary.pnl_paise - summary.charges_paise
    )


async def test_portfolio_routes(api: Api, db: AsyncSession) -> None:
    await two_days(db)
    api.clock.now = SATURDAY
    body = (await api.client.get("/api/portfolio")).json()
    assert body["summary"]["invested_paise"] > 0
    assert [r["tradingsymbol"] for r in body["holdings"]] == ["RELIANCE"]
    days = (await api.client.get("/api/portfolio/days", params={"limit": 2})).json()
    assert [(d["date"], d["pnl_paise"]) for d in days] == [
        ("2026-12-18", 30_000),
        ("2026-12-17", 10_000),
    ]
    assert (await api.client.get("/api/portfolio/days", params={"limit": 251})).status_code == 422
    held = (await api.client.get("/api/portfolio/stocks/reliance")).json()
    assert held["shares"] == 8 and held["days"][0]["pnl_paise"] == 30_000
    assert (await api.client.get("/api/portfolio/stocks/NOSUCH")).status_code == 404
