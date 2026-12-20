"""The intraday square-off time (Mock Trading Design §7.6)."""

from tests.trading.conftest import Api

WORDS = "Choose a time from 3:00 pm to 3:25 pm."


async def test_settings_range(api: Api) -> None:
    assert (await api.client.get("/api/trading/settings")).json() == {"squareoff_at": "15:20"}
    for bad in ("14:59", "15:26"):
        r = await api.client.put("/api/trading/settings", json={"squareoff_at": bad})
        assert (r.status_code, r.json()["detail"]) == (422, WORDS)
    for good in ("15:00", "15:25"):
        r = await api.client.put("/api/trading/settings", json={"squareoff_at": good})
        assert (r.status_code, r.json()) == (200, {"squareoff_at": good})
        assert (await api.client.get("/api/trading/settings")).json() == {"squareoff_at": good}
