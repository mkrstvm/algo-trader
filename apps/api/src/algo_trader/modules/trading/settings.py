"""Trading settings (Mock Trading Design §7.6, §7.7): the intraday square-off time."""

from datetime import time

from sqlalchemy.ext.asyncio import AsyncSession

from algo_trader.modules.trading.models import TradingSettings

DEFAULT_SQUAREOFF = time(15, 20)
EARLIEST_SQUAREOFF = time(15, 0)
LATEST_SQUAREOFF = time(15, 25)


async def squareoff_at(session: AsyncSession) -> time:
    """The square-off time in India; with no saved row, the default."""
    row = await session.get(TradingSettings, 1)
    return row.squareoff_at if row is not None else DEFAULT_SQUAREOFF
