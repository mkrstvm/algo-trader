"""Waiting orders, the intraday square-off and the close (Mock Trading Design §7.6).

18 Dec 2026 is a Friday, 19 Dec a Saturday, 21 Dec a Monday and 22 Dec a Tuesday.
"""

from datetime import datetime, time

import pandas as pd
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from algo_trader.core.plugins import INTRADAY_COLUMNS
from algo_trader.modules.market.jobs import MarketRefresher, make_scheduler
from algo_trader.modules.market.quotes import store_bars
from algo_trader.modules.trading.engine import (
    BrokerJob,
    check_waiting,
    close_day,
    square_off,
    trading_symbols,
)
from algo_trader.modules.trading.models import Holding, Order
from algo_trader.modules.trading.orders import Market, OrderIn, place
from algo_trader.modules.trading.savings import add_money, balance
from tests.market.conftest import small_fake
from tests.market.fakes import Clock
from tests.trading.conftest import Api, ist

SRC = "fake"  # the 1-minute source, and the daily one
SQ = time(15, 20)
PRICE = 128_450  # ₹1,284.50, the price the ticket saw

type Bar = tuple[datetime, float, float, float, float]  # start, open, high, low, close


def flat(at: datetime, price: float) -> Bar:
    return (at, price, price, price, price)


def frame(symbol: str, bars: list[Bar]) -> pd.DataFrame:
    rows = [
        {
            "symbol": symbol,
            "at": pd.Timestamp(at).tz_convert("UTC"),
            "open": o,
            "high": h,
            "low": lo,
            "close": c,
            "volume": 100,
        }
        for at, o, h, lo, c in bars
    ]
    return pd.DataFrame(rows, columns=list(INTRADAY_COLUMNS))


async def prices(
    db: AsyncSession, fetched_at: datetime, bars: list[Bar], symbol: str = "RELIANCE"
) -> None:
    """Store one fetch: the stock's bars, and the Nifty 50's at the same minutes."""
    nifty = [flat(at, 26_000.0) for at, *_ in bars]
    both = pd.concat([frame(symbol, bars), frame("^NSEI", nifty)], ignore_index=True)
    await store_bars(db, SRC, both, fetched_at)


def stale(bar_at: datetime | None, *, open_: bool = True) -> Market:
    """The ticket's price can't fill the order now, so it waits for new bars."""
    return Market(price_paise=PRICE, bar_at=bar_at, fresh=False, open=open_)


def fresh() -> Market:
    return Market(price_paise=PRICE, bar_at=ist(18, 10, 59), fresh=True, open=True)


def buy(kind: str = "MARKET", price: int | None = None, product: str = "CNC") -> OrderIn:
    return OrderIn(
        tradingsymbol="RELIANCE",
        transaction_type="BUY",
        product=product,  # type: ignore[arg-type]
        order_type=kind,  # type: ignore[arg-type]
        quantity=10,
        price_paise=price,
    )


def sell(kind: str, price: int | None = None, trigger: int | None = None) -> OrderIn:
    return OrderIn(
        tradingsymbol="RELIANCE",
        transaction_type="SELL",
        product="CNC",
        order_type=kind,  # type: ignore[arg-type]
        quantity=10,
        price_paise=price,
        trigger_paise=trigger,
    )


async def put(db: AsyncSession, order: OrderIn, market: Market, now: datetime) -> Order:
    view = await place(db, order, market, now, SQ)
    row = await db.get(Order, view.id)
    assert row is not None
    await db.refresh(row)
    return row


async def hold(db: AsyncSession, shares: int, cost: int) -> None:
    db.add(Holding(tradingsymbol="RELIANCE", product="CNC", shares=shares, cost_paise=cost))
    await db.commit()


async def again(db: AsyncSession, order: Order) -> Order:
    await db.refresh(order)
    return order


async def squared_off(db: AsyncSession) -> list[Order]:
    rows = await db.scalars(select(Order).where(Order.tag == "Auto square-off"))
    return list(rows.all())


async def intraday_shares(db: AsyncSession) -> int:
    row = await db.get(Holding, ("RELIANCE", "MIS"))
    assert row is not None
    await db.refresh(row)
    return row.shares


async def test_market_order_fills_at_next_bar_open(db: AsyncSession) -> None:
    await add_money(db, 2_000_000, ist(18, 11, 0))
    o = await put(db, buy(), stale(ist(18, 10, 58)), ist(18, 11, 0))
    assert (o.status, o.placed_bar_at) == ("OPEN", ist(18, 10, 58))
    await prices(
        db,
        ist(18, 11, 2),
        [
            flat(ist(18, 10, 58), 1284.0),  # the bar the app had: not new
            (ist(18, 10, 59), 1285.0, 1287.0, 1284.0, 1286.0),
            flat(ist(18, 11, 0), 1290.0),
        ],
    )
    assert await check_waiting(db, SRC, ist(18, 11, 2)) == [o.id]
    o = await again(db, o)
    assert (o.status, o.fill_paise, o.filled_at) == ("COMPLETE", 128_500, ist(18, 10, 59))


async def test_limit_buy_fills_at_limit(db: AsyncSession) -> None:
    await add_money(db, 2_000_000, ist(18, 11, 0))
    o = await put(db, buy("LIMIT", 128_000), stale(ist(18, 10, 58)), ist(18, 11, 0))
    await prices(
        db,
        ist(18, 11, 2),
        [
            (ist(18, 10, 59), 1284.0, 1285.0, 1282.0, 1283.0),  # low ₹1,282: above the limit
            (ist(18, 11, 0), 1281.0, 1282.0, 1279.5, 1280.0),
        ],
    )
    assert await check_waiting(db, SRC, ist(18, 11, 2)) == [o.id]
    o = await again(db, o)
    assert (o.fill_paise, o.filled_at, o.blocked_paise) == (128_000, ist(18, 11, 0), 0)


async def test_limit_buy_gap_fills_at_open(db: AsyncSession) -> None:
    await add_money(db, 2_000_000, ist(18, 11, 0))
    o = await put(db, buy("LIMIT", 128_000), stale(ist(18, 10, 58)), ist(18, 11, 0))
    await prices(db, ist(18, 11, 1), [(ist(18, 10, 59), 1270.0, 1275.0, 1268.0, 1272.0)])
    assert await check_waiting(db, SRC, ist(18, 11, 1)) == [o.id]
    assert (await again(db, o)).fill_paise == 127_000


async def test_limit_sell_fills_at_limit(db: AsyncSession) -> None:
    await hold(db, 10, 1_200_000)
    o = await put(db, sell("LIMIT", price=129_000), stale(ist(18, 10, 58)), ist(18, 11, 0))
    await prices(
        db,
        ist(18, 11, 2),
        [
            (ist(18, 10, 59), 1285.0, 1288.0, 1284.0, 1287.0),  # high ₹1,288: below the limit
            (ist(18, 11, 0), 1288.0, 1291.0, 1287.0, 1290.0),
        ],
    )
    assert await check_waiting(db, SRC, ist(18, 11, 2)) == [o.id]
    o = await again(db, o)
    assert (o.fill_paise, o.filled_at) == (129_000, ist(18, 11, 0))


async def test_limit_sell_gap_fills_at_open(db: AsyncSession) -> None:
    await hold(db, 10, 1_200_000)
    o = await put(db, sell("LIMIT", price=129_000), stale(ist(18, 10, 58)), ist(18, 11, 0))
    await prices(db, ist(18, 11, 1), [(ist(18, 10, 59), 1300.0, 1302.0, 1299.0, 1301.0)])
    assert await check_waiting(db, SRC, ist(18, 11, 1)) == [o.id]
    assert (await again(db, o)).fill_paise == 130_000


async def test_stop_fills_at_trigger(db: AsyncSession) -> None:
    await hold(db, 10, 1_200_000)
    o = await put(db, sell("SL-M", trigger=125_000), stale(ist(18, 10, 58)), ist(18, 11, 0))
    assert o.status == "TRIGGER PENDING"
    await prices(
        db,
        ist(18, 11, 2),
        [
            (ist(18, 10, 59), 1270.0, 1272.0, 1260.0, 1261.0),  # low ₹1,260: above the trigger
            (ist(18, 11, 0), 1255.0, 1256.0, 1249.0, 1250.0),
        ],
    )
    assert await check_waiting(db, SRC, ist(18, 11, 2)) == [o.id]
    o = await again(db, o)
    assert (o.status, o.fill_paise, o.filled_at) == ("COMPLETE", 125_000, ist(18, 11, 0))


async def test_stop_gap_fills_at_open(db: AsyncSession) -> None:
    await hold(db, 10, 1_200_000)
    o = await put(db, sell("SL-M", trigger=125_000), stale(ist(18, 10, 58)), ist(18, 11, 0))
    await prices(db, ist(18, 11, 1), [(ist(18, 10, 59), 1240.0, 1245.0, 1238.0, 1242.0)])
    assert await check_waiting(db, SRC, ist(18, 11, 1)) == [o.id]
    assert (await again(db, o)).fill_paise == 124_000


async def test_order_placed_on_saturday_fills_at_mondays_first_bar_open(db: AsyncSession) -> None:
    await add_money(db, 2_000_000, ist(19, 10, 0))
    o = await put(db, buy(), stale(ist(18, 15, 29), open_=False), ist(19, 10, 0))
    await prices(
        db,
        ist(21, 9, 17),
        [
            (ist(21, 9, 15), 1290.0, 1292.0, 1289.0, 1291.0),
            (ist(21, 9, 16), 1291.0, 1293.0, 1290.0, 1292.0),
        ],
    )
    assert await check_waiting(db, SRC, ist(21, 9, 17)) == [o.id]
    o = await again(db, o)
    assert (o.fill_paise, o.filled_at) == (129_000, ist(21, 9, 15))


async def test_old_session_bars_fill_nothing(db: AsyncSession) -> None:
    """Placed on Friday evening. Monday is a holiday, and Yahoo still serves Friday's session."""
    await add_money(db, 2_000_000, ist(18, 16, 0))
    o = await put(db, buy(), stale(ist(18, 15, 29), open_=False), ist(18, 16, 0))
    await prices(db, ist(21, 10, 0), [flat(ist(18, 15, m), 1280.0 + m) for m in range(25, 30)])
    assert await check_waiting(db, SRC, ist(21, 10, 0)) == []
    assert (await again(db, o)).status == "OPEN"


async def test_bars_before_placement_never_fill(db: AsyncSession) -> None:
    """No 1-minute price when it was placed; the session's earlier bars arrive afterwards."""
    await add_money(db, 2_000_000, ist(18, 11, 0))
    o = await put(db, buy(), stale(None), ist(18, 11, 0))
    assert o.placed_bar_at == ist(18, 10, 57)
    await prices(db, ist(18, 11, 5), [flat(ist(18, 10, m), 1280.0) for m in range(50, 58)])
    assert await check_waiting(db, SRC, ist(18, 11, 5)) == []
    assert (await again(db, o)).status == "OPEN"


async def test_fill_rejected_when_the_price_jumped(db: AsyncSession) -> None:
    await add_money(db, 1_300_000, ist(19, 10, 0))
    o = await put(db, buy(), stale(ist(18, 15, 29), open_=False), ist(19, 10, 0))
    assert o.blocked_paise == 1_286_025
    await prices(db, ist(21, 9, 16), [(ist(21, 9, 15), 1400.0, 1405.0, 1398.0, 1402.0)])
    assert await check_waiting(db, SRC, ist(21, 9, 16)) == []
    o = await again(db, o)
    assert (o.status, o.status_message, o.blocked_paise) == (
        "REJECTED",
        "Not enough money at the fill price",
        0,
    )
    assert (await balance(db)).available_paise == 1_300_000


async def test_close_cancels_waiting_orders(db: AsyncSession) -> None:
    await add_money(db, 4_000_000, ist(18, 11, 0))
    day = await put(db, buy("LIMIT", 120_000), stale(ist(18, 10, 58)), ist(18, 11, 0))
    await prices(db, ist(18, 15, 35), [flat(ist(18, 15, 29), 1285.0)])
    await close_day(db, SRC, ist(18, 15, 35))
    day = await again(db, day)
    assert (day.status, day.status_message, day.blocked_paise) == (
        "CANCELLED",
        "Cancelled at market close",
        0,
    )
    evening = await put(
        db, buy("LIMIT", 120_000), stale(ist(18, 15, 29), open_=False), ist(18, 15, 40)
    )
    await close_day(db, SRC, ist(18, 15, 45))
    assert (await again(db, evening)).status == "OPEN"


async def test_close_skips_a_day_without_trading(db: AsyncSession) -> None:
    """Monday is a holiday: no Nifty 50 bar from it, so the order waits for Tuesday's session."""
    await add_money(db, 4_000_000, ist(21, 11, 0))
    o = await put(db, buy("LIMIT", 120_000), stale(ist(18, 15, 29)), ist(21, 11, 0))
    await prices(db, ist(21, 15, 35), [flat(ist(18, 15, 29), 1285.0)])  # Friday's, again
    await close_day(db, SRC, ist(21, 15, 35))
    assert (await again(db, o)).status == "OPEN"
    await prices(db, ist(22, 15, 35), [flat(ist(22, 15, 29), 1286.0)])
    await close_day(db, SRC, ist(22, 15, 35))
    assert (await again(db, o)).status_message == "Cancelled at market close"


async def test_square_off_sells_intraday_positions(db: AsyncSession) -> None:
    await add_money(db, 4_000_000, ist(18, 11, 0))
    bought = await put(db, buy(product="MIS"), fresh(), ist(18, 11, 0))
    assert (bought.status, bought.fill_paise) == ("COMPLETE", PRICE)
    waiting = await put(db, buy("LIMIT", 120_000, "MIS"), stale(ist(18, 10, 59)), ist(18, 11, 0))
    await prices(
        db, ist(18, 15, 20), [flat(ist(18, 15, 18), 1288.0), flat(ist(18, 15, 19), 1290.0)]
    )
    await square_off(db, SRC, SRC, ist(18, 15, 20), SQ)
    waiting = await again(db, waiting)
    assert (waiting.status, waiting.status_message, waiting.blocked_paise) == (
        "CANCELLED",
        "Cancelled at the intraday square-off",
        0,
    )
    [sale] = await squared_off(db)
    assert (
        sale.transaction_type,
        sale.product,
        sale.order_type,
        sale.quantity,
        sale.status,
        sale.fill_paise,
        sale.filled_at,
    ) == ("SELL", "MIS", "MARKET", 10, "COMPLETE", 129_000, ist(18, 15, 20))
    h = await db.get(Holding, ("RELIANCE", "MIS"))
    assert h is not None
    await db.refresh(h)
    assert (h.shares, h.cost_paise, h.realised_paise) == (0, 0, 5_500)


async def test_square_off_and_close_are_safe_to_repeat(db: AsyncSession) -> None:
    await add_money(db, 4_000_000, ist(18, 11, 0))
    await put(db, buy(product="MIS"), fresh(), ist(18, 11, 0))
    day = await put(db, buy("LIMIT", 120_000), stale(ist(18, 10, 59)), ist(18, 11, 0))
    await prices(db, ist(18, 15, 20), [flat(ist(18, 15, 19), 1290.0)])
    for _ in range(2):
        await square_off(db, SRC, SRC, ist(18, 15, 21), SQ)
    await prices(db, ist(18, 15, 35), [flat(ist(18, 15, 29), 1291.0)])
    for _ in range(2):
        await close_day(db, SRC, ist(18, 15, 36))
    assert len(await squared_off(db)) == 1
    assert await intraday_shares(db) == 0
    assert (await again(db, day)).status_message == "Cancelled at market close"


async def test_trading_symbols_order(db: AsyncSession) -> None:
    """Held stocks first, then stocks in waiting orders: the prices job fetches them first."""
    db.add_all(
        [
            Holding(tradingsymbol="TCS", product="MIS", shares=5, cost_paise=1),
            Holding(tradingsymbol="RELIANCE", product="CNC", shares=10, cost_paise=1),
            Holding(tradingsymbol="INFY", product="CNC", shares=0, cost_paise=0),  # all sold
        ]
    )
    for symbol, status in [
        ("SBIN", "OPEN"),
        ("RELIANCE", "TRIGGER PENDING"),
        ("ITC", "COMPLETE"),
        ("WIPRO", "OPEN"),
    ]:
        db.add(
            Order(
                created_at=ist(18, 11, 0),
                tradingsymbol=symbol,
                transaction_type="BUY",
                product="CNC",
                order_type="LIMIT",
                quantity=1,
                price_paise=100,
                status=status,
                placed_bar_at=ist(18, 10, 59),
            )
        )
    await db.commit()
    assert await trading_symbols(db) == ["RELIANCE", "TCS", "SBIN", "WIPRO"]


async def test_an_order_never_fills_from_a_later_session(db: AsyncSession) -> None:
    """The computer slept through Friday's close. Monday's prices don't fill Friday's order:
    it's cancelled as of Friday's close."""
    await add_money(db, 2_000_000, ist(18, 11, 0))
    o = await put(db, buy("LIMIT", 128_000), stale(ist(18, 10, 58)), ist(18, 11, 0))
    await prices(db, ist(18, 11, 30), [flat(ist(18, 11, 29), 1285.0)])
    await prices(db, ist(21, 9, 20), [(ist(21, 9, 15), 1270.0, 1272.0, 1268.0, 1271.0)])
    assert await check_waiting(db, SRC, ist(21, 9, 20)) == []
    await close_day(db, SRC, ist(21, 9, 20))
    assert (await again(db, o)).status_message == "Cancelled at market close"


async def test_an_order_placed_after_the_close_waits_for_the_next_session(db: AsyncSession) -> None:
    """At 3:31 pm the session's last bar may not have arrived yet; it can't fill the order."""
    await add_money(db, 2_000_000, ist(18, 15, 31))
    o = await put(db, buy(), stale(ist(18, 15, 27), open_=False), ist(18, 15, 31))
    assert o.placed_bar_at == ist(18, 15, 28)
    await prices(db, ist(18, 15, 32), [flat(ist(18, 15, 29), 1286.0)])
    assert await check_waiting(db, SRC, ist(18, 15, 32)) == []
    await prices(db, ist(18, 15, 35), [flat(ist(18, 15, 29), 1286.0)])
    await close_day(db, SRC, ist(18, 15, 36))
    assert (await again(db, o)).status == "OPEN"
    await prices(db, ist(21, 9, 16), [flat(ist(21, 9, 15), 1290.0)])
    assert await check_waiting(db, SRC, ist(21, 9, 16)) == [o.id]
    o = await again(db, o)
    assert (o.fill_paise, o.filled_at) == (129_000, ist(21, 9, 15))


async def test_intraday_orders_fill_only_before_the_square_off(db: AsyncSession) -> None:
    await add_money(db, 2_000_000, ist(18, 15, 0))
    o = await put(db, buy("LIMIT", 128_000, "MIS"), stale(ist(18, 14, 58)), ist(18, 15, 0))
    await prices(db, ist(18, 15, 21), [(ist(18, 15, 20), 1270.0, 1272.0, 1268.0, 1271.0)])
    assert await check_waiting(db, SRC, ist(18, 15, 21)) == []
    await square_off(db, SRC, SRC, ist(18, 15, 21), SQ)
    assert (await again(db, o)).status_message == "Cancelled at the intraday square-off"


async def test_square_off_and_close_wait_for_prices_fetched_after_their_time(
    db: AsyncSession,
) -> None:
    """They act on a fetch made after their moment, so the last minutes' bars are never missed."""
    await add_money(db, 4_000_000, ist(18, 11, 0))
    await put(db, buy(product="MIS"), fresh(), ist(18, 11, 0))
    day = await put(db, buy("LIMIT", 120_000), stale(ist(18, 10, 59)), ist(18, 11, 0))
    await prices(db, ist(18, 15, 19, 30), [flat(ist(18, 15, 18), 1288.0)])
    await square_off(db, SRC, SRC, ist(18, 15, 20), SQ)
    assert await intraday_shares(db) == 10
    await prices(db, ist(18, 15, 20, 5), [flat(ist(18, 15, 19), 1291.0)])
    await square_off(db, SRC, SRC, ist(18, 15, 20, 10), SQ)
    [sale] = await squared_off(db)
    assert sale.fill_paise == 129_100
    await prices(db, ist(18, 15, 34), [flat(ist(18, 15, 29), 1292.0)])
    await close_day(db, SRC, ist(18, 15, 35))
    assert (await again(db, day)).status == "OPEN"
    await prices(db, ist(18, 15, 35, 5), [flat(ist(18, 15, 29), 1292.0)])
    await close_day(db, SRC, ist(18, 15, 35, 10))
    assert (await again(db, day)).status == "CANCELLED"


async def test_square_off_catches_up_a_missed_day(db: AsyncSession) -> None:
    """The computer slept from 2 pm on Friday to Monday morning: Friday's intraday shares are
    sold at the latest price from Friday's session, before Monday's opens."""
    await add_money(db, 4_000_000, ist(18, 11, 0))
    await put(db, buy(product="MIS"), fresh(), ist(18, 11, 0))
    await prices(db, ist(18, 14, 0), [flat(ist(18, 13, 59), 1288.0)])
    await square_off(db, SRC, SRC, ist(18, 14, 0), SQ)
    assert await intraday_shares(db) == 10
    await prices(db, ist(21, 8, 0), [flat(ist(18, 15, 28), 1294.0), flat(ist(18, 15, 29), 1295.0)])
    await square_off(db, SRC, SRC, ist(21, 8, 0), SQ)
    [sale] = await squared_off(db)
    assert (sale.fill_paise, sale.filled_at) == (129_500, ist(21, 8, 0))
    assert await intraday_shares(db) == 0


async def test_broker_tick_fills_then_squares_off_then_closes(db: AsyncSession) -> None:
    await add_money(db, 6_000_000, ist(18, 11, 0))
    await put(db, buy(product="MIS"), fresh(), ist(18, 11, 0))
    met = await put(db, buy("LIMIT", 128_000), stale(ist(18, 10, 59)), ist(18, 11, 0))
    unmet = await put(db, buy("LIMIT", 120_000), stale(ist(18, 10, 59)), ist(18, 11, 0))
    await prices(
        db,
        ist(18, 15, 35),
        [(ist(18, 15, 28), 1281.0, 1282.0, 1279.0, 1280.0), flat(ist(18, 15, 29), 1290.0)],
    )
    job = BrokerJob(async_sessionmaker(db.bind), SRC, SRC, clock=Clock(ist(18, 15, 35)))
    await job.tick()
    met = await again(db, met)
    assert (met.status, met.fill_paise) == ("COMPLETE", 128_000)
    assert (await again(db, unmet)).status_message == "Cancelled at market close"
    [sale] = await squared_off(db)
    assert sale.fill_paise == 129_000
    assert await intraday_shares(db) == 0


def test_scheduler_has_broker_job(db: AsyncSession) -> None:
    refresher = MarketRefresher(async_sessionmaker(db.bind), small_fake())
    assert make_scheduler(refresher).get_job("broker") is None
    broker = BrokerJob(async_sessionmaker(db.bind), SRC, SRC)
    job = make_scheduler(refresher, broker_tick=broker.tick).get_job("broker")
    assert job is not None
    fields = {f.name: str(f) for f in job.trigger.fields}
    assert (fields["day_of_week"], fields["hour"], fields["minute"]) == ("*", "*", "*")
    assert (job.coalesce, job.max_instances, job.misfire_grace_time) == (True, 1, 30)


async def test_held_and_waiting_stocks_feed_the_prices_job(api: Api, db: AsyncSession) -> None:
    """main.py wiring: held stocks, then stocks in waiting orders, then watched ones; the daily
    refresh adds those outside the Nifty 50; a price store checks waiting orders."""
    await add_money(db, 2_000_000, ist(18, 11, 0))
    db.add(Holding(tradingsymbol="ABB", product="CNC", shares=5, cost_paise=3_750_000))
    await db.commit()
    o = await put(db, buy(), stale(ist(18, 10, 58)), ist(18, 11, 0))
    watchlist = (await api.client.get("/api/watchlists")).json()[0]
    await api.client.post(f"/api/watchlists/{watchlist['id']}/items", json={"symbol": "TCS"})
    assert await api.app.state.prices.symbols() == ["ABB", "RELIANCE", "TCS"]
    assert await api.app.state.refresher.extra_symbols() == ["ABB.NS"]
    await prices(db, ist(18, 11, 2), [flat(ist(18, 10, 59), 1286.0)])
    after_store = api.app.state.prices.after_store
    assert after_store is not None
    await after_store()
    assert (await again(db, o)).fill_paise == 128_600
