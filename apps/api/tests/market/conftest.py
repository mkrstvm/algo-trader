from algo_trader.modules.market import universe
from tests.conftest import Factory
from tests.market.fakes import FakeSource

__all__ = ["ALL_SYMBOLS", "Factory", "small_fake"]

ALL_SYMBOLS = [*universe.nifty50(), universe.BENCHMARK]


def small_fake() -> FakeSource:
    return FakeSource(ALL_SYMBOLS, history_days=10)
