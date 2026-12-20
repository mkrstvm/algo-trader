"""Zerodha-style charges per executed order (Mock Trading Design §7.6), in paise."""

from decimal import Decimal

from algo_trader.modules.trading.charges import RATES_CHECKED, charges


def test_rates_were_checked_on_20_dec_2026() -> None:
    assert RATES_CHECKED.isoformat() == "2026-12-20"


def test_delivery_buy() -> None:
    # ₹12,845.00: STT 12.845 + NSE 0.3943415 + SEBI 0.012845 + stamp 1.92675 + GST 0.0732936
    c = charges("CNC", "BUY", 1_284_500)
    assert c.total_paise == 1525
    assert c.brokerage == 0
    assert c.stt == Decimal("12.845")
    assert c.stamp == Decimal("1.92675")


def test_intraday_buy() -> None:
    c = charges("MIS", "BUY", 1_284_500)
    assert c.total_paise == 541
    assert c.brokerage == Decimal("3.8535")
    assert c.stt == 0


def test_intraday_sell() -> None:
    c = charges("MIS", "SELL", 1_300_000)
    assert c.total_paise == 834
    assert c.stt == Decimal("3.25")
    assert c.stamp == 0


def test_delivery_sell_with_dp() -> None:
    assert charges("CNC", "SELL", 1_300_000, dp=True).total_paise == 2883
    assert charges("CNC", "SELL", 1_300_000, dp=True).dp == Decimal("15.34")
    assert charges("CNC", "SELL", 1_300_000).total_paise == 1349


def test_intraday_brokerage_caps_at_20() -> None:
    buy = charges("MIS", "BUY", 10_000_000)
    assert buy.brokerage == Decimal(20)
    assert buy.total_paise == 3034
    assert charges("MIS", "SELL", 10_000_000).total_paise == 5234


def test_tiny_delivery_buy() -> None:
    assert charges("CNC", "BUY", 10_000).total_paise == 12


def test_dp_only_on_delivery_sells() -> None:
    assert charges("CNC", "BUY", 1_284_500, dp=True).total_paise == 1525
    assert charges("MIS", "SELL", 1_300_000, dp=True).total_paise == 834
