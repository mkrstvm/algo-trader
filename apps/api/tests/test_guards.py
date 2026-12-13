"""The data-file guard shared by pre-commit and CI (scripts/check-no-real-data.sh)."""

import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[3]
SCRIPT = REPO / "scripts" / "check-no-real-data.sh"


@pytest.mark.parametrize(
    ("path", "code"),
    [
        ("infra/.env", 1),
        ("a/b.xlsx", 1),
        ("apps/api/src/algo_trader/modules/market/universe/nifty50.csv", 0),
        ("apps/api/src/algo_trader/modules/market/universe/sub/x.csv", 1),
        ("data/prices.csv", 1),
    ],
)
def test_guard(path: str, code: int) -> None:
    result = subprocess.run([SCRIPT, path], capture_output=True, check=False)  # noqa: S603
    assert result.returncode == code
