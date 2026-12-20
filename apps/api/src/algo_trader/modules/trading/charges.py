"""Charges on one executed NSE equity order, as Zerodha charges them (Mock Trading Design §7.6).

Rates from zerodha.com/charges, checked on RATES_CHECKED. The vendored day-trader pack has NSE's
transaction charge as 0.00297%; Zerodha's page now says 0.00307%. The DP charge (₹15.34) already
includes its GST. There is no auto square-off fee here (design §13, call 13).
"""

from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal

RATES_CHECKED = date(2026, 12, 20)

type Product = Literal["CNC", "MIS"]  # Delivery, Intraday
type Side = Literal["BUY", "SELL"]

INTRADAY_BROKERAGE = Decimal("0.0003")  # 0.03%, at most BROKERAGE_CAP per order
BROKERAGE_CAP = Decimal(20)
STT_DELIVERY = Decimal("0.001")  # 0.1% on buys and sells
STT_INTRADAY_SELL = Decimal("0.00025")  # 0.025% on sells
NSE_TRANSACTION = Decimal("0.0000307")  # 0.00307%
SEBI = Decimal("0.000001")  # ₹10 per crore
STAMP_DELIVERY_BUY = Decimal("0.00015")  # 0.015%
STAMP_INTRADAY_BUY = Decimal("0.00003")  # 0.003%
GST = Decimal("0.18")  # on brokerage + transaction + SEBI
DP_CHARGE = Decimal("15.34")  # per stock, on each day it is sold from Delivery; GST included


@dataclass(frozen=True)
class Charges:
    """Each part in rupees, unrounded; the total rounded half-up to paise."""

    brokerage: Decimal
    stt: Decimal
    exchange: Decimal
    sebi: Decimal
    stamp: Decimal
    gst: Decimal
    dp: Decimal
    total_paise: int


def charges(product: Product, side: Side, value_paise: int, *, dp: bool = False) -> Charges:
    """The charges on one order worth `value_paise` (shares times the fill price).

    `dp`: this is the day's first Delivery sell of the stock, so the DP charge applies.
    """
    value = Decimal(value_paise) / 100
    intraday = product == "MIS"
    buy = side == "BUY"
    brokerage = min(BROKERAGE_CAP, INTRADAY_BROKERAGE * value) if intraday else Decimal(0)
    if intraday:
        stt = Decimal(0) if buy else STT_INTRADAY_SELL * value
    else:
        stt = STT_DELIVERY * value
    exchange = NSE_TRANSACTION * value
    sebi = SEBI * value
    stamp = (STAMP_INTRADAY_BUY if intraday else STAMP_DELIVERY_BUY) * value if buy else Decimal(0)
    gst = GST * (brokerage + exchange + sebi)
    dp_charge = DP_CHARGE if dp and not intraday and not buy else Decimal(0)
    total = brokerage + stt + exchange + sebi + stamp + gst + dp_charge
    total_paise = int((total * 100).quantize(Decimal(1), rounding=ROUND_HALF_UP))
    return Charges(brokerage, stt, exchange, sebi, stamp, gst, dp_charge, total_paise)
