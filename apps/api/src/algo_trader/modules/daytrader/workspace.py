"""The day-trader workspace: the pack's scripts read and write <root>/trader-in/."""

import json
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

# Name in the API -> path under trader-in/.
STATE_FILES: dict[str, str] = {
    "watchlist": "watchlist.json",
    "entry": "entry.json",
    "plan": "plan.json",
    "timemachine": "timemachine.json",
    "orders": "orders.json",
    "risk": "state/risk.json",
    "broker": "state/broker.json",
    "portfolio": "portfolio.json",
    "config": "config.json",
    "alerts": "alerts.json",
}
CONFIG_EXAMPLE = Path("india-budget") / "config.example.json"


def trader_in(root: Path) -> Path:
    return root / "trader-in"


def _read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def read_config(root: Path) -> dict[str, Any] | None:
    data = _read_json(trader_in(root) / "config.json")
    return data if isinstance(data, dict) else None


def ensure_config(root: Path, pack: Path) -> None:
    """A first run gets the pack's example config, always on paper."""
    path = trader_in(root) / "config.json"
    if path.exists():
        return
    example = _read_json(pack / CONFIG_EXAMPLE)
    _write_json(path, (example if isinstance(example, dict) else {}) | {"paper": True})


def is_paper(root: Path) -> bool:
    cfg = read_config(root)
    return cfg is not None and cfg.get("paper") is True


def write_config(root: Path, pack: Path, limits: dict[str, Any]) -> dict[str, Any]:
    """Merge the owner's limits into the config. Paper is forced on: the app never turns it off."""
    ensure_config(root, pack)
    cfg = (read_config(root) or {}) | limits | {"paper": True}
    _write_json(trader_in(root) / "config.json", cfg)
    return cfg


def snapshot(root: Path) -> dict[str, float]:
    base = trader_in(root)
    if not base.is_dir():
        return {}
    return {
        p.relative_to(base).as_posix(): p.stat().st_mtime for p in base.rglob("*") if p.is_file()
    }


def changed(before: dict[str, float], after: dict[str, float]) -> list[str]:
    return sorted(k for k, t in after.items() if before.get(k) != t)


def read_state(root: Path) -> dict[str, dict[str, Any] | None]:
    """Each known file as {updated_at, data}, or None when it is missing or not JSON."""
    out: dict[str, dict[str, Any] | None] = {}
    for name, rel in STATE_FILES.items():
        path = trader_in(root) / rel
        data = _read_json(path) if path.is_file() else None
        out[name] = (
            None
            if data is None
            else {
                "updated_at": datetime.fromtimestamp(path.stat().st_mtime, UTC).isoformat(),
                "data": data,
            }
        )
    return out
