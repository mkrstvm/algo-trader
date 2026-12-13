"""Index constituent lists (public data from NSE), one CSV per index.

nifty50.csv comes from NSE's ind_nifty50list.csv, with Yahoo symbols (`<NSE symbol>.NS`).
Today's list is used for past dates too: that is survivorship bias, shown in the UI (spec §7).
"""

import csv
from datetime import date
from functools import cache
from importlib.resources import files

BENCHMARK = "^NSEI"
NIFTY50_AS_OF = date(2026, 12, 13)


@cache
def _load(name: str) -> tuple[dict[str, str], ...]:
    text = files(__package__).joinpath(f"{name}.csv").read_text(encoding="utf-8")
    return tuple(csv.DictReader(text.splitlines()))


def nifty50() -> list[str]:
    """Yahoo symbols of the Nifty 50, in file order."""
    return [row["symbol"] for row in _load("nifty50")]


def names() -> dict[str, str]:
    """Company name by Yahoo symbol."""
    return {row["symbol"]: row["name"] for row in _load("nifty50")} | {BENCHMARK: "Nifty 50"}
