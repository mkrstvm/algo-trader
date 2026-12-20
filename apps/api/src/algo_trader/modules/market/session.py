"""Is the market open? (Mock Trading Design §7.1.) A pure function of the time and the prices.

NSE trades Monday to Friday, 09:15 to 15:30 India time. There is no holiday list: on a
holiday the prices job still works but Yahoo returns no Nifty 50 bar from today, so by 09:30
we know there is no trading today.
"""

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")
OPEN = time(9, 15)
CLOSE = time(15, 30)
# By then a trading day has a Nifty 50 bar from today.
TELL = time(9, 30)
STALE_AFTER = timedelta(minutes=3)


@dataclass(frozen=True)
class Session:
    status: Literal["open", "closed", "no_trading"]
    label: str
    stale: bool  # open, and the prices stopped updating more than 3 minutes ago


def _next_open(t: datetime) -> str:
    if t.weekday() < 5 and t.time() < OPEN:
        return "today"
    tomorrow = t.date() + timedelta(days=1)
    day = tomorrow
    while day.weekday() >= 5:
        day += timedelta(days=1)
    return "tomorrow" if day == tomorrow else day.strftime("%A")


def opens_text(now: datetime) -> str:
    """When the market next opens, in words: "9:15 am Monday" (or "today", "tomorrow")."""
    return f"9:15 am {_next_open(now.astimezone(IST))}"


def _on(day: date, at: time) -> datetime:
    return datetime.combine(day, at, IST)


def session_at(
    now: datetime,
    *,
    last_success_at: datetime | None,
    nifty_bar_at: datetime | None,
    since: datetime | None = None,
) -> Session:
    """The session at `now`.

    `last_success_at`: the prices job's last successful fetch. `nifty_bar_at`: the start of the
    Nifty 50's latest 1-minute bar. `since`: when the job started watching; with no success yet,
    prices count as stale 3 minutes after it.
    """
    t = now.astimezone(IST)
    today = t.date()
    if t.weekday() < 5 and OPEN <= t.time() < CLOSE:
        fetched_today = last_success_at is not None and last_success_at >= _on(today, TELL)
        # No Nifty 50 bar at all means we don't know, not that the market is shut.
        nifty_earlier = nifty_bar_at is not None and nifty_bar_at.astimezone(IST).date() < today
        if t.time() >= TELL and fetched_today and nifty_earlier:
            return Session("no_trading", "No trading today", False)
        last = last_success_at or since
        stale = last is not None and now - last > STALE_AFTER
        return Session("open", "Open", stale)
    return Session("closed", f"Closed · opens 9:15 am {_next_open(t)}", False)
