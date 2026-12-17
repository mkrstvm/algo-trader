// Day-trader skills as GET /api/daytrader/skills returns them (from the real catalogue).
// Regenerate after changing the catalogue: see docs/plans/2026-12-17-m5-day-trader.md, Task 5.
import type {
  DayTraderLimits,
  DayTraderRun,
  DayTraderSkill,
  DayTraderState,
} from "@algo-trader/api-client";

export const daytraderSkills: DayTraderSkill[] = [
  {
    id: "scanner",
    name: "Scanner",
    purpose: "Finds stocks worth watching today: breakouts, flags and oversold bounces.",
    how_to:
      "Update the stock list once a day, then run the pre-market scan before 9:15 am or the opening-range scan after 9:35 am. Hits go to your watchlist. A scan finds charts that match a rule; it is not a list of stocks to buy.",
    step: 1,
    reads: [],
    writes: ["watchlist.json", "universe.txt"],
    actions: [
      {
        id: "universe",
        label: "Update stock list",
        help: "Download NSE's list with price bands and closing-auction status.",
        inputs_schema: {
          additionalProperties: false,
          properties: {
            index: {
              default: "nifty50",
              description: "Nifty 50, Nifty 500, or every NSE stock",
              enum: ["nifty50", "nifty500", "all"],
              title: "Stocks",
              type: "string",
            },
          },
          title: "UniverseIn",
          type: "object",
        },
        defaults: {
          index: "nifty50",
        },
      },
      {
        id: "daily",
        label: "Pre-market scan",
        help: "Daily closes: 20-day breakouts, bull flags, oversold.",
        inputs_schema: {
          additionalProperties: false,
          properties: {
            show: {
              default: 25,
              maximum: 100,
              minimum: 1,
              title: "Hits to show",
              type: "integer",
            },
          },
          title: "DailyIn",
          type: "object",
        },
        defaults: {
          show: 25,
        },
      },
      {
        id: "orb",
        label: "Opening-range scan",
        help: "After 9:35 am: stocks that closed above their 9:15 to 9:30 range.",
        inputs_schema: {
          additionalProperties: false,
          properties: {
            at: {
              anyOf: [
                {
                  pattern: "^([01]\\d|2[0-3]):[0-5]\\d$",
                  type: "string",
                },
                {
                  type: "null",
                },
              ],
              default: null,
              title: "Cut the clock at (HH:MM, IST)",
            },
          },
          title: "OrbIn",
          type: "object",
        },
        defaults: {
          at: null,
        },
      },
    ],
    last_run: null,
  },
  {
    id: "news",
    name: "News",
    purpose: "What is new on your watchlist: NSE announcements and headlines.",
    how_to:
      "Run it after a scan. It shows only items you have not seen, newest first, tagged results, board meeting, deal, rating and so on, with how far each stock has moved.",
    step: 2,
    reads: ["watchlist.json", "portfolio.json"],
    writes: [],
    actions: [
      {
        id: "check",
        label: "Check news",
        help: "Announcements and headlines since the last check.",
        inputs_schema: {
          additionalProperties: false,
          properties: {
            symbols: {
              description: "Leave blank for your watchlist and positions",
              items: {
                type: "string",
              },
              maxItems: 20,
              title: "Stocks",
              type: "array",
            },
            hours: {
              default: 24,
              maximum: 168,
              minimum: 1,
              title: "Hours back",
              type: "integer",
            },
          },
          title: "NewsIn",
          type: "object",
        },
        defaults: {
          symbols: [],
          hours: 24,
        },
      },
    ],
    last_run: null,
  },
  {
    id: "entry",
    name: "Entry",
    purpose: "Tells you the moment to buy: a close above the opening range or your level.",
    how_to:
      "Pick one stock from the scan and check it. It says waiting (and how far), triggered (with the time and price), or expired. A trigger is saved for Exit.",
    step: 3,
    reads: ["watchlist.json"],
    writes: ["entry.json"],
    actions: [
      {
        id: "check",
        label: "Check one stock",
        help: "Has it broken out yet?",
        inputs_schema: {
          additionalProperties: false,
          properties: {
            symbol: {
              title: "Stock",
              type: "string",
            },
            setup: {
              default: "orb",
              description: "orb: opening-range breakout; level: your price",
              enum: ["orb", "level"],
              title: "Setup",
              type: "string",
            },
            level: {
              anyOf: [
                {
                  exclusiveMinimum: 0,
                  maximum: 1000000,
                  type: "number",
                },
                {
                  type: "null",
                },
              ],
              default: null,
              title: "Level (for setup level)",
            },
          },
          required: ["symbol"],
          title: "EntryCheckIn",
          type: "object",
        },
        defaults: {
          setup: "orb",
          level: null,
        },
      },
      {
        id: "watchlist",
        label: "Check the watchlist",
        help: "Every stock on the watchlist at once.",
        inputs_schema: {
          additionalProperties: false,
          properties: {},
          title: "NoInputs",
          type: "object",
        },
        defaults: {},
      },
    ],
    last_run: null,
  },
  {
    id: "exit",
    name: "Exit",
    purpose: "Sets the stop-loss and the target before you buy.",
    how_to:
      "Run it after Entry triggers. The stop is rounded to NSE's tick and kept inside the circuit limits; you also get a flat-by time before Zerodha's square-off.",
    step: 4,
    reads: ["entry.json"],
    writes: ["plan.json"],
    actions: [
      {
        id: "plan",
        label: "Plan stop and target",
        help: "Writes the trade plan.",
        inputs_schema: {
          additionalProperties: false,
          properties: {
            stop: {
              default: "or-mid",
              description: "Opening-range middle or low, 1%, or 1 ATR",
              enum: ["or-mid", "or-low", "pct:1", "atr:1"],
              title: "Stop rule",
              type: "string",
            },
            target: {
              default: "2R",
              enum: ["1R", "1.5R", "2R"],
              title: "Target",
              type: "string",
            },
          },
          title: "ExitPlanIn",
          type: "object",
        },
        defaults: {
          stop: "or-mid",
          target: "2R",
        },
      },
      {
        id: "show",
        label: "Show plan",
        help: "The current plan.",
        inputs_schema: {
          additionalProperties: false,
          properties: {},
          title: "NoInputs",
          type: "object",
        },
        defaults: {},
      },
    ],
    last_run: null,
  },
  {
    id: "timemachine",
    name: "Time Machine",
    purpose: "Replays the trade 10,000 times on past days and gives the odds after charges.",
    how_to:
      "Run it on the plan. It shows how often the target or the stop came first, the average result before and after charges, and an honest verdict. It is a simulation, not a prediction.",
    step: 5,
    reads: ["plan.json"],
    writes: ["timemachine.json"],
    actions: [
      {
        id: "run",
        label: "Run replay",
        help: "10,000 replays plus every past time the setup fired.",
        inputs_schema: {
          additionalProperties: false,
          properties: {
            replays: {
              default: 10000,
              maximum: 20000,
              minimum: 1000,
              title: "Replays",
              type: "integer",
            },
          },
          title: "ReplayIn",
          type: "object",
        },
        defaults: {
          replays: 10000,
        },
      },
    ],
    last_run: null,
  },
  {
    id: "budget",
    name: "Budget",
    purpose: "How many shares fit your max loss in rupees, charges included.",
    how_to:
      "Run it on the plan. It says which limit decided the size and writes one order proposal. A stop too far away for your max loss is refused, not shrunk. Change your limits on the Paper account page.",
    step: 6,
    reads: ["plan.json", "config.json"],
    writes: ["orders.json"],
    actions: [
      {
        id: "size",
        label: "Size the trade",
        help: "Writes the order proposal.",
        inputs_schema: {
          additionalProperties: false,
          properties: {
            limit: {
              default: false,
              title: "LIMIT order at the plan's entry (else MARKET)",
              type: "boolean",
            },
          },
          title: "SizeIn",
          type: "object",
        },
        defaults: {
          limit: false,
        },
      },
    ],
    last_run: null,
  },
  {
    id: "risk",
    name: "Risk",
    purpose: "PASS or BLOCK against your rules before any order.",
    how_to:
      "Run it on the proposed order. It checks max loss, daily loss, trades a day, market hours, holidays, circuits and square-off time. Only a PASS can be approved.",
    step: 7,
    reads: ["orders.json", "config.json"],
    writes: ["state/risk.json"],
    actions: [
      {
        id: "check",
        label: "Check orders",
        help: "PASS or BLOCK, with the reason.",
        inputs_schema: {
          additionalProperties: false,
          properties: {},
          title: "NoInputs",
          type: "object",
        },
        defaults: {},
      },
    ],
    last_run: null,
  },
  {
    id: "broker",
    name: "Broker (paper)",
    purpose: "Shows the order ticket and records a paper fill when you type yes.",
    how_to:
      "Show the tickets, then approve one by typing yes. Nothing is sent to Zerodha: the fill is simulated and recorded in your paper account. Close a position before the flat-by time.",
    step: 8,
    reads: ["orders.json", "state/risk.json"],
    writes: ["state/broker.json", "portfolio.json"],
    actions: [
      {
        id: "show",
        label: "Show tickets",
        help: "Every ticket, READY or not.",
        inputs_schema: {
          additionalProperties: false,
          properties: {},
          title: "NoInputs",
          type: "object",
        },
        defaults: {},
      },
      {
        id: "approve",
        label: "Approve (paper)",
        help: "Your reply is passed word for word; only a clear yes is recorded.",
        inputs_schema: {
          additionalProperties: false,
          properties: {
            index: {
              default: 1,
              maximum: 20,
              minimum: 1,
              title: "Order number",
              type: "integer",
            },
            reply: {
              maxLength: 100,
              minLength: 1,
              title: "Type your reply (yes to approve)",
              type: "string",
            },
          },
          required: ["reply"],
          title: "ApproveIn",
          type: "object",
        },
        defaults: {
          index: 1,
        },
      },
      {
        id: "decline",
        label: "Decline",
        help: "Say no to a ticket.",
        inputs_schema: {
          additionalProperties: false,
          properties: {
            index: {
              default: 1,
              maximum: 20,
              minimum: 1,
              title: "Order number",
              type: "integer",
            },
            reply: {
              anyOf: [
                {
                  maxLength: 100,
                  minLength: 1,
                  type: "string",
                },
                {
                  type: "null",
                },
              ],
              default: null,
              title: "Reason (optional)",
            },
          },
          title: "DeclineIn",
          type: "object",
        },
        defaults: {
          index: 1,
          reply: null,
        },
      },
      {
        id: "flatten",
        label: "Close a position",
        help: "Writes a sell ticket for shares you hold; then Risk and Approve it.",
        inputs_schema: {
          additionalProperties: false,
          properties: {
            symbol: {
              title: "Stock",
              type: "string",
            },
            qty: {
              anyOf: [
                {
                  maximum: 1000000,
                  minimum: 1,
                  type: "integer",
                },
                {
                  type: "null",
                },
              ],
              default: null,
              title: "Shares (blank: all you hold)",
            },
          },
          required: ["symbol"],
          title: "FlattenIn",
          type: "object",
        },
        defaults: {
          qty: null,
        },
      },
      {
        id: "log",
        label: "Trade log",
        help: "Every yes, no and fill.",
        inputs_schema: {
          additionalProperties: false,
          properties: {
            all: {
              default: false,
              title: "Every day, not only today",
              type: "boolean",
            },
          },
          title: "LogIn",
          type: "object",
        },
        defaults: {
          all: false,
        },
      },
    ],
    last_run: null,
  },
  {
    id: "alerts",
    name: "Alerts",
    purpose: "Watches the stop, the target and the get-out-by time.",
    how_to:
      "Add alerts from the plan, then press Check now during the day. Each alert rings once. The market clock and holidays tell you when NSE is open.",
    step: 9,
    reads: ["plan.json"],
    writes: ["alerts.json"],
    actions: [
      {
        id: "from_plan",
        label: "Add from plan",
        help: "Stop, target and flat-by, in one go.",
        inputs_schema: {
          additionalProperties: false,
          properties: {},
          title: "NoInputs",
          type: "object",
        },
        defaults: {},
      },
      {
        id: "price",
        label: "Add a price alert",
        help: "Ring above or below a price.",
        inputs_schema: {
          additionalProperties: false,
          properties: {
            symbol: {
              title: "Stock",
              type: "string",
            },
            above: {
              anyOf: [
                {
                  exclusiveMinimum: 0,
                  maximum: 1000000,
                  type: "number",
                },
                {
                  type: "null",
                },
              ],
              default: null,
              title: "Ring above ₹",
            },
            below: {
              anyOf: [
                {
                  exclusiveMinimum: 0,
                  maximum: 1000000,
                  type: "number",
                },
                {
                  type: "null",
                },
              ],
              default: null,
              title: "Ring below ₹",
            },
          },
          required: ["symbol"],
          title: "PriceAlertIn",
          type: "object",
        },
        defaults: {
          above: null,
          below: null,
        },
      },
      {
        id: "check",
        label: "Check now",
        help: "Fetch prices and ring.",
        inputs_schema: {
          additionalProperties: false,
          properties: {},
          title: "NoInputs",
          type: "object",
        },
        defaults: {},
      },
      {
        id: "list",
        label: "List alerts",
        help: "Every alert and its state.",
        inputs_schema: {
          additionalProperties: false,
          properties: {},
          title: "NoInputs",
          type: "object",
        },
        defaults: {},
      },
      {
        id: "clock",
        label: "Market clock",
        help: "Is NSE open, and when it next opens.",
        inputs_schema: {
          additionalProperties: false,
          properties: {},
          title: "NoInputs",
          type: "object",
        },
        defaults: {},
      },
      {
        id: "holidays",
        label: "Holidays",
        help: "NSE trading holidays this year.",
        inputs_schema: {
          additionalProperties: false,
          properties: {},
          title: "NoInputs",
          type: "object",
        },
        defaults: {},
      },
    ],
    last_run: null,
  },
  {
    id: "analyst",
    name: "Analyst",
    purpose: "Quarterly results from NSE filings: revenue, margins, profit and EPS.",
    how_to:
      "Give a stock. It reads the XBRL results filed with NSE and shows each quarter against the same quarter a year earlier, and when the next results are due.",
    step: null,
    reads: [],
    writes: [],
    actions: [
      {
        id: "results",
        label: "Analyse a company",
        help: "The last quarters, in rupee crore.",
        inputs_schema: {
          additionalProperties: false,
          properties: {
            symbol: {
              title: "Stock",
              type: "string",
            },
            quarters: {
              default: 5,
              maximum: 12,
              minimum: 2,
              title: "Quarters",
              type: "integer",
            },
            standalone: {
              default: false,
              title: "Standalone (parent company only)",
              type: "boolean",
            },
          },
          required: ["symbol"],
          title: "ResultsIn",
          type: "object",
        },
        defaults: {
          quarters: 5,
          standalone: false,
        },
      },
    ],
    last_run: null,
  },
  {
    id: "insiders",
    name: "Insiders",
    purpose: "Promoter and director trades, and big investors' bulk and block deals.",
    how_to:
      "Public disclosures, not inside information. Look at a stock's insider trades, today's bulk and block deals, or what is new since the last check.",
    step: null,
    reads: [],
    writes: [],
    actions: [
      {
        id: "pit",
        label: "Insider trades",
        help: "SEBI PIT filings by promoters, directors and relatives.",
        inputs_schema: {
          additionalProperties: false,
          properties: {
            symbol: {
              anyOf: [
                {
                  type: "string",
                },
                {
                  type: "null",
                },
              ],
              default: null,
              title: "Stock (blank: whole market)",
            },
            action: {
              anyOf: [
                {
                  enum: ["buy", "sell", "pledge"],
                  type: "string",
                },
                {
                  type: "null",
                },
              ],
              default: null,
              title: "Only",
            },
          },
          title: "PitIn",
          type: "object",
        },
        defaults: {
          symbol: null,
          action: null,
        },
      },
      {
        id: "deals",
        label: "Bulk and block deals",
        help: "Big investors by name.",
        inputs_schema: {
          additionalProperties: false,
          properties: {
            kind: {
              default: "all",
              enum: ["bulk", "block", "all"],
              title: "Deals",
              type: "string",
            },
            investor: {
              anyOf: [
                {
                  maxLength: 100,
                  minLength: 1,
                  type: "string",
                },
                {
                  type: "null",
                },
              ],
              default: null,
              title: "Investor name (e.g. Kacholia)",
            },
          },
          title: "DealsIn",
          type: "object",
        },
        defaults: {
          kind: "all",
          investor: null,
        },
      },
      {
        id: "investors",
        label: "Investors I follow",
        help: "Your saved list.",
        inputs_schema: {
          additionalProperties: false,
          properties: {},
          title: "NoInputs",
          type: "object",
        },
        defaults: {},
      },
      {
        id: "new",
        label: "What is new",
        help: "Filings and deals since the last check.",
        inputs_schema: {
          additionalProperties: false,
          properties: {},
          title: "NoInputs",
          type: "object",
        },
        defaults: {},
      },
    ],
    last_run: null,
  },
];

export const emptyState: DayTraderState = {
  paper: false,
  workspace_ready: false,
  files: Object.fromEntries(
    [
      "watchlist",
      "entry",
      "plan",
      "timemachine",
      "orders",
      "risk",
      "broker",
      "portfolio",
      "config",
      "alerts",
    ].map((k) => [k, null]),
  ),
};

/** A ready workspace with these files (data only; updated now). */
export function stateWith(files: Record<string, unknown>): DayTraderState {
  const now = new Date().toISOString();
  return {
    paper: true,
    workspace_ready: true,
    files: {
      ...emptyState.files,
      ...Object.fromEntries(
        Object.entries(files).map(([k, data]) => [k, { updated_at: now, data }]),
      ),
    },
  };
}

export const limits: DayTraderLimits = {
  budget: 50000,
  max_loss_per_trade_inr: 500,
  max_daily_loss_inr: 1500,
  max_trades_per_day: 3,
  no_entries_before: "09:30",
  no_entries_after: "14:45",
  product: "MIS",
};

export function runOf(over: Partial<DayTraderRun>): DayTraderRun {
  return {
    id: 1,
    skill: "alerts",
    action: "clock",
    action_label: "Market clock",
    status: "done",
    exit_code: 0,
    started_at: "2026-12-17T04:46:00Z",
    finished_at: "2026-12-17T04:46:05Z",
    inputs: {},
    stdout: "",
    stderr: "",
    files_changed: [],
    error: null,
    ...over,
  };
}
