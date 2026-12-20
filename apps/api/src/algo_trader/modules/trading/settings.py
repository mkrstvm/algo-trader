"""Trading settings (Mock Trading Design §7.6, §7.7): the intraday square-off time."""

from datetime import time

from sqlalchemy.ext.asyncio import AsyncSession

from algo_trader.modules.trading.models import TradingSettings
from algo_trader.modules.trading.savings import TradingError

DEFAULT_SQUAREOFF = time(15, 20)
EARLIEST_SQUAREOFF = time(15, 0)
LATEST_SQUAREOFF = time(15, 25)


async def squareoff_at(session: AsyncSession) -> time:
    """The square-off time in India; with no saved row, the default."""
    row = await session.get(TradingSettings, 1)
    return row.squareoff_at if row is not None else DEFAULT_SQUAREOFF


async def set_squareoff(session: AsyncSession, value: time) -> time:
    """Save the square-off time (3:00 pm to 3:25 pm). Raises TradingError(422) outside that."""
    value = value.replace(second=0, microsecond=0, tzinfo=None)
    if not EARLIEST_SQUAREOFF <= value <= LATEST_SQUAREOFF:
        raise TradingError(422, "Choose a time from 3:00 pm to 3:25 pm.")
    row = await session.get(TradingSettings, 1)
    if row is None:
        session.add(TradingSettings(id=1, squareoff_at=value))
    else:
        row.squareoff_at = value
    await session.commit()
    return value
