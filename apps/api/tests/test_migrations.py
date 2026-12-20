import asyncio
import subprocess
import sys
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

API_DIR = Path(__file__).resolve().parents[1]


def alembic(pg_url: str, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603 - fixed argv, test only
        [sys.executable, "-m", "alembic", "-x", f"url={pg_url}", *args],
        cwd=API_DIR,
        capture_output=True,
        text=True,
        check=False,
    )


async def current_revision(pg_url: str) -> str | None:
    engine = create_async_engine(pg_url)
    try:
        async with engine.connect() as conn:
            return (await conn.execute(text("SELECT version_num FROM alembic_version"))).scalar()
    finally:
        await engine.dispose()


def test_upgrade_and_downgrade_roundtrip(pg_url: str) -> None:
    up = alembic(pg_url, "upgrade", "head")
    assert up.returncode == 0, up.stderr
    assert asyncio.run(current_revision(pg_url)) == "0009_practice_broker"

    down = alembic(pg_url, "downgrade", "base")
    assert down.returncode == 0, down.stderr

    again = alembic(pg_url, "upgrade", "head")
    assert again.returncode == 0, again.stderr


def test_models_match_the_migrations(migrated_url: str) -> None:
    """Autogenerate finds nothing to do: every model is what the migrations built."""
    result = alembic(migrated_url, "check")
    assert result.returncode == 0, result.stdout + result.stderr
