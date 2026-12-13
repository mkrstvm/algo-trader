import os
from datetime import date, timedelta
from typing import Any

import numpy as np
import pandas as pd
import pytest

from algo_trader.core.plugins import BAR_COLUMNS
from algo_trader.plugins.data.yahoo import YahooDataSource

FIELDS = ["Open", "High", "Low", "Close", "Adj Close", "Volume"]


def yahoo_frame(data: dict[str, list[list[float]]], days: list[str]) -> pd.DataFrame:
    """A frame shaped like yfinance.download(..., group_by="ticker"): (Ticker, Price) columns."""
    cols = pd.MultiIndex.from_product([list(data), FIELDS], names=["Ticker", "Price"])
    rows = [[v for t in data for v in data[t][i]] for i in range(len(days))]
    index = pd.DatetimeIndex(pd.to_datetime(days), name="Date")
    return pd.DataFrame(rows, index=index, columns=cols)


class FakeDownload:
    def __init__(self, frame: pd.DataFrame) -> None:
        self.frame = frame
        self.calls: list[tuple[list[str], dict[str, Any]]] = []

    def __call__(self, symbols: list[str], **kwargs: Any) -> pd.DataFrame:
        self.calls.append((symbols, kwargs))
        return self.frame


def test_normalizes_to_long_format() -> None:
    frame = yahoo_frame(
        {
            "AAA.NS": [[10, 11, 9, 10.5, 10.4, 100], [10.5, 12, 10, 11.5, 11.4, 200]],
            "BBB.NS": [[20, 21, 19, 20.5, 20.4, 300], [20.5, 22, 20, 21.5, 21.4, 400]],
        },
        ["2026-12-10", "2026-12-11"],
    )
    src = YahooDataSource(download=FakeDownload(frame))
    out = src.daily_bars(["AAA.NS", "BBB.NS"], date(2026, 12, 10), date(2026, 12, 11))
    assert tuple(out.columns) == BAR_COLUMNS
    assert len(out) == 4
    first = out.iloc[0]
    assert first["symbol"] == "AAA.NS"
    assert first["date"] == date(2026, 12, 10)
    assert type(first["date"]) is date
    assert (first["close"], first["adj_close"], first["volume"]) == (10.5, 10.4, 100)
    assert list(out["symbol"]) == ["AAA.NS", "AAA.NS", "BBB.NS", "BBB.NS"]


def test_end_is_inclusive() -> None:
    fake = FakeDownload(yahoo_frame({"AAA.NS": [[1, 1, 1, 1, 1, 1]]}, ["2026-12-11"]))
    YahooDataSource(download=fake).daily_bars(["AAA.NS"], date(2026, 12, 1), date(2026, 12, 11))
    symbols, kwargs = fake.calls[0]
    assert symbols == ["AAA.NS"]
    assert kwargs["start"] == date(2026, 12, 1)
    assert kwargs["end"] == date(2026, 12, 12)
    assert kwargs["auto_adjust"] is False
    assert kwargs["group_by"] == "ticker"


def test_drops_nan_rows_and_failed_symbols() -> None:
    nan = np.nan
    frame = yahoo_frame(
        {
            "AAA.NS": [[1, 1, 1, 1, 1, 1], [nan, 2, 2, 2, 2, 2]],
            "BAD.NS": [[nan] * 6, [nan] * 6],
        },
        ["2026-12-10", "2026-12-11"],
    )
    out = YahooDataSource(download=FakeDownload(frame)).daily_bars(
        ["AAA.NS", "BAD.NS"], date(2026, 12, 10), date(2026, 12, 11)
    )
    assert list(out["symbol"]) == ["AAA.NS"]
    assert list(out["date"]) == [date(2026, 12, 10)]


def test_missing_volume_is_zero() -> None:
    frame = yahoo_frame({"^NSEI": [[1, 1, 1, 1, 1, np.nan]]}, ["2026-12-11"])
    out = YahooDataSource(download=FakeDownload(frame)).daily_bars(
        ["^NSEI"], date(2026, 12, 11), date(2026, 12, 11)
    )
    assert out.iloc[0]["volume"] == 0


def test_empty_symbol_list_does_not_download() -> None:
    fake = FakeDownload(pd.DataFrame())
    out = YahooDataSource(download=fake).daily_bars([], date(2026, 12, 1), date(2026, 12, 11))
    assert fake.calls == []
    assert tuple(out.columns) == BAR_COLUMNS
    assert out.empty


def test_empty_download_gives_empty_frame() -> None:
    out = YahooDataSource(download=FakeDownload(pd.DataFrame())).daily_bars(
        ["AAA.NS"], date(2026, 12, 1), date(2026, 12, 11)
    )
    assert tuple(out.columns) == BAR_COLUMNS
    assert out.empty


@pytest.mark.network
@pytest.mark.skipif(
    os.environ.get("ALGO_TRADER_NETWORK_TESTS") != "1", reason="set ALGO_TRADER_NETWORK_TESTS=1"
)
def test_live_download() -> None:
    end = date.today()
    out = YahooDataSource().daily_bars(["RELIANCE.NS", "^NSEI"], end - timedelta(days=10), end)
    assert set(out["symbol"]) == {"RELIANCE.NS", "^NSEI"}
