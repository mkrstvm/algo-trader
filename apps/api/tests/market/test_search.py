"""Stock search over the Nifty 500 (Mock Trading Design §7.2)."""

from httpx import AsyncClient

from algo_trader.modules.market import universe


def test_search_ranks_symbol_prefix_first() -> None:
    assert universe.search("rel")[0].symbol == "RELIANCE"


def test_search_exact_symbol_beats_prefix() -> None:
    # "ABB" is a symbol, and other symbols start with "ABB" too.
    assert universe.search("abb")[0].symbol == "ABB"


def test_search_by_name() -> None:
    assert "INFY" in [s.symbol for s in universe.search("infosys")]


def test_search_finds_m_and_m() -> None:
    assert universe.search("m&m")[0].symbol == "M&M"


def test_search_limit_and_blank() -> None:
    assert len(universe.search("a")) == 20
    assert len(universe.search("a", limit=5)) == 5
    assert universe.search("  ") == []


async def test_search_route(client: AsyncClient) -> None:
    r = await client.get("/api/stocks/search", params={"q": "tcs"})
    assert r.status_code == 200
    assert r.json()[0] == {
        "symbol": "TCS",
        "name": "Tata Consultancy Services Ltd.",
        "industry": "Information Technology",
    }


async def test_search_route_rejects_long_queries(client: AsyncClient) -> None:
    r = await client.get("/api/stocks/search", params={"q": "x" * 41})
    assert r.status_code == 422
