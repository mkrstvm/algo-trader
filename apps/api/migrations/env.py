"""Alembic environment: online, async, metadata from algo_trader.db.Base."""

import asyncio
from logging.config import fileConfig

from alembic import context
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import create_async_engine

from algo_trader.db import Base
from algo_trader.modules.daytrader import models as _daytrader_models  # noqa: F401
from algo_trader.modules.market import models as _market_models  # noqa: F401  register tables
from algo_trader.modules.screener import models as _screener_models  # noqa: F401
from algo_trader.modules.trading import models as _trading_models  # noqa: F401
from algo_trader.modules.watchlist import models as _watchlist_models  # noqa: F401

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def database_url() -> str:
    url = context.get_x_argument(as_dictionary=True).get("url")
    if url:
        return url
    from algo_trader.config import get_settings

    return str(get_settings().database_url)


def do_run_migrations(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=target_metadata)
    with context.begin_transaction():
        context.run_migrations()


async def run_migrations_online() -> None:
    engine = create_async_engine(database_url())
    async with engine.connect() as connection:
        await connection.run_sync(do_run_migrations)
    await engine.dispose()


if context.is_offline_mode():
    raise SystemExit("Offline migrations are not supported; run against a database.")
asyncio.run(run_migrations_online())
