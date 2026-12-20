"""Orders on the practice broker: checks, placing, cancelling and fills (Mock Trading Design §7.6).

Kite's names and values: tradingsymbol; transaction_type BUY or SELL; product CNC (Delivery) or MIS
(Intraday); order_type MARKET, LIMIT or SL-M; status OPEN, TRIGGER PENDING, COMPLETE, CANCELLED or
REJECTED. Money is integer paise. Every change takes the money lock first.
"""

from dataclasses import dataclass
from datetime import datetime, time, timedelta
from typing import Literal, cast

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from algo_trader.modules.market import universe
from algo_trader.modules.market.quotes import FRESH_FOR
from algo_trader.modules.market.session import IST, opens_text
from algo_trader.modules.trading.charges import Product, Side, charges
from algo_trader.modules.trading.models import Holding, Order
from algo_trader.modules.trading.money import inr_paise
from algo_trader.modules.trading.savings import WAITING, TradingError, balance, lock_money, post

type OrderType = Literal["MARKET", "LIMIT", "SL-M"]

MAX_QUANTITY = 100_000
MARKET_CLOSE = time(15, 30)
PRODUCT_WORDS = {"CNC": "Delivery", "MIS": "Intraday"}


@dataclass(frozen=True)
class OrderIn:
    tradingsymbol: str
    transaction_type: Side
    product: Product
    order_type: OrderType
    quantity: int
    price_paise: int | None = None  # LIMIT
    trigger_paise: int | None = None  # SL-M


@dataclass(frozen=True)
class Market:
    """What the broker knows about one stock's price now."""

    price_paise: int | None  # the latest price, any kind
    bar_at: datetime | None  # the start of the latest 1-minute bar
    fresh: bool  # quotes.is_fresh: orders may fill at price_paise
    open: bool  # the session is open


@dataclass(frozen=True)
class Preview:
    price_paise: int | None  # the price the estimate uses: limit, trigger or latest
    value_paise: int  # shares times that price
    charges_paise: int
    total_paise: int  # a buy's cost with charges, or a sell's proceeds after them
    available_paise: int
    free_shares: int  # for a sell: held in that product, less waiting sells
    note: str  # when it fills, in words
    errors: list[str]  # in plain words; the first is the one place() refuses with


@dataclass(frozen=True)
class OrderView:
    id: int
    created_at: datetime
    tradingsymbol: str
    name: str
    exchange: str
    transaction_type: str
    product: str
    order_type: str
    quantity: int
    price_paise: int | None
    trigger_paise: int | None
    status: str
    status_message: str | None
    tag: str | None
    placed_bar_at: datetime
    blocked_paise: int
    fill_paise: int | None
    filled_at: datetime | None
    charges_paise: int | None


def view(o: Order) -> OrderView:
    known = universe.stock(o.tradingsymbol)
    return OrderView(
        id=o.id,
        created_at=o.created_at,
        tradingsymbol=o.tradingsymbol,
        name=known.name if known else o.tradingsymbol,
        exchange=o.exchange,
        transaction_type=o.transaction_type,
        product=o.product,
        order_type=o.order_type,
        quantity=o.quantity,
        price_paise=o.price_paise,
        trigger_paise=o.trigger_paise,
        status=o.status,
        status_message=o.status_message,
        tag=o.tag,
        placed_bar_at=o.placed_bar_at,
        blocked_paise=o.blocked_paise,
        fill_paise=o.fill_paise,
        filled_at=o.filled_at,
        charges_paise=o.charges_paise,
    )


def _band(latest: int) -> tuple[int, int]:
    """Limit and trigger prices within 20% of the latest, in whole paise."""
    return -(-latest * 4 // 5), latest * 6 // 5


def _shares(n: int) -> str:
    return "share" if n == 1 else "shares"


async def free_shares(session: AsyncSession, symbol: str, product: str) -> int:
    """Shares you can still sell in a product: those held, less those in waiting sells."""
    held = await session.scalar(
        select(Holding.shares).where(Holding.tradingsymbol == symbol, Holding.product == product)
    )
    waiting = await session.scalar(
        select(func.coalesce(func.sum(Order.quantity), 0)).where(
            Order.tradingsymbol == symbol,
            Order.product == product,
            Order.transaction_type == "SELL",
            Order.status.in_(WAITING),
        )
    )
    return int(held or 0) - int(waiting or 0)


async def sold_today(session: AsyncSession, symbol: str, at: datetime) -> bool:
    """Whether a Delivery sell of this stock filled on `at`'s day in India (the DP charge)."""
    start = datetime.combine(at.astimezone(IST).date(), time(0), IST)
    row = await session.execute(
        select(Order.id)
        .where(
            Order.tradingsymbol == symbol,
            Order.product == "CNC",
            Order.transaction_type == "SELL",
            Order.status == "COMPLETE",
            Order.filled_at >= start,
            Order.filled_at < start + timedelta(days=1),
        )
        .limit(1)
    )
    return row.first() is not None


def intraday_closed(now: datetime, squareoff: time) -> bool:
    """From the square-off to the close, intraday orders are refused."""
    t = now.astimezone(IST)
    return t.weekday() < 5 and squareoff <= t.time() < MARKET_CLOSE


def _estimate_price(order: OrderIn, market: Market) -> int | None:
    if order.order_type == "LIMIT":
        return order.price_paise
    if order.order_type == "SL-M":
        return order.trigger_paise
    return market.price_paise


def _marketable(order: OrderIn, latest: int) -> bool:
    """A market order, or a limit the latest price already meets."""
    if order.order_type == "MARKET":
        return True
    if order.order_type == "LIMIT" and order.price_paise is not None:
        if order.transaction_type == "BUY":
            return latest <= order.price_paise
        return latest >= order.price_paise
    return False


def fills_now(order: OrderIn, market: Market) -> bool:
    latest = market.price_paise
    return market.open and market.fresh and latest is not None and _marketable(order, latest)


def _note(order: OrderIn, market: Market, now: datetime) -> str:
    latest = market.price_paise
    if latest is not None and fills_now(order, market):
        return f"Fills now at about {inr_paise(latest)}."
    if not market.open:
        return f"Waits for the market to open ({opens_text(now)})."
    if latest is not None and _marketable(order, latest):
        return "Prices are delayed, so it fills on the next new price."
    if order.order_type == "LIMIT" and order.price_paise is not None:
        if order.transaction_type == "BUY":
            return f"Waits until the price falls to {inr_paise(order.price_paise)}."
        return f"Waits until the price reaches {inr_paise(order.price_paise)}."
    if order.trigger_paise is not None:
        return f"Waits until the price falls to {inr_paise(order.trigger_paise)}."
    return "Prices are delayed, so it fills on the next new price."


def _price_errors(order: OrderIn, symbol: str, latest: int | None) -> list[str]:
    if order.order_type == "LIMIT" and order.price_paise is None:
        return ["Enter a limit price."]
    if order.order_type == "SL-M" and order.trigger_paise is None:
        return ["Enter a trigger price."]
    if latest is None:
        return [f"There's no price for {symbol} yet. Try again in a minute."]
    low, high = _band(latest)
    band = f"({inr_paise(low)} to {inr_paise(high)})"
    if order.order_type == "LIMIT" and order.price_paise is not None:
        if not low <= order.price_paise <= high:
            return [f"The limit price must be within 20% of the latest price {band}."]
    if order.order_type == "SL-M" and order.trigger_paise is not None:
        if not low <= order.trigger_paise <= high:
            return [f"The trigger price must be within 20% of the latest price {band}."]
        if order.trigger_paise >= latest:
            return [f"The trigger price must be below the latest price ({inr_paise(latest)})."]
    return []


async def preview(
    session: AsyncSession, order: OrderIn, market: Market, now: datetime, squareoff_at: time
) -> Preview:
    """What the order would cost or bring in, when it would fill, and what's wrong with it."""
    symbol = universe.normalise(order.tradingsymbol)
    buy = order.transaction_type == "BUY"
    bal = await balance(session)
    free = 0 if buy else await free_shares(session, symbol, order.product)
    if universe.stock(symbol) is None:
        no_stock = [f"{symbol} isn't in the Nifty 500."]
        return Preview(None, 0, 0, 0, bal.available_paise, free, "", no_stock)

    errors: list[str] = []
    quantity_ok = 1 <= order.quantity <= MAX_QUANTITY
    if not quantity_ok:
        errors.append("Enter between 1 and 1,00,000 shares.")
    if order.order_type == "SL-M" and buy:
        errors.append("Stop-loss is only for selling shares you hold.")
    errors += _price_errors(order, symbol, market.price_paise)
    if order.product == "MIS" and intraday_closed(now, squareoff_at):
        errors.append(
            "Intraday has closed for today. Choose Delivery, "
            "or place it after 3:30 pm for tomorrow."
        )

    price = _estimate_price(order, market)
    value = order.quantity * price if price is not None and quantity_ok else 0
    dp = not buy and order.product == "CNC" and not await sold_today(session, symbol, now)
    fee = charges(order.product, order.transaction_type, value, dp=dp).total_paise if value else 0
    total = value + fee if buy else value - fee
    if value and not errors:
        if buy and total > bal.available_paise:
            errors.append(
                f"Not enough money: this needs about {inr_paise(total)} and you have "
                f"{inr_paise(bal.available_paise)} available. Add money in Savings."
            )
        elif not buy and order.quantity > free:
            if order.product == "MIS" and free <= 0:
                errors.append(
                    f"You have no intraday shares of {symbol} to sell. "
                    "Intraday sells only shares bought intraday today."
                )
            else:
                n = max(free, 0)
                errors.append(
                    f"You have {n} free {_shares(n)} of {symbol} to sell "
                    f"({PRODUCT_WORDS[order.product]})."
                )
        elif not buy and bal.balance_paise + value - fee < 0:
            errors.append(
                f"The charges ({inr_paise(fee)}) are more than this sale "
                "and your savings can cover."
            )
    note = "" if errors else _note(order, market, now)
    return Preview(price, value, fee, total, bal.available_paise, free, note, errors)


async def place(
    session: AsyncSession, order: OrderIn, market: Market, now: datetime, squareoff_at: time
) -> OrderView:
    """Check and place an order. It fills at once when it can; otherwise it waits."""
    await lock_money(session)
    p = await preview(session, order, market, now, squareoff_at)
    if p.errors:
        raise TradingError(422, p.errors[0])
    buy = order.transaction_type == "BUY"
    stop = order.order_type == "SL-M"
    # Only bars later than the latest one the app had, and no more than FRESH_FOR before the
    # order, can fill it: a session's earlier bars, fetched late, never do.
    floor = now - FRESH_FOR
    row = Order(
        created_at=now,
        tradingsymbol=universe.normalise(order.tradingsymbol),
        exchange="NSE",
        transaction_type=order.transaction_type,
        product=order.product,
        order_type=order.order_type,
        quantity=order.quantity,
        price_paise=order.price_paise if order.order_type == "LIMIT" else None,
        trigger_paise=order.trigger_paise if stop else None,
        status="TRIGGER PENDING" if stop else "OPEN",
        placed_bar_at=max(market.bar_at, floor) if market.bar_at else floor,
        blocked_paise=p.total_paise if buy else 0,
    )
    session.add(row)
    await session.flush()
    if market.price_paise is not None and fills_now(order, market):
        await fill(session, row, market.price_paise, now, now)
    await session.commit()
    return view(row)


async def _holding(session: AsyncSession, symbol: str, product: str) -> Holding:
    row = await session.get(Holding, (symbol, product), with_for_update=True)
    if row is None:
        row = Holding(
            tradingsymbol=symbol, product=product, shares=0, cost_paise=0, realised_paise=0
        )
        session.add(row)
    return row


def _reject(order: Order, reason: str) -> str:
    order.status = "REJECTED"
    order.status_message = reason
    order.blocked_paise = 0
    return "REJECTED"


async def fill(
    session: AsyncSession, order: Order, fill_paise: int, at: datetime, now: datetime
) -> str:
    """Book a fill at `fill_paise` (the caller holds the lock and commits).

    `at` is when the price was met (a bar's start, or now). Returns COMPLETE, or REJECTED when
    the money or shares are no longer there.
    """
    symbol, qty, product = order.tradingsymbol, order.quantity, cast(Product, order.product)
    value = qty * fill_paise
    holding = await _holding(session, symbol, product)
    if order.transaction_type == "BUY":
        fee = charges(product, "BUY", value).total_paise
        bal = await balance(session)  # this order's block is in bal.blocked_paise
        if value + fee > bal.available_paise + order.blocked_paise:
            return _reject(order, "Not enough money at the fill price")
        order.blocked_paise = 0
        await post(session, "buy", -value, f"Bought {qty} {symbol}", now, order.id)
        holding.shares += qty
        holding.cost_paise += value
    else:
        if holding.shares < qty:
            return _reject(order, f"You no longer have {qty} {_shares(qty)} of {symbol} to sell")
        dp = product == "CNC" and not await sold_today(session, symbol, at)
        fee = charges(product, "SELL", value, dp=dp).total_paise
        if (await balance(session)).balance_paise + value - fee < 0:
            return _reject(order, "The charges are more than this sale and your savings can cover")
        if qty == holding.shares:
            removed = holding.cost_paise
        else:  # the matching share of the cost, rounded half up
            removed = (2 * holding.cost_paise * qty + holding.shares) // (2 * holding.shares)
        holding.realised_paise += value - removed
        holding.shares -= qty
        holding.cost_paise -= removed
        await post(session, "sell", value, f"Sold {qty} {symbol}", now, order.id)
    if fee:
        await post(session, "charges", -fee, f"Charges, order #{order.id}", now, order.id)
    order.status = "COMPLETE"
    order.status_message = None
    order.fill_paise = fill_paise
    order.filled_at = at
    order.charges_paise = fee
    order.blocked_paise = 0
    return "COMPLETE"


async def cancel(session: AsyncSession, order_id: int, now: datetime) -> OrderView:
    await lock_money(session)
    row = await session.get(Order, order_id, with_for_update=True)
    if row is None:
        raise TradingError(404, "No such order.")
    if row.status not in WAITING:
        raise TradingError(409, "This order is no longer waiting.")
    row.status = "CANCELLED"
    row.blocked_paise = 0
    await session.commit()
    return view(row)


async def list_orders(session: AsyncSession, limit: int = 100) -> list[OrderView]:
    """Orders, newest first."""
    rows = await session.scalars(select(Order).order_by(Order.id.desc()).limit(limit))
    return [view(o) for o in rows.all()]
