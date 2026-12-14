"""Write the API's OpenAPI schema (the source of packages/api-client's generated types).

Usage (from the repo root): uv run --directory apps/api python ../../scripts/export-openapi.py
"""

import json
from pathlib import Path

from algo_trader.config import Settings
from algo_trader.main import create_app

OUT = Path(__file__).resolve().parents[1] / "packages" / "api-client" / "openapi.json"

# The schema needs no database: building the app doesn't connect.
app = create_app(
    Settings(database_url="postgresql+asyncpg://x:x@127.0.0.1:1/x", env="dev"),  # type: ignore[arg-type]
)
OUT.write_text(json.dumps(app.openapi(), indent=2, sort_keys=True) + "\n", encoding="utf-8")
print(f"wrote {OUT}")
