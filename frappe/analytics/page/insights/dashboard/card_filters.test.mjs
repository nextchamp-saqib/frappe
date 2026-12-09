// node --test frappe/analytics/page/insights/dashboard/card_filters.test.mjs
import assert from "node:assert/strict";
import test from "node:test";

import {
  card_period,
  card_subtitle,
  clean_filter,
  describe_filters,
  implied_by_own,
  has_day_filter,
  joined_conditions,
  filters_after_removal,
  own_period_filter,
  period_note,
  reached_words,
  skip_notes,
  not_held_filters,
  spec_as_run,
} from "./card_filters.js";
import { empty_words } from "../empty_words.js";

const company = { fieldname: "company", label: "Company" };

test("a filter goes with the last card it reached", () => {
  const named = { ...company, applies_to: ["Sales"] };
  const left = [{ item_type: "Chart", chart: "Orders" }];
  assert.deepEqual(filters_after_removal([named], left, "Sales"), {
    filters: [],
    gone: ["Company"],
  });
  // a filter of every card stays while a chart is left, and goes with the last one
  assert.deepEqual(filters_after_removal([company], left, "Sales"), {
    filters: [company],
    gone: [],
  });
  assert.deepEqual(
    filters_after_removal([company], [{ item_type: "Text" }], "Sales"),
    {
      filters: [],
      gone: ["Company"],
    }
  );
});

test("a filter of several cards keeps the ones left", () => {
  const named = { ...company, applies_to: ["Sales", "Orders"] };
  const left = [{ item_type: "Chart", chart: "Orders" }];
  assert.deepEqual(filters_after_removal([named], left, "Sales").filters, [
    { ...company, applies_to: ["Orders"] },
  ]);
});

test("a chart that is still on the dashboard keeps every filter", () => {
  const named = { ...company, applies_to: ["Sales"] };
  const left = [{ item_type: "Chart", chart: "Sales" }];
  assert.deepEqual(filters_after_removal([named], left, "Sales"), {
    filters: [named],
    gone: [],
  });
});

test("a filter that reaches no card stays when another chart's card goes", () => {
  const none = { ...company, applies_to: [] };
  const left = [{ item_type: "Chart", chart: "Orders" }];
  assert.deepEqual(filters_after_removal([none], left, "Sales"), {
    filters: [none],
    gone: [],
  });
});

test("a card says its own filters in words", () => {
  assert.deepEqual(
    describe_filters(
      [
        ["territory", "=", "South India"],
        ["creation", "timespan", "last month"],
        ["status", "in", ["Paid", "Unpaid", "Overdue"]],
        ["territory", "descendants of (inclusive)", "India"],
      ],
      {
        label_of: (f) =>
          ({ territory: "Territory", creation: "Created On", status: "Status" }[
            f
          ]),
      }
    ),
    [
      "Territory is South India",
      "Created On Last month",
      "Status is Paid, Unpaid, Overdue",
      "Territory is India",
    ]
  );
});

test("any of several conditions is said, each joined by or", () => {
  assert.deepEqual(
    describe_filters([
      {
        any: [
          ["territory", "=", "North"],
          ["customer_group", "=", "Retail"],
        ],
      },
    ]),
    ["territory is North or customer_group is Retail"]
  );
});

test("a filter on a record keeps its match and its map of fields when the editor saves it", () => {
  const record = {
    label: "Customer",
    fieldname: "customer",
    fieldtype: "Link",
    options: "Customer",
    match: "record",
    fields: {
      "Sales Invoice": "customer",
      "Payment Entry": { field: "party", type_field: "party_type" },
    },
    _open: true,
  };
  const { _open, ...kept } = record;
  assert.deepEqual(clean_filter(record), kept);
});

test("the rows behind a point read the card's interval where its chart has one", () => {
  const trend = {
    metrics: [{ metric: "Net Sales" }],
    time: { interval: "month" },
  };
  assert.deepEqual(spec_as_run(trend, { interval: "week" }).time, {
    interval: "week",
  });
  // a breakdown is not turned into a trend
  const breakdown = {
    metrics: [{ metric: "Net Sales" }],
    group_by: ["territory"],
  };
  assert.equal(spec_as_run(breakdown, { interval: "week" }).time, undefined);
  // an interval the run skipped is not the card's
  assert.deepEqual(
    spec_as_run(trend, { interval: "hour" }, [
      { interval: "hour", reason: "days" },
    ]).time,
    { interval: "month" }
  );
});

test("a filter on a record reaches Explore as the filters the card ran on its source", () => {
  const spec = {
    metrics: [{ doctype: "Payment Entry", aggregate: "count" }],
    filters: [["docstatus", "=", 1]],
  };
  const held = [
    ["party", "=", "Jaipur Timber Works"],
    ["party_type", "=", "Customer"],
  ];
  assert.deepEqual(
    spec_as_run(spec, {
      filters: [["company", "=", "Kaveri"]],
      record_as_filters: { customer: held, supplier: null },
    }).filters,
    [["docstatus", "=", 1], ["company", "=", "Kaveri"], ...held]
  );
});

test("only a filter on a record the spec cannot hold is said, and read by the dashboard's map", () => {
  const run = {
    record_filters: [
      ["customer", "=", "Jaipur Timber Works"],
      ["supplier", "=", "Agra Builders"],
      ["project", "=", "PRJ-1"],
    ],
    // project was skipped by the card: it did not run
    record_as_filters: {
      customer: [["party", "=", "Jaipur Timber Works"]],
      supplier: null,
    },
  };
  assert.deepEqual(not_held_filters(run), [["supplier", "=", "Agra Builders"]]);
  assert.deepEqual(not_held_filters({}), []);
});

test("a document's status reads in words", () => {
  assert.deepEqual(
    describe_filters([["docstatus", "=", 1]], {
      label_of: () => "Document Status",
    }),
    ["Document Status is Submitted"]
  );
  assert.deepEqual(
    describe_filters([["docstatus", "in", [0, 1]]], {
      label_of: () => "Document Status",
    }),
    ["Document Status is Draft, Submitted"]
  );
});

const CUSTOMER = {
  label: "Customer",
  fieldname: "customer",
  fieldtype: "Link",
  options: "Customer",
  match: "record",
};
const TERRITORY = { label: "Territory", fieldname: "territory" };

test("a card says what the bar did not reach, each with its reason", () => {
  const notes = skip_notes({
    skipped: [
      { interval: "week", reason: "no_interval" },
      {
        metric: "paid",
        filter: ["customer", "=", "Agra Builders"],
        doctype: "Purchase Invoice",
        reason: "record",
      },
      { metric: "paid", filter: ["territory", "=", "North India"] },
    ],
    values: { customer: "Agra Builders", territory: "North India" },
    filters: [CUSTOMER, TERRITORY],
    interval: "week",
    title: "Outstanding by age",
  });
  assert.deepEqual(
    notes.map((n) => n.short),
    ["not by week", "every customer", "every territory"]
  );
  assert.match(notes[0].why, /Outstanding by age is a breakdown/);
  assert.match(
    notes[1].why,
    /Purchase Invoice is not set up for the Customer filter/
  );
});

test("a card on a Dataset with no column for the record says so, naming the Dataset", () => {
  const notes = skip_notes({
    skipped: [
      {
        metric: "billed",
        filter: ["customer", "=", "Agra Builders"],
        dataset: "Subscription Bills",
        reason: "record",
      },
    ],
    values: { customer: "Agra Builders" },
    filters: [CUSTOMER],
  });
  assert.deepEqual(
    notes.map((n) => n.short),
    ["every customer"]
  );
  assert.equal(
    notes[0].why,
    "Subscription Bills has no column that links to a Customer, so the Customer filter does not reach it."
  );
});

test("a number or a list does not say it is not by week", () => {
  const skipped = [{ interval: "week", reason: "number" }];
  assert.deepEqual(
    skip_notes({ skipped, interval: "week", series: false }),
    []
  );
  assert.equal(skip_notes({ skipped, interval: "week" }).length, 1);
});

test("a filter with no value, or one said already, is not said again", () => {
  const notes = skip_notes({
    skipped: [
      { filter: ["customer", "=", "x"], reason: "record", doctype: "X" },
    ],
    values: {},
    filters: [CUSTOMER],
  });
  assert.deepEqual(notes, []);
  const twice = skip_notes({
    skipped: [
      {
        metric: "a",
        filter: ["customer", "=", "x"],
        reason: "record",
        doctype: "X",
      },
      {
        metric: "b",
        filter: ["customer", "=", "x"],
        reason: "record",
        doctype: "Y",
      },
    ],
    values: { customer: "x" },
    filters: [CUSTOMER],
    left_out: ["customer"],
  });
  assert.equal(twice.length, 1);
});

test("a card says a filter left out by Applies to", () => {
  const notes = skip_notes({
    // the card is not sent the value of a filter that leaves it out
    values: { customer: "x" },
    filters: [CUSTOMER, TERRITORY],
    left_out: ["territory"],
  });
  assert.deepEqual(
    notes.map((n) => [n.short, n.why]),
    [
      [
        "every territory",
        "The Territory filter leaves this card out: see its Where it applies.",
      ],
    ]
  );
});

test("the period leads the subtitle after the description, then what the bar missed (critic 6 #16, #19)", () => {
  const parts = {
    description: "Where our open orders stand",
    period: "This year",
    reached: ["Agra Builders"],
    own: ["Territory is South India"],
    notes: [{ short: "not by week" }],
  };
  assert.equal(
    card_subtitle(parts),
    "Where our open orders stand · This year · not by week · Agra Builders · Territory is South India"
  );
  // a stored show_period of false is read as on (S7)
  assert.equal(
    card_subtitle({ ...parts, show_period: false }),
    "Where our open orders stand · This year · not by week · Agra Builders · Territory is South India"
  );
  assert.equal(
    card_subtitle({ ...parts, description: "" }),
    "This year · not by week · Agra Builders · Territory is South India"
  );
  assert.equal(card_subtitle({ period: "Last 12 months" }), "Last 12 months");
  assert.equal(card_subtitle({ description: "  ", period: "" }), "");
});

test("a card's one condition on a date is its period (critic 6 #16)", () => {
  assert.deepEqual(
    own_period_filter([
      ["company", "=", "Kaveri Traders"],
      ["creation", "between", ["2020-06-08", "2020-07-08"]],
    ]),
    { index: 1, range: { from: "2020-06-08", to: "2020-07-08" } }
  );
  assert.deepEqual(
    own_period_filter([["creation", "Timespan", "last month"]]),
    {
      index: 0,
      range: { words: "Last month" },
    }
  );
  // none, two, or one the period list cannot say: said as a condition
  assert.equal(own_period_filter([["company", "=", "A"]]), null);
  assert.equal(
    own_period_filter([
      ["creation", "timespan", "last month"],
      ["posting_date", ">", "2020-01-01"],
    ]),
    null
  );
  assert.equal(own_period_filter([["creation", ">", "2020-01-01"]]), null);
});

test("a number over time names its figure's period, and none before its figures are read", () => {
  const range = "Last 12 months";
  // answered: its last month, never the range
  assert.equal(
    card_period({ figure: "Nov 2026", range, of_last: true }),
    "Nov 2026"
  );
  // refused for adding ₹ and $, or loading: no period, since the figure will not be of the range
  assert.equal(card_period({ range, of_last: true, read: false }), "");
  // read and empty: nothing in the range
  assert.equal(card_period({ range, of_last: true, read: true }), range);
  // a number of its whole range, or a chart: the range, refused or not
  assert.equal(card_period({ range, read: false }), range);
  assert.equal(card_period({ range }), range);
});

test("a number that reads its last month under the bar's period says it is not the bar's", () => {
  const at = {
    period: "Last 30 days",
    figure: "Nov 2026 (to date)",
    bucket: "2026-11-01",
    covers: { from: "2026-10-31", to: "2026-11-30" },
    grain: "month",
    title: "Average Invoice Value",
  };
  assert.deepEqual(period_note(at), {
    key: "(period)",
    short: "not last 30 days",
    why: "Average Invoice Value reads by month: it shows Nov 2026 (to date), the last month of the dashboard's period.",
  });
  // its month holds all the bar's days ("Today", "This month"): nothing to say
  assert.equal(period_note({ ...at, covers: { from: "2026-11-30" } }), null);
  assert.equal(period_note({ ...at, covers: { from: "2026-11-01" } }), null);
  // no bar period: the card's own period is its subtitle's
  assert.equal(period_note({ ...at, period: "" }), null);
});

test("critic 4 F-20, F-22: a subtitle says a number and a day as the panel does", () => {
  const formats = {
    fmt: (n) => Number(n).toLocaleString("en-IN"),
    day: (d) => d.split("-").reverse().join("-"),
  };
  const label_of = (f) =>
    ({ grand_total: "Grand Total", creation: "Created On", year: "Year" }[f]);
  assert.deepEqual(
    describe_filters(
      [
        ["grand_total", ">", 300000],
        ["creation", "between", ["2020-06-08", "2020-07-08"]],
        ["year", "=", "2026"],
      ],
      { label_of, ...formats }
    ),
    [
      "Grand Total more than 3,00,000",
      "Created On 08-06-2020 to 08-07-2020",
      "Year is 2026",
    ]
  );
});

test("critic 4 F-23: Any time is not said beside a filter of its own on a date", () => {
  assert.equal(has_day_filter([["creation", "timespan", "last month"]]), true);
  assert.equal(
    has_day_filter([
      { any: [["creation", "between", ["2020-06-08", "2020-07-08"]]] },
    ]),
    true
  );
  assert.equal(has_day_filter([["status", "=", "Paid"]]), false);
  const own = ["Created On Last month"];
  assert.equal(
    card_subtitle({ period: "Any time", own }),
    "Any time · Created On Last month"
  );
  assert.equal(
    card_subtitle({ period: "Any time", own, any_time_beside_a_day: true }),
    "Created On Last month"
  );
});

test("the bar's value that the card's own filter implies is said once (critic 4 #11)", () => {
  const own = [["company", "in", ["Kaveri Traders"]]];
  assert.equal(implied_by_own("company", ["Kaveri Traders"], own), true);
  assert.equal(
    implied_by_own("company", ["Kaveri Traders", "Harbor Supply"], own),
    true
  );
  assert.equal(implied_by_own("company", ["Harbor Supply"], own), false);
  assert.equal(implied_by_own("territory", ["North India"], own), false);
  // critic 5 #12: on a tree the bar's value runs as "or under it"; the card's own "or under it" on
  // the same company is then said once, and only then
  const under = [["company", "descendants of (inclusive)", "Kaveri Traders"]];
  assert.equal(
    implied_by_own(
      "company",
      ["Kaveri Traders"],
      under,
      {},
      "descendants of (inclusive)"
    ),
    true
  );
  assert.equal(
    implied_by_own("company", ["Kaveri Traders"], under, {}, "="),
    false
  );
  // a filter on a record the server found implied: none carried
  assert.equal(
    implied_by_own("company", ["Kaveri"], [], { company: [] }),
    true
  );
  assert.equal(
    implied_by_own("company", ["Kaveri"], [], {
      company: [["company", "=", "Kaveri"]],
    }),
    false
  );
});

test("critic 5 A-4: a Check reads Yes, and a card's conditions join with and, as the panel joins them", () => {
  const field_of = (f) =>
    ({ is_return: { fieldname: "is_return", fieldtype: "Check" } }[f]);
  const own = describe_filters(
    [
      ["is_return", "=", 1],
      ["status", "in", ["Unpaid", "Overdue"]],
      ["grand_total", ">", 300000],
    ],
    {
      field_of,
      label_of: (f) =>
        ({
          is_return: "Is Return",
          status: "Status",
          grand_total: "Grand Total",
        }[f]),
      fmt: (n) => Number(n).toLocaleString("en-IN"),
    }
  );
  assert.deepEqual(own, [
    "Is Return is Yes",
    "Status is Unpaid, Overdue",
    "Grand Total more than 3,00,000",
  ]);
  assert.equal(
    card_subtitle({ period: "This year", own }),
    "This year · Is Return is Yes and Status is Unpaid, Overdue and Grand Total more than 3,00,000"
  );
});

// Every card kind under every setting of the bar: what the server skips for it, then what the card
// says (its subtitle and its empty state), as dashboard_card.vue puts them together. A card that
// throws here is blank on the dashboard (critic 6 #1).
const KINDS = {
  number: { series: false, own_interval: "month", skips: "number" },
  trend: { series: true, own_interval: "month" },
  breakdown: { series: true, own_interval: null, skips: "no_interval" },
  table: { series: true, own_interval: null, skips: "no_interval" },
  list: { series: false, own_interval: null, skips: "list" },
};
const INTERVALS = [null, "hour", "day", "week", "month", "quarter", "year"];
const BARS = {
  none: { values: {}, skipped: [], left_out: [] },
  reached: { values: { company: "Kaveri Traders" }, skipped: [], left_out: [] },
  two_values: {
    values: { territory: ["North India", "West India"] },
    skipped: [],
    left_out: [],
  },
  no_field: {
    values: { company: "Kaveri Traders" },
    skipped: [{ filter: ["company", "=", "Kaveri Traders"] }],
    left_out: [],
  },
  record: {
    values: { territory: "United States" },
    skipped: [
      {
        filter: ["territory", "=", "United States"],
        reason: "record",
        doctype: "Item",
      },
    ],
    left_out: [],
  },
  left_out: { values: {}, skipped: [], left_out: ["company"] },
};
const BAR_FILTERS = [
  company,
  { fieldname: "territory", label: "Territory", options: "Territory" },
];
const PERIODS = [null, "Last 3 months"];

// the interval the server skips for a kind, and why (engine.request_interval, api's list)
function server_skips(kind, interval) {
  if (!interval || interval === kind.own_interval) return [];
  if (kind.skips) return [{ interval, reason: kind.skips }];
  if (interval === "hour") return [{ interval, reason: "days" }];
  return [];
}

test("every card kind says what the bar reached and what it did not, under every setting", () => {
  let cases = 0;
  for (const [kind_name, kind] of Object.entries(KINDS))
    for (const interval of INTERVALS)
      for (const [bar_name, bar] of Object.entries(BARS))
        for (const period of PERIODS) {
          const at = `${kind_name}, by ${interval}, ${bar_name}, ${period}`;
          const skipped = [...bar.skipped, ...server_skips(kind, interval)];
          const notes = skip_notes({
            skipped,
            values: bar.values,
            filters: BAR_FILTERS,
            left_out: bar.left_out,
            interval,
            series: kind.series,
            title: "Net Sales",
          });
          const missed = new Set(notes.map((n) => n.key));
          const reached = Object.entries(bar.values).filter(
            ([k]) => !missed.has(k)
          );
          const words = reached_words({
            values: reached.map(([, v]) => [v].flat().join(", ")),
            interval,
            own_interval: kind.own_interval,
            series: kind.series,
            notes,
          });
          const subtitle = card_subtitle({
            period: period || "This year",
            reached: words,
            own: [],
            notes,
          });
          const empty = empty_words({
            many: "Sales Invoices",
            title: "Net Sales",
            period: period || "",
            period_reaches: Boolean(period),
            reached: reached.map(([k, v]) => [k, k, `${k} ${v}`]),
          });
          for (const text of [
            subtitle,
            empty.message,
            ...notes.map((n) => n.why),
          ]) {
            assert.equal(typeof text, "string", at);
            assert.doesNotMatch(text, /undefined|null|\{\d\}/, at);
          }
          assert.ok(empty.message, at);
          // Show by is said once on a card that draws a series, and never on a number or a list
          const said_by = /(^| · )By /.test(subtitle);
          const said_not_by = /(^|· )[Nn]ot by /.test(subtitle);
          const by_taken =
            kind.series && interval && interval !== kind.own_interval;
          const not_taken = by_taken && skipped.some((s) => s.interval);
          assert.equal(
            said_by,
            Boolean(by_taken && !not_taken),
            `${at}: ${subtitle}`
          );
          assert.equal(said_not_by, Boolean(not_taken), `${at}: ${subtitle}`);
          // a value the card did not take reads "every …"; one it took is named
          for (const n of notes.filter((n) => !n.key.startsWith("(")))
            assert.match(subtitle, new RegExp(`every ${n.key}`, "i"), at);
          for (const [, v] of reached)
            assert.ok(subtitle.includes([v].flat().join(", ")), at);
          cases++;
        }
  assert.equal(cases, 5 * 7 * 6 * 2);
});

test("the bar's Show by leads what reached a card that draws a series", () => {
  assert.deepEqual(
    reached_words({
      values: ["Kaveri Traders"],
      interval: "week",
      own_interval: "month",
    }),
    ["By week", "Kaveri Traders"]
  );
  // its own interval, a number or list, or one the card did not take ("not by week"): not said
  assert.deepEqual(
    reached_words({ values: [], interval: "month", own_interval: "month" }),
    []
  );
  assert.deepEqual(reached_words({ interval: "week", series: false }), []);
  assert.deepEqual(
    reached_words({
      interval: "week",
      notes: [{ key: "(interval)", short: "not by week" }],
    }),
    []
  );
});

test("a filter that reached some of a card's values names the others, after the value it reached (critic 8 FH1)", () => {
  const skipped = [
    {
      metric: "purchases",
      filter: ["customer", "=", "Jaipur Timber Works"],
      doctype: "Purchase Invoice",
      reason: "record",
    },
  ];
  const metrics = [
    { name: "purchases", label: "Purchases" },
    { name: "net_sales", label: "Net Sales" },
  ];
  const values = { customer: "Jaipur Timber Works" };
  const notes = skip_notes({ skipped, values, filters: [CUSTOMER], metrics });
  assert.deepEqual(
    notes.map((n) => [n.short, Boolean(n.part)]),
    [["Purchases: every customer", true]]
  );
  assert.match(
    notes[0].why,
    /Purchase Invoice is not set up for the Customer filter/
  );
  assert.equal(
    card_subtitle({
      period: "Last 12 months",
      reached: ["Jaipur Timber Works"],
      notes,
    }),
    "Last 12 months · Jaipur Timber Works · Purchases: every customer"
  );
  // every value missed: the card says it as before
  const all = skip_notes({
    skipped: [...skipped, { ...skipped[0], metric: "net_sales" }],
    values,
    filters: [CUSTOMER],
    metrics,
  });
  assert.deepEqual(
    all.map((n) => [n.short, Boolean(n.part)]),
    [["every customer", false]]
  );
});

test("a date filter a balance does not take says why: it reads every row up to each period's end", () => {
  const notes = skip_notes({
    skipped: [
      {
        metric: "stock",
        filter: ["posting_date", ">=", "2026-11-01"],
        reason: "balance",
      },
    ],
    values: { posting_date: "2026-11-01" },
    filters: [{ label: "Posting Date", fieldname: "posting_date" }],
    title: "Stock in hand",
  });
  assert.equal(notes.length, 1);
  assert.equal(
    notes[0].why,
    "A number read at each period's end counts every row up to it, so its date is not filtered: pick the period instead"
  );
});

test("a condition a chart holds twice is said once in its caption (ticket 219)", () => {
  const thirty = ["signed_up", "<=", "30 days ago"];
  const said = describe_filters([["is_trial", "=", 1], thirty, thirty], {
    label_of: (f) => ({ signed_up: "Signed Up", is_trial: "Is Trial" }[f] || f),
  });
  assert.equal(said.length, 2);
  assert.equal(joined_conditions([...said, said[1]]), said.join(" and "));
});

test("a bar filter a value of another source did not reach names the value and whose column it is (ticket 239)", () => {
  const notes = skip_notes({
    skipped: [
      {
        metric: "sales",
        filter: ["status", "=", "Open"],
        reason: "other_source",
        label: "Status",
        of: "Tickets (Desk)",
      },
    ],
    values: { status: "Open" },
    filters: [{ fieldname: "status", label: "Status" }],
    metrics: [
      { name: "tickets", label: "Tickets" },
      { name: "sales", label: "Net Sales" },
    ],
  });
  assert.deepEqual(
    notes.map((n) => [n.short, n.why]),
    [
      [
        "Net Sales: every status",
        "Net Sales is not filtered by Status: only Tickets (Desk) has it.",
      ],
    ]
  );
});
