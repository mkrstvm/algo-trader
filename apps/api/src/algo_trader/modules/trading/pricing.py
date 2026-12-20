"""A stock's price as the practice broker sees it (Mock Trading Design §7.2, §7.6)."""

from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from algo_trader.modules.market import universe
from algo_trader.modules.market.jobs import MarketRefresher
from algo_trader.modules.market.quotes import PricesJob, is_fresh, load_quotes
from algo_trader.modules.market.session import session_at
from algo_trader.modules.trading.money import to_paise
from algo_trader.modules.trading.orders import Market


async def market_for(
    session: AsyncSession,
    symbol: str,
    now: datetime,
    job: PricesJob,
    refresher: MarketRefresher,
) -> Market:
    """The stock's price and whether orders may fill at it. A stock with no 1-minute price is
    fetched in the background; one outside the Nifty 50 with no history starts loading it."""
    symbol = universe.normalise(symbol)
    if universe.stock(symbol) is None:
        return Market(None, None, fresh=False, open=False)
    views = await load_quotes(session, refresher.source.id, [symbol, universe.BENCHMARK])
    q, nifty = views[symbol], views[universe.BENCHMARK]
    if q.kind != "minute":
        job.fetch_soon([symbol])
    if q.prev_close is None and universe.yahoo(symbol) not in universe.nifty50():
        refresher.load_history([universe.yahoo(symbol)])
    s = session_at(
        now, last_success_at=job.last_success_at, nifty_bar_at=nifty.as_of, since=job.started_at
    )
    return Market(
        price_paise=to_paise(q.price) if q.price is not None else None,
        bar_at=q.as_of if q.kind == "minute" else None,
        fresh=is_fresh(q, now),
        open=s.status == "open",
    )
