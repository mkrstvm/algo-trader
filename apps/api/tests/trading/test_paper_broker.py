"""The practice broker plugin: Kite-shaped calls over the trading services."""

from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from algo_trader.core.broker import OrderParams
from algo_trader.modules.trading.orders import Market
from algo_trader.modules.trading.savings import add_money
from algo_trader.plugins.brokers.paper import PaperBroker
from tests.market.fakes import Clock
from tests.trading.conftest import ist


async def test_paper_broker_round_trip(db: AsyncSession) -> None:
    now = ist(18, 11, 0)

    async def market(_session: AsyncSession, _symbol: str) -> Market:
        return Market(price_paise=128_450, bar_at=now, fresh=True, open=True)

    broker = PaperBroker().bind(
        async_sessionmaker(db.bind, expire_on_commit=False), market, Clock(now)
    )
    assert broker.is_real_money is False
    assert (broker.id, broker.name) == ("paper", "Practice broker")
    await add_money(db, 4_000_000, now)
    order = await broker.place_order(
        OrderParams(
            tradingsymbol="RELIANCE",
            transaction_type="BUY",
            product="CNC",
            order_type="MARKET",
            quantity=2,
        )
    )
    assert (order.status, order.filled_quantity, order.average_price) == (
        "COMPLETE",
        2,
        Decimal("1284.50"),
    )
    [holding] = await broker.holdings()
    assert (holding.tradingsymbol, holding.quantity, holding.average_price) == (
        "RELIANCE",
        2,
        Decimal("1284.50"),
    )
    cost = Decimal("2569.00")
    margins = await broker.margins()
    assert margins.utilised == 0
    # What's left is the savings less the cost and the charges (a few rupees at most).
    assert Decimal("40000.00") - cost - Decimal("10") < margins.available_cash
    assert margins.available_cash < Decimal("40000.00") - cost
    assert [o.order_id for o in await broker.orders()] == [order.order_id]
    assert await broker.positions() == []

    waiting = await broker.place_order(
        OrderParams(
            tradingsymbol="RELIANCE",
            transaction_type="BUY",
            product="CNC",
            order_type="LIMIT",
            quantity=1,
            price=Decimal("1200.00"),
        )
    )
    assert (waiting.status, waiting.price, waiting.pending_quantity) == ("OPEN", Decimal("1200"), 1)
    assert (await broker.margins()).utilised > Decimal("1200")
    cancelled = await broker.cancel_order(waiting.order_id)
    assert cancelled.status == "CANCELLED"
    assert (await broker.margins()).utilised == 0
