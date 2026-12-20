"""Backtests were removed in M6 (Mock Trading Design §7.8): no routes, no tables."""

from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


async def test_backtest_routes_are_gone(client: AsyncClient) -> None:
    assert (await client.get("/api/backtests")).status_code == 404
    assert (await client.get("/api/backtests/1")).status_code == 404


async def test_backtest_tables_are_dropped(db: AsyncSession) -> None:
    rows = await db.execute(text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'"))
    assert {"backtest_runs", "backtest_periods"}.isdisjoint(rows.scalars().all())
