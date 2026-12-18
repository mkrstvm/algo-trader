"""Stocks you can watch and trade: search, prices and the market session.

Mock Trading Design §7.2 to §7.4.

Routes take and return NSE symbols ("RELIANCE", "M&M"), never Yahoo's.
"""

from fastapi import APIRouter, Query
from pydantic import BaseModel

from algo_trader.modules.market import universe

router = APIRouter(prefix="/api")


class StockHit(BaseModel):
    symbol: str
    name: str
    industry: str


@router.get("/stocks/search", response_model=list[StockHit])
async def search_stocks(q: str = Query("", max_length=40)) -> list[StockHit]:
    """Up to 20 Nifty 500 stocks whose symbol or name matches `q`, best first."""
    return [StockHit(symbol=s.symbol, name=s.name, industry=s.industry) for s in universe.search(q)]
