"""The day-trader catalogue: skills, actions, typed inputs and the argv built from them."""

from typing import Any

import pytest
from pydantic import ValidationError

from algo_trader.modules.daytrader import catalogue
from algo_trader.modules.daytrader.catalogue import SKILLS, action, skill

ORDER = [
    "scanner",
    "news",
    "entry",
    "exit",
    "timemachine",
    "budget",
    "risk",
    "broker",
    "alerts",
    "analyst",
    "insiders",
]


def argv(skill_id: str, action_id: str, inputs: dict[str, Any] | None = None) -> list[str]:
    act = action(skill_id, action_id)
    return act.argv(act.inputs.model_validate(inputs or {}))


def test_eleven_skills_in_flow_order() -> None:
    assert [s.id for s in SKILLS] == ORDER
    assert [s.step for s in SKILLS] == [1, 2, 3, 4, 5, 6, 7, 8, 9, None, None]
    for s in SKILLS:
        assert s.purpose and s.how_to and s.actions


def test_every_action_builds_argv_from_defaults() -> None:
    built = 0
    for s in SKILLS:
        for a in s.actions:
            try:
                inputs = a.inputs.model_validate({})
            except ValidationError:
                continue  # needs an input, e.g. a symbol
            args = a.argv(inputs)
            assert isinstance(args, list)
            assert all(isinstance(x, str) for x in args)
            built += 1
    assert built >= 15


def test_known_argv() -> None:
    assert argv("scanner", "daily") == ["daily", "--show", "25"]
    assert argv("scanner", "universe", {"index": "nifty50"}) == ["universe", "--index", "nifty50"]
    assert argv("scanner", "universe", {"index": "all"}) == ["universe"]
    assert argv("exit", "plan") == ["plan", "--stop", "or-mid", "--target", "2R", "--write"]
    assert argv("risk", "check") == []
    assert argv("alerts", "clock") == ["clock"]


def test_symbol_is_upper_cased() -> None:
    assert argv("entry", "check", {"symbol": "reliance"})[:2] == ["check", "RELIANCE"]
    assert argv("analyst", "results", {"symbol": "m&m"})[0] == "M&M"


@pytest.mark.parametrize("bad", ["RELIANCE; rm -rf /", "../x", "-h", "A" * 21, ""])
def test_bad_symbols_rejected(bad: str) -> None:
    with pytest.raises(ValidationError):
        argv("entry", "check", {"symbol": bad})


def test_unknown_input_rejected() -> None:
    with pytest.raises(ValidationError):
        argv("alerts", "clock", {"extra": 1})


def test_reply_is_one_token() -> None:
    assert argv("broker", "approve", {"index": 1, "reply": "yes --index 9"}) == [
        "approve",
        "--index",
        "1",
        "--reply=yes --index 9",
    ]


def test_price_alert_needs_a_level() -> None:
    with pytest.raises(ValidationError):
        argv("alerts", "price", {"symbol": "TCS"})
    assert argv("alerts", "price", {"symbol": "TCS", "above": 4000}) == [
        "add",
        "--symbol",
        "TCS",
        "--above",
        "4000.0",
    ]


def test_broker_actions_are_paper_guarded() -> None:
    assert all(a.paper_guard for a in skill("broker").actions)
    assert not any(a.paper_guard for s in SKILLS if s.id != "broker" for a in s.actions)


def test_no_broker_flags_anywhere() -> None:
    samples: dict[str, Any] = {
        "symbol": "TCS",
        "symbols": ["TCS"],
        "reply": "yes",
        "index": 1,
        "above": 1.0,
        "investor": "kacholia",
    }
    for s in SKILLS:
        for a in s.actions:
            fields = a.inputs.model_fields
            # Required fields, plus the optional ones that add flags.
            wanted = {k for k, f in fields.items() if f.is_required()} | {"above", "investor"}
            inputs = a.inputs.model_validate({k: samples[k] for k in fields if k in wanted})
            for arg in a.argv(inputs):
                assert not arg.startswith(("--broker", "--kite")), (s.id, a.id, arg)


def test_unknown_ids_raise_key_error() -> None:
    with pytest.raises(KeyError):
        catalogue.skill("nope")
    with pytest.raises(KeyError):
        catalogue.action("scanner", "nope")
