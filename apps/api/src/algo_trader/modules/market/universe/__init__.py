"""Index constituent lists (public data from NSE), one CSV per index.

nifty50.csv comes from NSE's ind_nifty50list.csv and nifty500.csv from ind_nifty500list.csv, both
with Yahoo symbols (`<NSE symbol>.NS`). Today's list is used for past dates too: that is
survivorship bias, shown in the UI (spec §7).

The app speaks NSE symbols (`RELIANCE`, `M&M`); the CSVs and the price cache keep Yahoo's. Convert
only with nse() and yahoo(). The Nifty 500 is the list of stocks you can search, watch and trade
(Mock Trading Design §7.2).
"""

import csv
from dataclasses import dataclass
from datetime import date
from functools import cache
from importlib.resources import files

BENCHMARK = "^NSEI"
NIFTY50_AS_OF = date(2026, 12, 13)
NIFTY500_AS_OF = date(2026, 12, 18)


@cache
def _load(name: str) -> tuple[dict[str, str], ...]:
    text = files(__package__).joinpath(f"{name}.csv").read_text(encoding="utf-8")
    return tuple(csv.DictReader(text.splitlines()))


def nifty50() -> list[str]:
    """Yahoo symbols of the Nifty 50, in file order."""
    return [row["symbol"] for row in _load("nifty50")]


def names() -> dict[str, str]:
    """Company name by Yahoo symbol: the Nifty 500 (watched stocks are cached too), the Nifty 50."""
    wide = {row["symbol"]: row["name"] for row in _load("nifty500")}
    return wide | {row["symbol"]: row["name"] for row in _load("nifty50")} | {BENCHMARK: "Nifty 50"}


def nifty500() -> list[str]:
    """Yahoo symbols of the Nifty 500, in file order."""
    return [row["symbol"] for row in _load("nifty500")]


@dataclass(frozen=True)
class Stock:
    symbol: str  # NSE symbol, e.g. "RELIANCE"
    name: str
    industry: str


def nse(symbol: str) -> str:
    """Yahoo symbol → NSE symbol: "RELIANCE.NS" → "RELIANCE". An index ("^NSEI") is unchanged."""
    return symbol.removesuffix(".NS")


def yahoo(symbol: str) -> str:
    """NSE symbol → Yahoo symbol: "RELIANCE" → "RELIANCE.NS". An index ("^NSEI") is unchanged."""
    return symbol if symbol.startswith("^") else f"{symbol}.NS"


def normalise(symbol: str) -> str:
    """What someone typed, as an NSE symbol: trimmed and upper-cased."""
    return symbol.strip().upper()


@cache
def stocks() -> dict[str, Stock]:
    """Every stock you can search, watch or trade, by NSE symbol: the Nifty 500 and Nifty 50."""
    out: dict[str, Stock] = {}
    for index in ("nifty500", "nifty50"):
        for row in _load(index):
            symbol = nse(row["symbol"])
            out.setdefault(symbol, Stock(symbol, row["name"], row["industry"]))
    return out


def stock(symbol: str) -> Stock | None:
    return stocks().get(normalise(symbol))


def search(query: str, limit: int = 20) -> list[Stock]:
    """Stocks matching `query`, best first: the exact symbol, then symbols starting with it, then
    names with a word starting with it, then any symbol or name containing it. Alphabetical by
    symbol within each rank."""
    q = query.strip().upper()
    if not q:
        return []
    ranked: list[tuple[int, str, Stock]] = []
    for s in stocks().values():
        name = s.name.upper()
        if s.symbol == q:
            rank = 0
        elif s.symbol.startswith(q):
            rank = 1
        elif any(word.startswith(q) for word in name.split()):
            rank = 2
        elif q in s.symbol or q in name:
            rank = 3
        else:
            continue
        ranked.append((rank, s.symbol, s))
    ranked.sort(key=lambda r: (r[0], r[1]))
    return [s for _, _, s in ranked[:limit]]
