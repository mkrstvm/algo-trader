"""Placing orders, the checks in plain words, and fills at once (Mock Trading Design §7.6)."""

import asyncio
from datetime import datetime, timedelta

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from algo_trader.modules.market.quotes import store_bars
from algo_trader.modules.trading.charges import charges
from algo_trader.modules.trading.models import Holding, Order
from algo_trader.modules.trading.orders import (
    Market,
    OrderIn,
    cancel,
    free_shares,
    list_orders,
    place,
    preview,
)
from algo_trader.modules.trading.savings import TradingError, add_money, balance, entries
from tests.market.fakes import minute_bars
from tests.trading.conftest import Api, ist

NOW = ist(18, 11, 0)  # Friday, market open
SATURDAY = ist(19, 10, 0)
SQUARE_OFF = ist(18, 15, 20).timetz().replace(tzinfo=None)
PRICE = 128_450  # ₹1,284.50


def mkt(price: int | None = PRICE, *, fresh: bool = True, open_: bool = True) -> Market:
    return Market(price_paise=price, bar_at=NOW - timedelta(minutes=1), fresh=fresh, open=open_)


def buy(qty: int = 10, kind: str = "MARKET", price: int | None = None, **kw: str) -> OrderIn:
    return OrderIn(
        tradingsymbol=kw.get("symbol", "RELIANCE"),
        transaction_type="BUY",
        product=kw.get("product", "CNC"),  # type: ignore[arg-type]
        order_type=kind,  # type: ignore[arg-type]
        quantity=qty,
        price_paise=price,
        trigger_paise=None,
    )


def sell(
    qty: int = 10,
    kind: str = "MARKET",
    price: int | None = None,
    trigger: int | None = None,
    product: str = "CNC",
) -> OrderIn:
    return OrderIn(
        tradingsymbol="RELIANCE",
        transaction_type="SELL",
        product=product,  # type: ignore[arg-type]
        order_type=kind,  # type: ignore[arg-type]
        quantity=qty,
        price_paise=price,
        trigger_paise=trigger,
    )


async def put(
    db: AsyncSession, order: OrderIn, market: Market | None = None, now: datetime = NOW
) -> Order:
    view = await place(db, order, market or mkt(), now, SQUARE_OFF)
    row = await db.get(Order, view.id)
    assert row is not None
    await db.refresh(row)
    return row


async def hold(db: AsyncSession, shares: int, cost: int, product: str = "CNC") -> None:
    db.add(Holding(tradingsymbol="RELIANCE", product=product, shares=shares, cost_paise=cost))
    await db.commit()


async def holding(db: AsyncSession, product: str = "CNC") -> Holding:
    row = await db.get(Holding, ("RELIANCE", product))
    assert row is not None
    await db.refresh(row)
    return row


async def test_market_buy_fills_at_once(db: AsyncSession) -> None:
    await add_money(db, 2_000_000, NOW)
    order = await put(db, buy())
    assert (order.status, order.fill_paise, order.charges_paise, order.blocked_paise) == (
        "COMPLETE",
        PRICE,
        1525,
        0,
    )
    assert order.filled_at == NOW
    rows = await entries(db, before_id=None, limit=5)
    assert [(e.words, e.amount_paise) for e in rows] == [
        (f"Charges, order #{order.id}", -1525),
        ("Bought 10 RELIANCE", -1_284_500),
        ("Added", 2_000_000),
    ]
    h = await holding(db)
    assert (h.shares, h.cost_paise, h.realised_paise) == (10, 1_284_500, 0)
    assert (await balance(db)).balance_paise == 2_000_000 - 1_284_500 - 1525


async def test_limit_buy_below_price_waits_and_blocks(db: AsyncSession) -> None:
    await add_money(db, 2_000_000, NOW)
    order = await put(db, buy(kind="LIMIT", price=128_000))
    blocked = 1_280_000 + charges("CNC", "BUY", 1_280_000).total_paise
    assert (order.status, order.blocked_paise, order.fill_paise) == ("OPEN", blocked, None)
    assert (await balance(db)).available_paise == 2_000_000 - blocked
    assert order.placed_bar_at == NOW - timedelta(minutes=1)


async def test_marketable_limit_fills_at_latest(db: AsyncSession) -> None:
    await add_money(db, 2_000_000, NOW)
    order = await put(db, buy(kind="LIMIT", price=129_000))
    assert (order.status, order.fill_paise) == ("COMPLETE", PRICE)


async def test_stale_price_waits(db: AsyncSession) -> None:
    await add_money(db, 2_000_000, NOW)
    p = await preview(db, buy(), mkt(fresh=False), NOW, SQUARE_OFF)
    assert p.note == "Prices are delayed, so it fills on the next new price."
    order = await put(db, buy(), mkt(fresh=False))
    assert order.status == "OPEN"


async def test_closed_market_waits(db: AsyncSession) -> None:
    await add_money(db, 2_000_000, SATURDAY)
    p = await preview(db, buy(), mkt(open_=False), SATURDAY, SQUARE_OFF)
    assert p.note == "Waits for the market to open (9:15 am Monday)."
    assert (p.price_paise, p.value_paise, p.charges_paise) == (PRICE, 1_284_500, 1525)
    assert p.total_paise == 1_286_025
    assert p.errors == []
    order = await put(db, buy(), mkt(open_=False), SATURDAY)
    assert order.status == "OPEN"


async def test_notes_say_when_it_fills(db: AsyncSession) -> None:
    await add_money(db, 2_000_000, NOW)
    await hold(db, 10, 1_000_000)
    fills = await preview(db, buy(), mkt(), NOW, SQUARE_OFF)
    assert fills.note == "Fills now at about ₹1,284.50."
    dip = await preview(db, buy(kind="LIMIT", price=128_000), mkt(), NOW, SQUARE_OFF)
    assert dip.note == "Waits until the price falls to ₹1,280.00."
    rise = await preview(db, sell(kind="LIMIT", price=130_000), mkt(), NOW, SQUARE_OFF)
    assert rise.note == "Waits until the price reaches ₹1,300.00."
    stop = await preview(db, sell(kind="SL-M", trigger=125_000), mkt(), NOW, SQUARE_OFF)
    assert stop.note == "Waits until the price falls to ₹1,250.00."
    assert stop.free_shares == 10


async def test_inputs_are_checked(db: AsyncSession) -> None:
    await add_money(db, 100_000_000, NOW)
    await hold(db, 10, 1_000_000)

    async def errors(order: OrderIn, market: Market | None = None) -> list[str]:
        return (await preview(db, order, market or mkt(), NOW, SQUARE_OFF)).errors

    assert await errors(buy(symbol="NOPE")) == ["NOPE isn't in the Nifty 500."]
    assert await errors(buy(0)) == ["Enter between 1 and 1,00,000 shares."]
    assert await errors(buy(100_001)) == ["Enter between 1 and 1,00,000 shares."]
    assert await errors(buy(kind="LIMIT")) == ["Enter a limit price."]
    assert await errors(sell(kind="SL-M")) == ["Enter a trigger price."]
    stop_buy = buy(kind="SL-M")
    assert "Stop-loss is only for selling shares you hold." in await errors(stop_buy)
    assert await errors(buy(kind="LIMIT", price=154_141)) == [
        "The limit price must be within 20% of the latest price (₹1,027.60 to ₹1,541.40)."
    ]
    assert await errors(buy(kind="LIMIT", price=154_140)) == []
    assert await errors(sell(kind="SL-M", trigger=102_759)) == [
        "The trigger price must be within 20% of the latest price (₹1,027.60 to ₹1,541.40)."
    ]
    assert await errors(sell(kind="SL-M", trigger=PRICE)) == [
        "The trigger price must be below the latest price (₹1,284.50)."
    ]
    assert await errors(buy(), mkt(None)) == [
        "There's no price for RELIANCE yet. Try again in a minute."
    ]


async def test_not_enough_money(db: AsyncSession) -> None:
    await add_money(db, 1_000_000, NOW)
    with pytest.raises(TradingError) as e:
        await place(db, buy(), mkt(), NOW, SQUARE_OFF)
    assert (e.value.status, e.value.message) == (
        422,
        "Not enough money: this needs about ₹12,860.25 and you have ₹10,000.00 available. "
        "Add money in Savings.",
    )
    await db.rollback()
    assert await db.scalar(select(func.count()).select_from(Order)) == 0


async def test_sell_needs_free_shares(db: AsyncSession) -> None:
    await hold(db, 10, 1_000_000)
    waiting = await put(db, sell(6, kind="LIMIT", price=130_000))
    assert waiting.status == "OPEN"
    assert await free_shares(db, "RELIANCE", "CNC") == 4
    p = await preview(db, sell(5), mkt(), NOW, SQUARE_OFF)
    assert p.errors == ["You have 4 free shares of RELIANCE to sell (Delivery)."]


async def test_intraday_sell_needs_an_intraday_position(db: AsyncSession) -> None:
    await hold(db, 10, 1_000_000)
    p = await preview(db, sell(5, product="MIS"), mkt(), NOW, SQUARE_OFF)
    assert p.errors == [
        "You have no intraday shares of RELIANCE to sell. "
        "Intraday sells only shares bought intraday today."
    ]


async def test_intraday_closed_after_square_off(db: AsyncSession) -> None:
    await add_money(db, 2_000_000, NOW)
    late = ist(18, 15, 22)
    p = await preview(db, buy(product="MIS"), mkt(), late, SQUARE_OFF)
    assert p.errors == [
        "Intraday has closed for today. Choose Delivery, or place it after 3:30 pm for tomorrow."
    ]
    assert (await preview(db, buy(), mkt(), late, SQUARE_OFF)).errors == []  # Delivery is fine
    after_close = await put(db, buy(product="MIS"), mkt(open_=False), ist(18, 15, 31))
    assert after_close.status == "OPEN"


async def test_sell_realises_pnl_and_dp_once_a_day(db: AsyncSession) -> None:
    await add_money(db, 100_000_000, NOW)
    await put(db, buy(10), mkt(100_000))
    first = await put(db, sell(4), mkt(110_000))
    second = await put(db, sell(3), mkt(120_000), NOW + timedelta(minutes=5))
    assert first.charges_paise == charges("CNC", "SELL", 440_000, dp=True).total_paise
    assert second.charges_paise == charges("CNC", "SELL", 360_000).total_paise
    h = await holding(db)
    assert (h.shares, h.cost_paise) == (3, 300_000)
    assert h.realised_paise == (440_000 - 400_000) + (360_000 - 300_000)
    words = [e.words for e in await entries(db, before_id=None, limit=3)]
    assert words == [
        f"Charges, order #{second.id}",
        "Sold 3 RELIANCE",
        f"Charges, order #{first.id}",
    ]


async def test_selling_everything_clears_the_cost(db: AsyncSession) -> None:
    await add_money(db, 100_000_000, NOW)
    await put(db, buy(1), mkt(10_000))
    await put(db, buy(2), mkt(10_001))
    await put(db, sell(1), mkt(12_000))
    h = await holding(db)
    assert (h.shares, h.cost_paise, h.realised_paise) == (2, 20_001, 12_000 - 10_001)
    await put(db, sell(2), mkt(12_000))
    h = await holding(db)
    assert (h.shares, h.cost_paise, h.realised_paise) == (0, 0, 36_000 - 30_002)


async def test_charges_above_proceeds_are_refused(db: AsyncSession) -> None:
    await hold(db, 1, 500)  # one share bought at ₹5, and no money in Savings
    fee = charges("CNC", "SELL", 500, dp=True).total_paise
    p = await preview(db, sell(1), mkt(500), NOW, SQUARE_OFF)
    assert p.errors == [
        f"The charges (₹{fee // 100}.{fee % 100:02d}) are more than this sale and your "
        "savings can cover."
    ]


async def test_cancel_releases_the_block(db: AsyncSession) -> None:
    await add_money(db, 2_000_000, NOW)
    order = await put(db, buy(kind="LIMIT", price=128_000))
    done = await cancel(db, order.id, NOW)
    assert (done.status, done.blocked_paise) == ("CANCELLED", 0)
    assert (await balance(db)).available_paise == 2_000_000


async def test_cancel_twice_is_409(db: AsyncSession) -> None:
    await add_money(db, 2_000_000, NOW)
    order = await put(db, buy(kind="LIMIT", price=128_000))
    await cancel(db, order.id, NOW)
    with pytest.raises(TradingError) as e:
        await cancel(db, order.id, NOW)
    assert (e.value.status, e.value.message) == (409, "This order is no longer waiting.")
    with pytest.raises(TradingError) as missing:
        await cancel(db, order.id + 100, NOW)
    assert (missing.value.status, missing.value.message) == (404, "No such order.")


async def test_two_buys_at_once_cannot_overspend(db: AsyncSession) -> None:
    await add_money(db, 2_000_000, NOW)  # room for one ₹12,860.25 buy, not two
    async with AsyncSession(db.bind) as one, AsyncSession(db.bind) as two:
        results = await asyncio.gather(
            place(one, buy(), mkt(), NOW, SQUARE_OFF),
            place(two, buy(), mkt(), NOW, SQUARE_OFF),
            return_exceptions=True,
        )
    assert sum(isinstance(r, TradingError) for r in results) == 1
    assert (await balance(db)).balance_paise == 2_000_000 - 1_286_025


async def test_list_orders_newest_first(db: AsyncSession) -> None:
    await add_money(db, 10_000_000, NOW)
    a = await put(db, buy(1))
    b = await put(db, buy(1, kind="LIMIT", price=120_000))
    assert [o.id for o in await list_orders(db)] == [b.id, a.id]


async def stored_price(db: AsyncSession) -> None:
    """RELIANCE's last bar starts 10:59 and closes ₹1,284.50; fetched 30 s before 11:00."""
    bars = minute_bars("RELIANCE", ist(18, 10, 58), [1284.0, 1284.5])
    await store_bars(db, "fake", bars, ist(18, 10, 59, 30))


async def test_place_and_cancel_routes(api: Api, db: AsyncSession) -> None:
    await stored_price(db)
    c = api.client
    await c.post("/api/savings/add", json={"amount_paise": 5_000_000})
    body = {
        "tradingsymbol": "RELIANCE",
        "transaction_type": "BUY",
        "product": "CNC",
        "order_type": "MARKET",
        "quantity": 10,
    }
    p = (await c.post("/api/orders/preview", json=body)).json()
    assert (p["price_paise"], p["charges_paise"], p["note"]) == (
        PRICE,
        1525,
        "Fills now at about ₹1,284.50.",
    )
    done = await c.post("/api/orders", json=body)
    assert done.status_code == 201
    assert (done.json()["status"], done.json()["average_price_paise"]) == ("COMPLETE", PRICE)
    assert done.json()["name"] == "Reliance Industries Ltd."
    waiting = (
        await c.post("/api/orders", json=body | {"order_type": "LIMIT", "price_paise": 120_000})
    ).json()
    assert waiting["status"] == "OPEN"
    listed = (await c.get("/api/orders")).json()
    assert [o["order_id"] for o in listed] == [waiting["order_id"], done.json()["order_id"]]
    cancelled = await c.post(f"/api/orders/{waiting['order_id']}/cancel")
    assert cancelled.json()["status"] == "CANCELLED"
    again = await c.post(f"/api/orders/{waiting['order_id']}/cancel")
    assert (again.status_code, again.json()["detail"]) == (409, "This order is no longer waiting.")
    bad = await c.post("/api/orders", json=body | {"quantity": 0})
    assert (bad.status_code, bad.json()["detail"]) == (422, "Enter between 1 and 1,00,000 shares.")


async def test_an_order_outside_the_nifty50_loads_its_history(api: Api, db: AsyncSession) -> None:
    await api.client.post("/api/savings/add", json={"amount_paise": 5_000_000})
    body = {
        "tradingsymbol": "ABB",
        "transaction_type": "BUY",
        "product": "CNC",
        "order_type": "MARKET",
        "quantity": 1,
    }
    refused = await api.client.post("/api/orders", json=body)  # no price yet
    assert refused.status_code == 422
    assert api.recorded.histories == [["ABB.NS"]]
    assert api.recorded.fetches == [["ABB"]]
