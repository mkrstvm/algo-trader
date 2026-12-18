"""Market session: open, closed, or no trading today (Mock Trading Design §7.1)."""

from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from algo_trader.modules.market.session import Session, session_at

IST = ZoneInfo("Asia/Kolkata")


def at(d: int, h: int, m: int, s: int = 0) -> datetime:
    """December 2026 in India: 17 Dec is a Thursday, 18 Fri, 19 Sat, 21 Mon."""
    return datetime(2026, 12, d, h, m, s, tzinfo=IST)


def closed(now: datetime) -> str:
    return session_at(now, last_success_at=None, nifty_bar_at=None).label


def test_open_in_session() -> None:
    s = session_at(at(18, 11, 0), last_success_at=at(18, 10, 59), nifty_bar_at=at(18, 10, 58))
    assert s == Session("open", "Open", False)


def test_stale_after_three_minutes() -> None:
    now = at(18, 11, 0)
    assert session_at(now, last_success_at=at(18, 10, 56, 59), nifty_bar_at=None).stale
    assert not session_at(now, last_success_at=at(18, 10, 57, 30), nifty_bar_at=None).stale


def test_never_fetched_is_stale_three_minutes_after_starting() -> None:
    now = at(18, 11, 0)
    assert not session_at(now, last_success_at=None, nifty_bar_at=None).stale
    assert session_at(now, last_success_at=None, nifty_bar_at=None, since=at(18, 10, 50)).stale
    assert not session_at(now, last_success_at=None, nifty_bar_at=None, since=at(18, 10, 58)).stale


def test_closed_labels() -> None:
    assert closed(at(18, 16, 0)) == "Closed · opens 9:15 am Monday"
    assert closed(at(17, 16, 0)) == "Closed · opens 9:15 am tomorrow"
    assert closed(at(21, 8, 0)) == "Closed · opens 9:15 am today"
    assert closed(at(19, 10, 0)) == "Closed · opens 9:15 am Monday"
    assert closed(at(18, 9, 14)) == "Closed · opens 9:15 am today"
    assert closed(at(18, 15, 30)) == "Closed · opens 9:15 am Monday"
    assert session_at(at(18, 16, 0), last_success_at=None, nifty_bar_at=None).status == "closed"


def test_no_trading_today() -> None:
    thursday_close = at(17, 15, 29)
    s = session_at(at(18, 10, 0), last_success_at=at(18, 9, 31), nifty_bar_at=thursday_close)
    assert s == Session("no_trading", "No trading today", False)
    # Too early to tell at 09:29, and a fetch before 09:30 doesn't count.
    early = session_at(at(18, 9, 29), last_success_at=at(18, 9, 28), nifty_bar_at=thursday_close)
    assert early.status == "open"
    s = session_at(at(18, 10, 0), last_success_at=at(18, 9, 29), nifty_bar_at=thursday_close)
    assert s.status == "open"
    # A Nifty bar from today means trading is on.
    s = session_at(at(18, 10, 0), last_success_at=at(18, 9, 59), nifty_bar_at=at(18, 9, 58))
    assert s.status == "open"


def test_session_uses_ist() -> None:
    now = datetime(2026, 12, 18, 3, 50, tzinfo=UTC)  # 09:20 in India
    assert session_at(now, last_success_at=now, nifty_bar_at=now).label == "Open"
    late = datetime(2026, 12, 18, 20, 0, tzinfo=UTC)  # already Saturday 01:30 in India
    assert closed(late) == "Closed · opens 9:15 am Monday"
