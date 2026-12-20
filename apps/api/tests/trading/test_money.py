from algo_trader.modules.trading.money import inr_paise, to_paise


def test_to_paise_rounds_market_floats() -> None:
    assert to_paise(1253.5999755859375) == 125360
    assert to_paise(7507.5) == 750750


def test_inr_paise_groups_the_indian_way() -> None:
    assert inr_paise(45_230_000) == "₹4,52,300.00"
    assert inr_paise(1_284_500) == "₹12,845.00"
    assert inr_paise(10_000_000_000) == "₹10,00,00,000.00"  # ₹10 crore
    assert inr_paise(100_000_000_000) == "₹1,00,00,00,000.00"  # ₹100 crore
    assert inr_paise(-1534) == "−₹15.34"
    assert inr_paise(5) == "₹0.05"
    assert inr_paise(0) == "₹0.00"
