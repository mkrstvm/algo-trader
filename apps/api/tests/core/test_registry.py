from dataclasses import dataclass

import pytest

from algo_trader.core import registry


@dataclass
class P:
    id: str


def test_build_rejects_duplicate_ids() -> None:
    with pytest.raises(ValueError, match="duplicate plugin id: a"):
        registry.build([P("a"), P("b"), P("a")])


def test_build_keys_by_id() -> None:
    assert list(registry.build([P("a"), P("b")])) == ["a", "b"]


def test_data_sources_lists_yahoo() -> None:
    assert "yahoo" in registry.data_sources()
    assert registry.data_source("yahoo").name == "Yahoo Finance"
    assert registry.DEFAULT_DATA_SOURCE == "yahoo"


def test_unknown_data_source_raises_keyerror() -> None:
    with pytest.raises(KeyError, match="nope"):
        registry.data_source("nope")


def test_strategies_are_registered() -> None:
    assert "pullback_uptrend" in registry.strategies()
    assert list(registry.strategies()) == ["pullback_uptrend", "quality_discount"]
    assert registry.strategy("pullback_uptrend").horizon == "short"
    assert registry.strategy("quality_discount").horizon == "long"


def test_registry_lists_the_paper_broker() -> None:
    assert list(registry.brokers()) == ["paper"]
    assert registry.brokers()["paper"].is_real_money is False


def test_rule_templates_fill_with_defaults() -> None:
    for s in registry.strategies().values():
        values = s.params().model_dump()
        assert s.rules, s.id
        for step, rule in s.rules:
            assert step and rule.format(**values)
