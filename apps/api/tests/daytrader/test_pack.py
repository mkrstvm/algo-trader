"""The vendored India Day Trader pack: pinned, startable offline, no data files."""

import subprocess
import sys
from pathlib import Path

import pytest

PACK = Path(__file__).resolve().parents[2] / "vendor" / "india_day_trader"
SCRIPTS = [
    "india-scanner/scan.py",
    "india-news/news.py",
    "india-entry/entry.py",
    "india-exit/exit.py",
    "india-timemachine/timemachine.py",
    "india-budget/size.py",
    "india-risk/check.py",
    "india-broker/ticket.py",
    "india-alerts/alerts.py",
    "india-analyst/results.py",
    "india-insiders/insiders.py",
]


def test_pack_is_pinned() -> None:
    assert (PACK / "VERSION").read_text().startswith("7417a8f")


@pytest.mark.parametrize("script", SCRIPTS)
def test_every_script_starts(script: str, tmp_path: Path) -> None:
    result = subprocess.run(  # noqa: S603 - fixed argv, vendored script
        [sys.executable, "-I", str(PACK / script), "--help"],
        cwd=tmp_path,
        capture_output=True,
        timeout=20,
        check=False,
    )
    assert result.returncode == 0, result.stderr


def test_no_fixtures_vendored() -> None:
    assert not (PACK / "tests").exists()
    data = [p for p in PACK.rglob("*") if p.suffix in {".csv", ".gz", ".xml"}]
    assert data == []
