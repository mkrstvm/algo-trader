"""The 11 India Day Trader skills, their menu actions, and the argv each action builds.

The browser sends only a skill id, an action id and typed inputs; the arguments are built here from
an allowlist (never a shell, never a free-form command line). No action ever passes a Kite or
broker flag: the app is paper only (spec day_trader_design §4).
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Annotated, Any, Literal, Self

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StringConstraints,
    model_validator,
)

Symbol = Annotated[
    str,
    # Upper-case before the pattern check (StringConstraints checks the pattern first).
    BeforeValidator(lambda v: v.strip().upper() if isinstance(v, str) else v),
    StringConstraints(pattern=r"^[A-Z0-9][A-Z0-9&-]{0,19}$"),
]
ShortText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
HHMM = Annotated[str, StringConstraints(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")]
Price = Annotated[float, Field(gt=0, le=1_000_000)]


class Inputs(BaseModel):
    model_config = ConfigDict(extra="forbid")


class NoInputs(Inputs):
    pass


@dataclass(frozen=True)
class Action:
    id: str
    label: str
    help: str
    script: str  # relative to the pack folder
    inputs: type[BaseModel]
    argv: Callable[[Any], list[str]]
    timeout_s: int = 120
    paper_guard: bool = False


@dataclass(frozen=True)
class Skill:
    id: str
    name: str
    purpose: str
    how_to: str
    step: int | None
    reads: list[str] = field(default_factory=list)
    writes: list[str] = field(default_factory=list)
    actions: list[Action] = field(default_factory=list)


def _opt(flag: str, value: object | None) -> list[str]:
    return [] if value is None else [flag, str(value)]


def _fixed(*args: str) -> Callable[[Any], list[str]]:
    return lambda _inputs: list(args)


# --- Scanner ---------------------------------------------------------------------------------


class UniverseIn(Inputs):
    index: Literal["nifty50", "nifty500", "all"] = Field(
        "nifty50", title="Stocks", description="Nifty 50, Nifty 500, or every NSE stock"
    )


class DailyIn(Inputs):
    show: int = Field(25, ge=1, le=100, title="Hits to show")


class OrbIn(Inputs):
    at: HHMM | None = Field(None, title="Cut the clock at (HH:MM, IST)")


SCAN = "india-scanner/scan.py"

# --- News ------------------------------------------------------------------------------------


class NewsIn(Inputs):
    symbols: list[Symbol] = Field(
        default_factory=list,
        max_length=20,
        title="Stocks",
        description="Leave blank for your watchlist and positions",
    )
    hours: int = Field(24, ge=1, le=168, title="Hours back")


def _news(i: NewsIn) -> list[str]:
    return (["--symbols", *i.symbols] if i.symbols else []) + ["--hours", str(i.hours)]


# --- Entry -----------------------------------------------------------------------------------


class EntryCheckIn(Inputs):
    symbol: Symbol = Field(title="Stock")
    setup: Literal["orb", "level"] = Field(
        "orb", title="Setup", description="orb: opening-range breakout; level: your price"
    )
    level: Price | None = Field(None, title="Level (for setup level)")


def _entry_check(i: EntryCheckIn) -> list[str]:
    return ["check", i.symbol, "--setup", i.setup, *_opt("--level", i.level), "--write"]


# --- Exit ------------------------------------------------------------------------------------


class ExitPlanIn(Inputs):
    stop: Literal["or-mid", "or-low", "pct:1", "atr:1"] = Field(
        "or-mid", title="Stop rule", description="Opening-range middle or low, 1%, or 1 ATR"
    )
    target: Literal["1R", "1.5R", "2R"] = Field("2R", title="Target")


# --- Time machine ----------------------------------------------------------------------------


class ReplayIn(Inputs):
    replays: int = Field(10_000, ge=1_000, le=20_000, title="Replays")


# --- Budget ----------------------------------------------------------------------------------


class SizeIn(Inputs):
    limit: bool = Field(False, title="LIMIT order at the plan's entry (else MARKET)")


# --- Broker (paper) --------------------------------------------------------------------------

TICKET = "india-broker/ticket.py"
Index = Annotated[int, Field(ge=1, le=20, title="Order number")]


class ApproveIn(Inputs):
    index: Index = 1
    reply: ShortText = Field(title="Type your reply (yes to approve)")


class DeclineIn(Inputs):
    index: Index = 1
    reply: ShortText | None = Field(None, title="Reason (optional)")


class FlattenIn(Inputs):
    symbol: Symbol = Field(title="Stock")
    qty: int | None = Field(None, ge=1, le=1_000_000, title="Shares (blank: all you hold)")


class LogIn(Inputs):
    all: bool = Field(False, title="Every day, not only today")


# --- Alerts ----------------------------------------------------------------------------------

ALERTS = "india-alerts/alerts.py"


class PriceAlertIn(Inputs):
    symbol: Symbol = Field(title="Stock")
    above: Price | None = Field(None, title="Ring above ₹")
    below: Price | None = Field(None, title="Ring below ₹")

    @model_validator(mode="after")
    def _a_level(self) -> Self:
        if self.above is None and self.below is None:
            raise ValueError("Give a price to ring above, below, or both.")
        return self


# --- Analyst ---------------------------------------------------------------------------------


class ResultsIn(Inputs):
    symbol: Symbol = Field(title="Stock")
    quarters: int = Field(5, ge=2, le=12, title="Quarters")
    standalone: bool = Field(False, title="Standalone (parent company only)")


# --- Insiders --------------------------------------------------------------------------------

INSIDERS = "india-insiders/insiders.py"


class PitIn(Inputs):
    symbol: Symbol | None = Field(None, title="Stock (blank: whole market)")
    action: Literal["buy", "sell", "pledge"] | None = Field(None, title="Only")


class DealsIn(Inputs):
    kind: Literal["bulk", "block", "all"] = Field("all", title="Deals")
    investor: ShortText | None = Field(None, title="Investor name (e.g. Kacholia)")


SKILLS: list[Skill] = [
    Skill(
        id="scanner",
        name="Scanner",
        purpose="Finds stocks worth watching today: breakouts, flags and oversold bounces.",
        how_to=(
            "Update the stock list once a day, then run the pre-market scan before 9:15 am "
            "or the opening-range scan after 9:35 am. Hits go to your watchlist. A scan finds "
            "charts that match a rule; it is not a list of stocks to buy."
        ),
        step=1,
        writes=["watchlist.json", "universe.txt"],
        actions=[
            Action(
                "universe",
                "Update stock list",
                "Download NSE's list with price bands and closing-auction status.",
                SCAN,
                UniverseIn,
                lambda i: ["universe", *([] if i.index == "all" else ["--index", i.index])],
                timeout_s=600,
            ),
            Action(
                "daily",
                "Pre-market scan",
                "Daily closes: 20-day breakouts, bull flags, oversold.",
                SCAN,
                DailyIn,
                lambda i: ["daily", "--show", str(i.show)],
                timeout_s=600,
            ),
            Action(
                "orb",
                "Opening-range scan",
                "After 9:35 am: stocks that closed above their 9:15 to 9:30 range.",
                SCAN,
                OrbIn,
                lambda i: ["orb", *_opt("--at", i.at)],
                timeout_s=600,
            ),
        ],
    ),
    Skill(
        id="news",
        name="News",
        purpose="What is new on your watchlist: NSE announcements and headlines.",
        how_to=(
            "Run it after a scan. It shows only items you have not seen, newest first, tagged "
            "results, board meeting, deal, rating and so on, with how far each stock has moved."
        ),
        step=2,
        reads=["watchlist.json", "portfolio.json"],
        actions=[
            Action(
                "check",
                "Check news",
                "Announcements and headlines since the last check.",
                "india-news/news.py",
                NewsIn,
                _news,
                timeout_s=180,
            ),
        ],
    ),
    Skill(
        id="entry",
        name="Entry",
        purpose="Tells you the moment to buy: a close above the opening range or your level.",
        how_to=(
            "Pick one stock from the scan and check it. It says waiting (and how far), "
            "triggered (with the time and price), or expired. A trigger is saved for Exit."
        ),
        step=3,
        reads=["watchlist.json"],
        writes=["entry.json"],
        actions=[
            Action(
                "check",
                "Check one stock",
                "Has it broken out yet?",
                "india-entry/entry.py",
                EntryCheckIn,
                _entry_check,
            ),
            Action(
                "watchlist",
                "Check the watchlist",
                "Every stock on the watchlist at once.",
                "india-entry/entry.py",
                NoInputs,
                _fixed("watchlist"),
                timeout_s=300,
            ),
        ],
    ),
    Skill(
        id="exit",
        name="Exit",
        purpose="Sets the stop-loss and the target before you buy.",
        how_to=(
            "Run it after Entry triggers. The stop is rounded to NSE's tick and kept inside "
            "the circuit limits; you also get a flat-by time before Zerodha's square-off."
        ),
        step=4,
        reads=["entry.json"],
        writes=["plan.json"],
        actions=[
            Action(
                "plan",
                "Plan stop and target",
                "Writes the trade plan.",
                "india-exit/exit.py",
                ExitPlanIn,
                lambda i: ["plan", "--stop", i.stop, "--target", i.target, "--write"],
            ),
            Action(
                "show",
                "Show plan",
                "The current plan.",
                "india-exit/exit.py",
                NoInputs,
                _fixed("show"),
            ),
        ],
    ),
    Skill(
        id="timemachine",
        name="Time Machine",
        purpose="Replays the trade 10,000 times on past days and gives the odds after charges.",
        how_to=(
            "Run it on the plan. It shows how often the target or the stop came first, the "
            "average result before and after charges, and an honest verdict. It is a "
            "simulation, not a prediction."
        ),
        step=5,
        reads=["plan.json"],
        writes=["timemachine.json"],
        actions=[
            Action(
                "run",
                "Run replay",
                "10,000 replays plus every past time the setup fired.",
                "india-timemachine/timemachine.py",
                ReplayIn,
                lambda i: ["run", "--replays", str(i.replays), "--write"],
                timeout_s=300,
            ),
        ],
    ),
    Skill(
        id="budget",
        name="Budget",
        purpose="How many shares fit your max loss in rupees, charges included.",
        how_to=(
            "Run it on the plan. It says which limit decided the size and writes one order "
            "proposal. A stop too far away for your max loss is refused, not shrunk. Change "
            "your limits on the Paper account page."
        ),
        step=6,
        reads=["plan.json", "config.json"],
        writes=["orders.json"],
        actions=[
            Action(
                "size",
                "Size the trade",
                "Writes the order proposal.",
                "india-budget/size.py",
                SizeIn,
                lambda i: [*(["--limit"] if i.limit else []), "--write"],
            ),
        ],
    ),
    Skill(
        id="risk",
        name="Risk",
        purpose="PASS or BLOCK against your rules before any order.",
        how_to=(
            "Run it on the proposed order. It checks max loss, daily loss, trades a day, "
            "market hours, holidays, circuits and square-off time. Only a PASS can be approved."
        ),
        step=7,
        reads=["orders.json", "config.json"],
        writes=["state/risk.json"],
        actions=[
            Action(
                "check",
                "Check orders",
                "PASS or BLOCK, with the reason.",
                "india-risk/check.py",
                NoInputs,
                _fixed(),
            ),
        ],
    ),
    Skill(
        id="broker",
        name="Broker (paper)",
        purpose="Shows the order ticket and records a paper fill when you type yes.",
        how_to=(
            "Show the tickets, then approve one by typing yes. Nothing is sent to Zerodha: the "
            "fill is simulated and recorded in your paper account. Close a position before the "
            "flat-by time."
        ),
        step=8,
        reads=["orders.json", "state/risk.json"],
        writes=["state/broker.json", "portfolio.json"],
        actions=[
            Action(
                "show",
                "Show tickets",
                "Every ticket, READY or not.",
                TICKET,
                NoInputs,
                _fixed("show"),
                paper_guard=True,
            ),
            Action(
                "approve",
                "Approve (paper)",
                "Your reply is passed word for word; only a clear yes is recorded.",
                TICKET,
                ApproveIn,
                lambda i: ["approve", "--index", str(i.index), f"--reply={i.reply}"],
                paper_guard=True,
            ),
            Action(
                "decline",
                "Decline",
                "Say no to a ticket.",
                TICKET,
                DeclineIn,
                lambda i: [
                    "decline",
                    "--index",
                    str(i.index),
                    *([] if i.reply is None else [f"--reply={i.reply}"]),
                ],
                paper_guard=True,
            ),
            Action(
                "flatten",
                "Close a position",
                "Writes a sell ticket for shares you hold; then Risk and Approve it.",
                TICKET,
                FlattenIn,
                lambda i: ["flatten", "--symbol", i.symbol, *_opt("--qty", i.qty)],
                paper_guard=True,
            ),
            Action(
                "log",
                "Trade log",
                "Every yes, no and fill.",
                TICKET,
                LogIn,
                lambda i: ["log", *(["--all"] if i.all else [])],
                paper_guard=True,
            ),
        ],
    ),
    Skill(
        id="alerts",
        name="Alerts",
        purpose="Watches the stop, the target and the get-out-by time.",
        how_to=(
            "Add alerts from the plan, then press Check now during the day. Each alert rings "
            "once. The market clock and holidays tell you when NSE is open."
        ),
        step=9,
        reads=["plan.json"],
        writes=["alerts.json"],
        actions=[
            Action(
                "from_plan",
                "Add from plan",
                "Stop, target and flat-by, in one go.",
                ALERTS,
                NoInputs,
                _fixed("add", "--from-plan"),
            ),
            Action(
                "price",
                "Add a price alert",
                "Ring above or below a price.",
                ALERTS,
                PriceAlertIn,
                lambda i: [
                    "add",
                    "--symbol",
                    i.symbol,
                    *_opt("--above", i.above),
                    *_opt("--below", i.below),
                ],
            ),
            Action(
                "check", "Check now", "Fetch prices and ring.", ALERTS, NoInputs, _fixed("check")
            ),
            Action(
                "list",
                "List alerts",
                "Every alert and its state.",
                ALERTS,
                NoInputs,
                _fixed("list"),
            ),
            Action(
                "clock",
                "Market clock",
                "Is NSE open, and when it next opens.",
                ALERTS,
                NoInputs,
                _fixed("clock"),
            ),
            Action(
                "holidays",
                "Holidays",
                "NSE trading holidays this year.",
                ALERTS,
                NoInputs,
                _fixed("holidays"),
            ),
        ],
    ),
    Skill(
        id="analyst",
        name="Analyst",
        purpose="Quarterly results from NSE filings: revenue, margins, profit and EPS.",
        how_to=(
            "Give a stock. It reads the XBRL results filed with NSE and shows each quarter "
            "against the same quarter a year earlier, and when the next results are due."
        ),
        step=None,
        actions=[
            Action(
                "results",
                "Analyse a company",
                "The last quarters, in rupee crore.",
                "india-analyst/results.py",
                ResultsIn,
                lambda i: [
                    i.symbol,
                    "--quarters",
                    str(i.quarters),
                    *(["--standalone"] if i.standalone else []),
                ],
                timeout_s=180,
            ),
        ],
    ),
    Skill(
        id="insiders",
        name="Insiders",
        purpose="Promoter and director trades, and big investors' bulk and block deals.",
        how_to=(
            "Public disclosures, not inside information. Look at a stock's insider trades, "
            "today's bulk and block deals, or what is new since the last check."
        ),
        step=None,
        actions=[
            Action(
                "pit",
                "Insider trades",
                "SEBI PIT filings by promoters, directors and relatives.",
                INSIDERS,
                PitIn,
                lambda i: [
                    "pit",
                    *([] if i.symbol is None else [i.symbol]),
                    *_opt("--action", i.action),
                ],
                timeout_s=180,
            ),
            Action(
                "deals",
                "Bulk and block deals",
                "Big investors by name.",
                INSIDERS,
                DealsIn,
                lambda i: [
                    "deals",
                    "--kind",
                    i.kind,
                    *([] if i.investor is None else [f"--investor={i.investor}"]),
                ],
                timeout_s=180,
            ),
            Action(
                "investors",
                "Investors I follow",
                "Your saved list.",
                INSIDERS,
                NoInputs,
                _fixed("investors", "list"),
            ),
            Action(
                "new",
                "What is new",
                "Filings and deals since the last check.",
                INSIDERS,
                NoInputs,
                _fixed("new"),
                timeout_s=180,
            ),
        ],
    ),
]

_BY_ID = {s.id: s for s in SKILLS}


def skill(skill_id: str) -> Skill:
    return _BY_ID[skill_id]


def action(skill_id: str, action_id: str) -> Action:
    for a in skill(skill_id).actions:
        if a.id == action_id:
            return a
    raise KeyError(action_id)
