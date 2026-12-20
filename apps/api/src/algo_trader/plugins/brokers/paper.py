"""The practice broker: Kite's calls over the trading services, with practice money.

`PaperBroker()` is listed in the registry unbound. main.py binds one to the database, a price
source and a clock. It is never real money.
"""

from collections.abc import Awaitable, Callable
from datetime import datetime
from decimal import Decimal
from typing import ClassVar, Self

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from algo_trader.core.broker import (
    BrokerHolding,
    BrokerMargins,
    BrokerOrder,
    BrokerPosition,
    OrderParams,
)
from algo_trader.modules.market.quotes import QuoteView
from algo_trader.modules.trading.models import Holding
from algo_trader.modules.trading.money import to_paise
from algo_trader.modules.trading.orders import (
    Market,
    OrderIn,
    OrderView,
    Preview,
    cancel,
    list_orders,
    place,
    preview,
)
from algo_trader.modules.trading.savings import balance
from algo_trader.modules.trading.settings import squareoff_at

type MarketFor = Callable[[AsyncSession, str], Awaitable[Market]]
type Quotes = Callable[[AsyncSession, list[str]], Awaitable[dict[str, QuoteView]]]


def rupees(paise: int | None) -> Decimal:
    return Decimal(paise or 0) / 100


def _paise(rupees_: Decimal | None) -> int | None:
    return None if rupees_ is None else int((rupees_ * 100).to_integral_value())


def _order(o: OrderView) -> BrokerOrder:
    done = o.status == "COMPLETE"
    return BrokerOrder(
        order_id=o.id,
        status=o.status,
        status_message=o.status_message,
        tradingsymbol=o.tradingsymbol,
        exchange=o.exchange,
        transaction_type=o.transaction_type,
        product=o.product,
        order_type=o.order_type,
        quantity=o.quantity,
        filled_quantity=o.quantity if done else 0,
        pending_quantity=0 if done or o.status in ("CANCELLED", "REJECTED") else o.quantity,
        price=rupees(o.price_paise),
        trigger_price=rupees(o.trigger_paise),
        average_price=rupees(o.fill_paise),
        order_timestamp=o.created_at,
        tag=o.tag,
    )


class PaperBroker:
    id = "paper"
    name = "Practice broker"
    is_real_money: ClassVar[bool] = False

    def __init__(self) -> None:
        self._sessions: async_sessionmaker[AsyncSession] | None = None
        self._market: MarketFor | None = None
        self._clock: Callable[[], datetime] | None = None
        self._quotes: Quotes | None = None

    def bind(
        self,
        sessions: async_sessionmaker[AsyncSession],
        market: MarketFor,
        clock: Callable[[], datetime],
        quotes: Quotes | None = None,
    ) -> Self:
        self._sessions, self._market, self._clock, self._quotes = sessions, market, clock, quotes
        return self

    def _bound(self) -> tuple[async_sessionmaker[AsyncSession], MarketFor, Callable[[], datetime]]:
        if self._sessions is None or self._market is None or self._clock is None:
            raise RuntimeError("the practice broker is not bound to a database yet")
        return self._sessions, self._market, self._clock

    # Richer calls the HTTP routes use (paise, words, charges): the Kite-shaped ones wrap them.

    async def preview_order(self, order: OrderIn) -> Preview:
        sessions, market, clock = self._bound()
        async with sessions() as session:
            m = await market(session, order.tradingsymbol)
            return await preview(session, order, m, clock(), await squareoff_at(session))

    async def place_view(self, order: OrderIn) -> OrderView:
        sessions, market, clock = self._bound()
        async with sessions() as session:
            m = await market(session, order.tradingsymbol)
            return await place(session, order, m, clock(), await squareoff_at(session))

    async def cancel_view(self, order_id: int) -> OrderView:
        sessions, _, clock = self._bound()
        async with sessions() as session:
            return await cancel(session, order_id, clock())

    # The Broker protocol.

    async def place_order(self, params: OrderParams) -> BrokerOrder:
        order = OrderIn(
            tradingsymbol=params.tradingsymbol,
            transaction_type=params.transaction_type,
            product=params.product,
            order_type=params.order_type,
            quantity=params.quantity,
            price_paise=_paise(params.price),
            trigger_paise=_paise(params.trigger_price),
        )
        return _order(await self.place_view(order))

    async def cancel_order(self, order_id: int) -> BrokerOrder:
        return _order(await self.cancel_view(order_id))

    async def orders(self) -> list[BrokerOrder]:
        sessions, _, _ = self._bound()
        async with sessions() as session:
            return [_order(o) for o in await list_orders(session, 500)]

    async def _held(self, product: str) -> list[tuple[Holding, int]]:
        sessions, _, _ = self._bound()
        async with sessions() as session:
            rows = (
                await session.scalars(
                    select(Holding)
                    .where(Holding.product == product, Holding.shares > 0)
                    .order_by(Holding.tradingsymbol)
                )
            ).all()
            quotes = (
                await self._quotes(session, [h.tradingsymbol for h in rows])
                if self._quotes and rows
                else {}
            )
        out: list[tuple[Holding, int]] = []
        for h in rows:
            q = quotes.get(h.tradingsymbol)
            avg = (2 * h.cost_paise + h.shares) // (2 * h.shares)
            out.append((h, to_paise(q.price) if q is not None and q.price is not None else avg))
        return out

    async def holdings(self) -> list[BrokerHolding]:
        return [
            BrokerHolding(
                tradingsymbol=h.tradingsymbol,
                product=h.product,
                quantity=h.shares,
                average_price=Decimal(h.cost_paise) / h.shares / 100,
                last_price=rupees(last),
                pnl=rupees(h.shares * last - h.cost_paise),
            )
            for h, last in await self._held("CNC")
        ]

    async def positions(self) -> list[BrokerPosition]:
        return [
            BrokerPosition(
                tradingsymbol=h.tradingsymbol,
                product=h.product,
                quantity=h.shares,
                average_price=Decimal(h.cost_paise) / h.shares / 100,
                last_price=rupees(last),
                pnl=rupees(h.shares * last - h.cost_paise),
            )
            for h, last in await self._held("MIS")
        ]

    async def margins(self) -> BrokerMargins:
        sessions, _, _ = self._bound()
        async with sessions() as session:
            b = await balance(session)
        return BrokerMargins(
            available_cash=rupees(b.available_paise), utilised=rupees(b.blocked_paise)
        )
