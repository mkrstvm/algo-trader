"""The Savings account (Mock Trading Design §7.5): add, take out, the history, and the lock."""

import asyncio

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from algo_trader.modules.trading.models import Order, SavingsEntry
from algo_trader.modules.trading.savings import (
    MONEY_LOCK,
    TradingError,
    add_money,
    balance,
    entries,
    take_out,
)
from tests.trading.conftest import Api, ist

NOW = ist(18, 11, 0)
LAKH = 10_000_000  # ₹1,00,000 in paise


def waiting_buy(blocked_paise: int) -> Order:
    return Order(
        created_at=NOW,
        tradingsymbol="RELIANCE",
        transaction_type="BUY",
        product="CNC",
        order_type="LIMIT",
        quantity=10,
        price_paise=128_000,
        status="OPEN",
        placed_bar_at=NOW,
        blocked_paise=blocked_paise,
    )


async def test_add_and_take_out_update_the_balance(db: AsyncSession) -> None:
    await add_money(db, LAKH, NOW)
    after = await take_out(db, 2_500_000, NOW)
    assert (after.balance_paise, after.blocked_paise, after.available_paise) == (
        7_500_000,
        0,
        7_500_000,
    )
    rows = await entries(db, before_id=None, limit=10)
    assert [(e.kind, e.words, e.amount_paise, e.balance_paise) for e in rows] == [
        ("taken_out", "Taken out", -2_500_000, 7_500_000),
        ("added", "Added", LAKH, LAKH),
    ]
    assert rows[0].at == NOW


async def test_add_limits(db: AsyncSession) -> None:
    with pytest.raises(TradingError) as low:
        await add_money(db, 99, NOW)
    assert (low.value.status, low.value.message) == (422, "Add at least ₹1.00.")
    with pytest.raises(TradingError) as high:
        await add_money(db, 100_000_000_001, NOW)
    assert high.value.message == "Add at most ₹100 crore at a time."
    assert (await add_money(db, 100_000_000_000, NOW)).balance_paise == 100_000_000_000


async def test_take_out_limits(db: AsyncSession) -> None:
    await add_money(db, LAKH, NOW)
    db.add(waiting_buy(blocked_paise=4_000_000))  # a waiting buy blocks ₹40,000
    await db.commit()
    assert (await balance(db)).available_paise == 6_000_000
    with pytest.raises(TradingError) as e:
        await take_out(db, 6_000_001, NOW)
    assert (e.value.status, e.value.message) == (
        422,
        "You can take out up to ₹60,000.00, your available money.",
    )
    with pytest.raises(TradingError) as small:
        await take_out(db, 99, NOW)
    assert small.value.message == "Take out at least ₹1.00."
    assert (await take_out(db, 6_000_000, NOW)).available_paise == 0


async def test_entries_page(db: AsyncSession) -> None:
    for _ in range(5):
        await add_money(db, 100, NOW)
    first = await entries(db, before_id=None, limit=2)
    ids = [e.id for e in first]
    assert ids[0] > ids[1]
    second = await entries(db, before_id=ids[1], limit=2)
    third = await entries(db, before_id=second[1].id, limit=2)
    assert [len(first), len(second), len(third)] == [2, 2, 1]
    assert third[0].balance_paise == 100  # the oldest entry


async def test_balance_check_holds_in_the_database(db: AsyncSession) -> None:
    db.add(SavingsEntry(at=NOW, kind="added", words="Added", amount_paise=-1, balance_paise=-1))
    with pytest.raises(IntegrityError):
        await db.commit()
    await db.rollback()


async def test_take_out_waits_for_the_lock(db: AsyncSession) -> None:
    await add_money(db, LAKH, NOW)
    async with AsyncSession(db.bind) as first, AsyncSession(db.bind) as second:
        # A change to money in flight holds the lock...
        await first.execute(text("SELECT pg_advisory_xact_lock(hashtext(:k))"), {"k": MONEY_LOCK})
        task = asyncio.create_task(take_out(second, LAKH, NOW))
        await asyncio.sleep(0.3)
        assert not task.done()  # ...so the take-out waits for it,
        first.add(waiting_buy(blocked_paise=1))
        await first.commit()
        with pytest.raises(TradingError):
            await task  # then sees the money that change blocked.


async def test_savings_routes(api: Api) -> None:
    c = api.client
    assert (await c.get("/api/savings")).json() == {
        "balance_paise": 0,
        "blocked_paise": 0,
        "available_paise": 0,
    }
    added = await c.post("/api/savings/add", json={"amount_paise": LAKH})
    assert added.status_code == 200
    assert added.json()["available_paise"] == LAKH
    refused = await c.post("/api/savings/take-out", json={"amount_paise": LAKH + 1})
    assert refused.status_code == 422
    assert refused.json()["detail"] == "You can take out up to ₹1,00,000.00, your available money."
    await c.post("/api/savings/take-out", json={"amount_paise": 100})
    page = (await c.get("/api/savings/entries", params={"limit": 1})).json()
    assert [e["words"] for e in page["entries"]] == ["Taken out"]
    assert page["entries"][0]["amount_paise"] == -100
    assert page["entries"][0]["at"].startswith("2026-12-18T05:30:00")
    rest = (
        await c.get(
            "/api/savings/entries", params={"limit": 5, "before_id": page["next_before_id"]}
        )
    ).json()
    assert [e["words"] for e in rest["entries"]] == ["Added"]
    assert rest["next_before_id"] is None
    assert (await c.get("/api/savings/entries", params={"limit": 101})).status_code == 422
