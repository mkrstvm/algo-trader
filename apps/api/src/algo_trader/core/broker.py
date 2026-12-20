"""The broker plugin contract: Kite's names and shapes, with `Decimal` rupees.

The practice broker (plugins/brokers/paper.py) implements it today. A real Kite broker would
implement the same protocol in Phase 2, behind its own explicit switch, and would have
`is_real_money = True`; a real-money broker is never the default.
"""

from datetime import datetime
from decimal import Decimal
from typing import ClassVar, Literal, Protocol

from pydantic import BaseModel

type Side = Literal["BUY", "SELL"]
type Product = Literal["CNC", "MIS"]
type OrderType = Literal["MARKET", "LIMIT", "SL-M"]


class OrderParams(BaseModel):
    """What place_order takes (Kite's names)."""

    tradingsymbol: str
    exchange: str = "NSE"
    transaction_type: Side
    product: Product
    order_type: OrderType
    quantity: int
    price: Decimal | None = None  # LIMIT
    trigger_price: Decimal | None = None  # SL-M
    tag: str | None = None


class BrokerOrder(BaseModel):
    order_id: int
    status: str  # OPEN, TRIGGER PENDING, COMPLETE, CANCELLED, REJECTED
    status_message: str | None = None
    tradingsymbol: str
    exchange: str
    transaction_type: str
    product: str
    order_type: str
    quantity: int
    filled_quantity: int
    pending_quantity: int
    price: Decimal
    trigger_price: Decimal
    average_price: Decimal  # the fill price; 0 until filled
    order_timestamp: datetime
    tag: str | None = None


class BrokerHolding(BaseModel):
    tradingsymbol: str
    exchange: str = "NSE"
    product: str
    quantity: int
    average_price: Decimal
    last_price: Decimal
    pnl: Decimal


class BrokerPosition(BaseModel):
    tradingsymbol: str
    exchange: str = "NSE"
    product: str
    quantity: int
    average_price: Decimal
    last_price: Decimal
    pnl: Decimal


class BrokerMargins(BaseModel):
    available_cash: Decimal  # savings not blocked by waiting buys
    utilised: Decimal  # blocked by waiting buys


class Broker(Protocol):
    id: str
    name: str
    is_real_money: ClassVar[bool]

    async def place_order(self, params: OrderParams) -> BrokerOrder: ...
    async def cancel_order(self, order_id: int) -> BrokerOrder: ...
    async def orders(self) -> list[BrokerOrder]: ...
    async def positions(self) -> list[BrokerPosition]: ...
    async def holdings(self) -> list[BrokerHolding]: ...
    async def margins(self) -> BrokerMargins: ...
