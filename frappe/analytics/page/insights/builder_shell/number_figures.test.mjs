import { test } from "node:test";
import assert from "node:assert/strict";

import {
  figure_text,
  has_values,
  number_figures,
  period_of_spec,
} from "./number_figures.js";

// a figure as a card says it: the value's name over its figures, then what tells them apart
const said = (f) => [f.group, f.label].filter(Boolean).join(" · ");

const amount = {
  name: "net",
  kind: "metric",
  fieldtype: "Currency",
  currency_field: "currency",
};
const month = { name: "month", kind: "time", interval: "month" };
const currency = { name: "currency", kind: "group", currency_group: true };

test("two currencies are two figures, never one sum, each in its own sign, and have no change (critic 4 #14, S10)", () => {
  const out = number_figures(
    [month, currency, amount],
    [
      ["2026-10-01", "INR", 100],
      ["2026-11-01", "INR", 300],
      ["2026-11-01", "USD", 5],
    ]
  );
  // each figure's point is the group that keeps it apart: its rows are its own (ticket 200)
  assert.deepEqual(out.figures, [
    {
      value: 300,
      currency: "INR",
      type: "currency",
      point: { currency: "INR" },
    },
    { value: 5, currency: "USD", type: "currency", point: { currency: "USD" } },
  ]);
  assert.equal(out.delta, null);
  assert.equal(out.period, "Nov 2026");
});

test("a figure kept apart by its record opens that record's rows, one figure the whole card's (ticket 200)", () => {
  const company = { name: "company", kind: "group", currency_group: true };
  const by_company = {
    ...amount,
    currency_field: null,
    currency_by: {
      field: "company",
      currencies: { "Kaveri Traders": "INR", "Harbor Supply": "USD" },
    },
  };
  const out = number_figures(
    [company, by_company],
    [
      ["Harbor Supply", 5],
      ["Kaveri Traders", 300],
    ]
  );
  assert.deepEqual(
    out.figures.map((f) => f.point),
    [{ company: "Kaveri Traders" }, { company: "Harbor Supply" }]
  );
  const one = number_figures([currency, amount], [["INR", 300]]);
  assert.equal(one.figures[0].point, undefined);
});

test("kept apart by currency, an empty currency beside an amount is left out (S10)", () => {
  const out = number_figures(
    [currency, amount],
    [
      ["INR", 37801108],
      ["USD", 0],
    ]
  );
  assert.deepEqual(out.figures, [
    { value: 37801108, currency: "INR", type: "currency" },
  ]);
  // nothing in any currency stays the card's one empty state
  assert.deepEqual(
    number_figures(
      [currency, amount],
      [
        ["INR", 0],
        ["USD", 0],
      ]
    ).figures,
    []
  );
});

test("two currencies written with one sign keep their codes (S10)", () => {
  const out = number_figures(
    [currency, amount],
    [
      ["AUD", 7],
      ["USD", 5],
    ]
  );
  assert.deepEqual(
    out.figures.map((f) => f.label),
    ["AUD", "USD"]
  );
});

test("one figure over time reads its last period and its change against the one before", () => {
  const out = number_figures(
    [
      month,
      {
        ...amount,
        currency_field: null,
        currency: "INR",
        good_direction: "higher",
      },
    ],
    [
      ["2026-11-01", 150],
      ["2026-10-01", 100],
    ]
  );
  assert.deepEqual(out.figures, [
    { value: 150, currency: "INR", type: "currency" },
  ]);
  assert.equal(out.delta.value, 50);
  assert.equal(out.delta.tone, "good");
  assert.equal(out.delta.caption, "vs Oct 2026");
});

test("a month to date is compared with the same days of the month before", () => {
  const out = number_figures(
    [month, { name: "n", kind: "metric" }],
    [
      ["2026-10-01", 10],
      ["2026-11-01", 6],
    ],
    {
      partial: {
        last: {
          period: "2026-11-01",
          previous: { from: "2026-10-01", to: "2026-10-29", values: { n: 4 } },
        },
      },
    }
  );
  assert.equal(out.period, "Nov 2026 (to date)");
  assert.equal(out.delta.value, 50);
  assert.equal(out.delta.tone, "neutral");
  assert.match(out.delta.caption, /^vs 1–29 Oct$/);
});

test("no time: the sum of the rows; no rows: no figure", () => {
  const count = { name: "n", kind: "metric" };
  assert.deepEqual(number_figures([count], [[3]]).figures, [
    { value: 3, currency: null, type: "number" },
  ]);
  assert.deepEqual(number_figures([count], []).figures, []);
  assert.deepEqual(number_figures([count], [[null]]).figures, []);
});

test("a sum of nothing is no figure, so the card says No data; a count of 0 is 0 (T3)", () => {
  const count = {
    name: "n",
    kind: "metric",
    fieldtype: "Int",
    aggregate: "count",
  };
  assert.deepEqual(number_figures([count], [[0]]).figures, [
    { value: 0, currency: null, type: "count" },
  ]);
  assert.deepEqual(
    number_figures([{ ...amount, aggregate: "sum" }, currency], [[0, "INR"]])
      .figures,
    []
  );
  assert.equal(number_figures([count], [[3]]).figures[0].value, 3);
});

test("no change between figures of two currencies", () => {
  const out = number_figures(
    [month, currency, amount],
    [
      ["2026-10-01", "EUR", 800],
      ["2026-11-01", "USD", 1000],
    ]
  );
  assert.equal(out.figures.length, 1);
  assert.equal(out.delta, null);
});

test("an amount grouped by the record that says its currency is a figure in each one's currency", () => {
  const company = { name: "company", kind: "group", currency_group: true };
  const by_company = {
    ...amount,
    currency_field: null,
    currency_by: {
      field: "company",
      currencies: { "Kaveri Traders": "INR", "Harbor Supply": "USD" },
    },
  };
  const out = number_figures(
    [company, by_company],
    [
      ["Harbor Supply", 5],
      ["Kaveri Traders", 300],
    ]
  );
  assert.deepEqual(
    out.figures.map((f) => [f.value, f.currency, f.label]),
    [
      [300, "INR", "Kaveri Traders"],
      [5, "USD", "Harbor Supply"],
    ]
  );
  // two companies of one currency are a figure each: an average of each is not added
  const two = number_figures(
    [
      company,
      {
        ...by_company,
        aggregate: "avg",
        currency_by: { field: "company", currencies: { A: "INR", B: "INR" } },
      },
    ],
    [
      ["A", 10],
      ["B", 20],
    ]
  );
  assert.deepEqual(
    two.figures.map((f) => [f.value, f.label]),
    [
      [10, "A"],
      [20, "B"],
    ]
  );
  assert.equal(two.delta, null);
});

test("several values are one card's figures, each by its name, with no one change", () => {
  const out = number_figures(
    [
      { name: "biggest", label: "Biggest", kind: "metric", aggregate: "max" },
      { name: "smallest", label: "Smallest", kind: "metric", aggregate: "min" },
    ],
    [[900, 12]]
  );
  assert.deepEqual(out.figures, [
    { value: 900, currency: null, type: "number", group: "Biggest" },
    { value: 12, currency: null, type: "number", group: "Smallest" },
  ]);
  assert.equal(out.delta, null);
});

test("a value with nothing beside one that has a figure is said, not left out", () => {
  const out = number_figures(
    [
      {
        name: "n",
        label: "Invoices",
        kind: "metric",
        aggregate: "count",
        fieldtype: "Int",
      },
      { name: "avg", label: "Average", kind: "metric", aggregate: "avg" },
    ],
    [[0, 0]]
  );
  assert.deepEqual(
    out.figures.map((f) => [said(f), f.value]),
    [
      ["Invoices", 0],
      ["Average", null],
    ]
  );
});

test("an amount in two currencies beside a count: each currency is a figure of its value", () => {
  const out = number_figures(
    [
      currency,
      amount,
      {
        name: "n",
        label: "Invoices",
        kind: "metric",
        aggregate: "count",
        fieldtype: "Int",
      },
    ],
    [
      ["INR", 300, 3],
      ["USD", 5, 4],
    ]
  );
  assert.deepEqual(
    out.figures.map((f) => [said(f), f.value, f.currency]),
    [
      ["net", 300, "INR"],
      ["net", 5, "USD"],
      ["Invoices", 7, null],
    ]
  );
});

test("a change from nothing is said in the value's unit, never a percent of zero", () => {
  const out = number_figures(
    [
      month,
      { name: "n", kind: "metric", aggregate: "count", fieldtype: "Int" },
    ],
    [["2026-11-01", 86]],
    {
      partial: {
        last: {
          period: "2026-11-01",
          from: "2026-11-01",
          to: "2026-11-29",
          previous: { from: "2026-10-01", to: "2026-10-29", values: { n: 0 } },
        },
      },
    }
  );
  assert.equal(out.delta.value, 86);
  assert.equal(out.delta.unit, "");
  assert.deepEqual(out.delta.figure, { currency: null, type: "count" });
  assert.equal(out.delta.caption, "vs 1–29 Oct");
});

test("a period before with no rows, inside what was read, is nothing: its count's change is said", () => {
  const count = {
    name: "n",
    kind: "metric",
    aggregate: "count",
    fieldtype: "Int",
  };
  const out = number_figures([month, count], [["2026-11-01", 86]]);
  assert.equal(out.delta.value, 86);
  assert.equal(out.delta.unit, "");
  assert.equal(out.delta.caption, "vs Oct 2026");
  // a range that starts this month did not read the month before: nothing is said
  const ranged = number_figures([month, count], [["2026-11-01", 86]], {
    covers: { from: "2026-11-01", to: "2026-11-30" },
  });
  assert.equal(ranged.delta, null);
  // an average of nothing is not 0
  const avg = number_figures(
    [month, { name: "a", kind: "metric", aggregate: "avg" }],
    [["2026-11-01", 12]]
  );
  assert.equal(avg.delta, null);
});

test("a count of 0, a sum of no rows and empty periods are no rows", () => {
  const count = { name: "count", kind: "metric" };
  assert.equal(has_values([count], [[0]]), false);
  assert.equal(has_values([count], [[null]]), false);
  assert.equal(
    has_values(
      [month, count],
      [
        ["2026-10-01", 0],
        ["2026-11-01", 0],
      ]
    ),
    false
  );
  assert.equal(
    has_values(
      [month, count],
      [
        ["2026-10-01", 0],
        ["2026-11-01", 3],
      ]
    ),
    true
  );
  assert.equal(has_values([count], [{ count: 5 }]), true);
  // a list has no values: its rows are what it shows
  assert.equal(has_values([{ name: "customer" }], [["Agra"]]), true);
  assert.equal(has_values([{ name: "customer" }], []), false);
});

test("a metric's Decimals reach every figure, in each currency, as the site writes it (critic 5 #8)", () => {
  const out = number_figures(
    [currency, { ...amount, precision: 0 }],
    [
      ["INR", 366818737.4],
      ["USD", 10835712.45],
    ]
  );
  assert.deepEqual(
    out.figures.map((f) => f.precision),
    [0, 0]
  );
  const formats = {
    number_format: "#,##,###.##",
    currencies: { USD: "#,###.##" },
  };
  assert.deepEqual(
    out.figures.map((f) => figure_text(f, { formats })),
    ["₹ 36,68,18,737", "$ 10,835,712"]
  );
  // without the site's formats, the browser's, with the same decimals
  assert.equal(
    figure_text({ ...out.figures[1] }, { locale: "en-US" }),
    "$10,835,712"
  );
  // no Decimals: an amount keeps its two
  assert.equal(
    figure_text({ value: 5, currency: "USD", type: "currency" }, { formats }),
    "$ 5.00"
  );
  assert.equal(
    figure_text({ value: 12.345, type: "number", precision: 1 }, { formats }),
    "12.3"
  );
  assert.equal(figure_text({ value: null }), "—");
});

test("a change from nothing is written with the value's Decimals", () => {
  const out = number_figures(
    [
      month,
      {
        ...amount,
        currency_field: null,
        currency: "INR",
        precision: 0,
        aggregate: "sum",
      },
    ],
    [["2026-11-01", 1234.56]]
  );
  assert.deepEqual(out.delta.figure, {
    currency: "INR",
    type: "currency",
    precision: 0,
  });
});

test("a month to date with nothing in it yet is no figure and no change, a count as a sum (critic 5 #13)", () => {
  const partial = {
    last: {
      period: "2026-12-01",
      previous: { from: "2026-11-01", to: "2026-11-01", values: { n: 0 } },
    },
  };
  for (const metric of [
    { name: "n", kind: "metric", fieldtype: "Int", aggregate: "count" },
    { name: "n", kind: "metric", aggregate: "sum" },
  ]) {
    const out = number_figures(
      [month, metric],
      [
        ["2026-11-01", 6],
        ["2026-12-01", 0],
      ],
      { partial }
    );
    assert.deepEqual(out.figures, []);
    assert.equal(out.delta, null);
    assert.equal(out.nothing_yet, "Dec 2026");
    assert.equal(out.period, "Dec 2026 (to date)");
  }
  // a month to date with something in it is a figure
  const some = number_figures(
    [
      month,
      { name: "n", kind: "metric", fieldtype: "Int", aggregate: "count" },
    ],
    [
      ["2026-11-01", 6],
      ["2026-12-01", 2],
    ],
    { partial }
  );
  assert.equal(some.nothing_yet, "");
  assert.equal(some.figures[0].value, 2);
});

test("a number over time with no row at all names the period it read, not 'yet' (critic 6 #3)", () => {
  const company = { name: "company", kind: "group", currency_group: true };
  const avg = {
    name: "v",
    kind: "metric",
    aggregate: "avg",
    currency_by: { field: "company", currencies: {} },
  };
  const partial = {
    last: { period: "2026-12-01", from: "2026-12-01", to: "2026-12-01" },
  };
  const out = number_figures([month, company, avg], [], { partial });
  assert.equal(out.period, "Dec 2026 (to date)");
  assert.deepEqual(out.figures, []);
  // no row is the empty state's own cause (the bar's filter), never "nothing yet this month"
  assert.equal(out.nothing_yet, "");
  // with no period read, none is named
  assert.equal(number_figures([month, company, avg], []).period, "");
});

test("a value beside amounts kept apart by currency is a figure in each, never their sum (critic 5 C-1)", () => {
  // Net Sales one number per currency, and a formula over it the engine gives a row per currency
  const half = {
    name: "half",
    kind: "metric",
    fieldtype: "Float",
    format: "Number",
  };
  const out = number_figures(
    [currency, amount, half],
    [
      ["INR", 366818737.4, 183409368.7],
      ["USD", 10835712.45, 5417856.23],
    ]
  );
  assert.deepEqual(
    out.figures.map((f) => [said(f), f.value, f.currency]),
    [
      ["net", 366818737.4, "INR"],
      ["net", 10835712.45, "USD"],
      ["half · INR", 183409368.7, null],
      ["half · USD", 5417856.23, null],
    ]
  );
  // by the record that says the currency: a figure for each company
  const company = { name: "company", kind: "group", currency_group: true };
  const alone = number_figures(
    [company, half],
    [
      ["Kaveri Traders", 2],
      ["Harbor Supply", 3],
    ]
  );
  assert.deepEqual(
    alone.figures.map((f) => [f.label, f.value]),
    [
      ["Harbor Supply", 3],
      ["Kaveri Traders", 2],
    ]
  );
});

test("over a plain grouping, a count or a sum adds up and says so; any other value is refused", () => {
  const status = { name: "status", label: "Status", kind: "group" };
  const rows = [
    ["Paid", 4],
    ["Unpaid", 6],
  ];
  const count = {
    name: "count",
    label: "Count",
    kind: "metric",
    aggregate: "count",
  };
  const added = number_figures([status, count], rows);
  assert.deepEqual(
    added.figures.map((f) => f.value),
    [10]
  );
  assert.deepEqual(added.notes, [
    "A number adds up every group: Status not shown.",
  ]);
  // an average of each status added up is no average
  const avg = {
    name: "avg",
    label: "Average Days",
    kind: "metric",
    aggregate: "avg",
  };
  const refused = number_figures([status, avg], rows);
  assert.deepEqual(refused.figures, []);
  assert.equal(
    refused.refused,
    "A number cannot add up Average Days over every Status: show it as a table, or take Status out of Group By"
  );
  // a group that keeps currencies apart is shown, a figure each: nothing refused or left out
  const company = {
    name: "company",
    label: "Company",
    kind: "group",
    currency_group: true,
  };
  const kept = number_figures(
    [company, avg],
    [
      ["A", 4],
      ["B", 6],
    ]
  );
  assert.equal(kept.refused, undefined);
  assert.deepEqual(kept.notes, []);
  assert.equal(kept.figures.length, 2);
});

test("a sum of 0 the engine read from records is an answer, not no rows (T3, ticket 149)", () => {
  const net = { name: "net", kind: "metric", aggregate: "sum" };
  // every payment nets to 0: the engine says it read them
  assert.equal(has_values([{ ...net, read_rows: true }], [[0]]), true);
  // the same 0 over no record is nothing
  assert.equal(has_values([net], [[0]]), false);
  // a value not set is nothing, read or not
  assert.equal(has_values([{ ...net, read_rows: true }], [[null]]), false);
});

test("a value read without the groups that keep other values' currencies apart is one figure, named once (critic 6 #15)", () => {
  const company = {
    name: "company.default_currency",
    kind: "group",
    currency_group: true,
  };
  const party = {
    name: "party_account_currency",
    kind: "group",
    currency_group: true,
  };
  const net = {
    name: "ns",
    label: "Net Sales",
    kind: "metric",
    aggregate: "sum",
    format: "Currency",
    currency_field: "company.default_currency",
  };
  const billed = {
    name: "cb",
    label: "Customers Billed",
    kind: "metric",
    aggregate: "count_distinct",
    fieldtype: "Int",
    read_without: ["company.default_currency", "party_account_currency"],
  };
  const out = number_figures(
    [company, party, net, billed],
    [
      ["INR", "INR", 366735737.4, 83],
      ["INR", "USD", 83000, 83],
      ["USD", "USD", 10835712.45, 83],
    ]
  );
  assert.deepEqual(
    out.figures.map((f) => [f.group, f.label ?? null, f.value]),
    [
      ["Net Sales", null, 366818737.4],
      ["Net Sales", null, 10835712.45],
      ["Customers Billed", null, 83],
    ]
  );
});

test("a sum of 0 over real rows is the figure 0, alone or beside a count, never no figure or '—' (critic 7 #1)", () => {
  const advance = {
    name: "advance",
    kind: "metric",
    aggregate: "sum",
    fieldtype: "Float",
  };
  const rows_count = {
    name: "n",
    kind: "metric",
    aggregate: "count",
    fieldtype: "Int",
  };
  const alone = number_figures([{ ...advance, read_rows: true }], [[0]]);
  assert.deepEqual(
    alone.figures.map((f) => f.value),
    [0]
  );
  const beside = number_figures(
    [{ ...advance, read_rows: true }, rows_count],
    [[0, 327]]
  );
  assert.deepEqual(
    beside.figures.map((f) => [f.group, f.value]),
    [
      ["advance", 0],
      ["n", 327],
    ]
  );
  // a sum of no rows is still no figure
  assert.deepEqual(number_figures([advance], [[0]]).figures, []);
});

test("the period a Number reads, from its spec alone, as its result says it (grammar U10, ticket 162's #12)", () => {
  const today = new Date(2026, 11, 1);
  const at = (time, first_day) => period_of_spec(time, { today, first_day });
  assert.equal(
    at({ interval: "month", range: { last: 1, unit: "year" } }),
    "Dec 2026 (to date)"
  );
  assert.equal(at({ interval: "month" }), "Dec 2026 (to date)");
  // the site's day, as dates.js `today` gives it, not the browser's clock
  assert.equal(
    period_of_spec({ interval: "month" }, { today: "2027-01-01" }),
    "Jan 2027 (to date)"
  );
  assert.equal(
    at({ interval: "quarter", range: { calendar: "current", unit: "year" } }),
    "Q4 2026 (to date)"
  );
  assert.equal(
    at({ interval: "month", range: { calendar: "previous", unit: "year" } }),
    "Dec 2025"
  );
  assert.equal(
    at({ interval: "month", range: { from: "2026-01-01", to: "2026-03-15" } }),
    "Mar 2026 (to date)"
  );
  assert.equal(
    at({ interval: "month", range: { from: "2026-01-01", to: "2026-03-31" } }),
    "Mar 2026"
  );
  assert.equal(at({ interval: "day" }), "Dec 1, 2026");
  // a week starts on the site's first day: Sunday 29 Nov, or Monday 30 Nov
  assert.match(at({ interval: "week" }), /Nov 29, 2026 \(to date\)/);
  assert.match(at({ interval: "week" }, "Monday"), /Nov 30, 2026 \(to date\)/);
  // what the spec alone cannot tell: no interval, a range not begun, a fiscal year
  assert.equal(at({ range: { last: 1, unit: "year" } }), "");
  assert.equal(at({ interval: "month", range: { from: "2027-01-01" } }), "");
  assert.equal(
    at({
      interval: "month",
      range: { calendar: "current", unit: "fiscal_year" },
    }),
    ""
  );
});

test("a period to date of one day is compared with one day, said once (critic 8 FH4)", () => {
  const out = number_figures(
    [
      month,
      { name: "n", kind: "metric", aggregate: "count", fieldtype: "Int" },
    ],
    [["2026-12-01", 3]],
    {
      partial: {
        last: {
          period: "2026-12-01",
          from: "2026-12-01",
          to: "2026-12-01",
          previous: { from: "2026-11-01", to: "2026-11-01", values: { n: 0 } },
        },
      },
    }
  );
  assert.equal(out.delta.caption, "vs 1 Nov");
});

test("several values over time: each value's change against the one period before, said once (choice 21 A)", () => {
  const week = { name: "week", kind: "time", interval: "week" };
  const out = number_figures(
    [
      week,
      {
        name: "count",
        label: "Count",
        kind: "metric",
        aggregate: "count",
        fieldtype: "Int",
      },
      {
        name: "share",
        label: "Paid share",
        kind: "metric",
        format: "Percent",
        good_direction: "higher",
      },
      {
        name: "days",
        label: "Days",
        kind: "metric",
        aggregate: "avg",
        good_direction: "lower",
      },
    ],
    [
      ["2026-11-15", 3, 33.3, 25],
      ["2026-11-22", 3, 100, 20],
    ]
  );
  assert.deepEqual(
    out.figures.map((f) => [
      f.group,
      f.value,
      f.delta && Math.round(f.delta.value * 10) / 10,
      f.delta?.unit,
      f.delta?.tone,
    ]),
    [
      ["Count", 3, 0, "%", "neutral"],
      ["Paid share", 100, 66.7, " pts", "good"],
      ["Days", 20, -20, "%", "good"],
    ]
  );
  assert.ok(out.figures.every((f) => !("caption" in f.delta)));
  assert.equal(out.delta.value, null);
  assert.match(out.delta.caption, /^vs /);
});

test("several values to date: each compared with the same days before, from the engine's one read", () => {
  const out = number_figures(
    [
      { name: "week", kind: "time", interval: "week" },
      {
        name: "n",
        label: "Invoices",
        kind: "metric",
        aggregate: "count",
        fieldtype: "Int",
      },
      {
        name: "paid",
        label: "Paid",
        kind: "metric",
        aggregate: "count",
        fieldtype: "Int",
      },
    ],
    [["2026-11-29", 4, 2]],
    {
      partial: {
        last: {
          period: "2026-11-29",
          previous: {
            from: "2026-11-22",
            to: "2026-11-24",
            values: { n: 2, paid: 0 },
          },
        },
      },
    }
  );
  assert.deepEqual(
    out.figures.map((f) => [f.group, f.delta.value, f.delta.unit]),
    [
      ["Invoices", 100, "%"],
      ["Paid", 2, ""],
    ]
  );
  assert.equal(out.delta.caption, "vs 22–24 Nov");
});

test("a value of two currencies among several has no change; the others keep theirs (U1)", () => {
  const out = number_figures(
    [
      month,
      currency,
      amount,
      {
        name: "n",
        label: "Invoices",
        kind: "metric",
        aggregate: "count",
        fieldtype: "Int",
      },
    ],
    [
      ["2026-10-01", "INR", 100, 1],
      ["2026-11-01", "INR", 300, 2],
      ["2026-11-01", "USD", 5, 1],
    ]
  );
  assert.ok(
    out.figures.filter((f) => f.group === "net").every((f) => !f.delta)
  );
  assert.equal(out.figures.find((f) => f.group === "Invoices").value, 3);
  assert.equal(
    out.figures.find((f) => f.group === "Invoices").delta.value,
    200
  );
  assert.equal(out.delta.caption, "vs Oct 2026");
});

test("a count of nothing yet beside other values is 0 with its change, not a dash", () => {
  const counted = (name) => ({
    name,
    label: name,
    kind: "metric",
    aggregate: "count",
    fieldtype: "Int",
  });
  const partial = {
    last: {
      period: "2026-12-01",
      previous: {
        from: "2026-11-01",
        to: "2026-11-02",
        values: { Invoices: 10, Paid: 6 },
      },
    },
  };
  const out = number_figures(
    [month, counted("Invoices"), counted("Paid")],
    [
      ["2026-11-01", 135, 21],
      ["2026-12-01", 3, 0],
    ],
    { partial }
  );
  assert.deepEqual(
    out.figures.map((f) => [f.group, f.value, f.delta.value]),
    [
      ["Invoices", 3, -70],
      ["Paid", 0, -100],
    ]
  );
  assert.equal(out.nothing_yet, "");
  const none = number_figures(
    [month, counted("Invoices"), counted("Paid")],
    [
      ["2026-11-01", 135, 21],
      ["2026-12-01", 0, 0],
    ],
    { partial }
  );
  assert.deepEqual(none.figures, []);
  assert.equal(none.nothing_yet, "Dec 2026");
});

test("a card compared with a year before says the same days a year before, with their year", () => {
  const sales = { name: "sales", kind: "metric", aggregate: "sum" };
  const out = number_figures(
    [month, sales],
    [
      ["2026-10-01", 80],
      ["2026-11-01", 120],
    ],
    {
      partial: {
        last: {
          period: "2026-11-01",
          previous: {
            from: "2026-10-01",
            to: "2026-10-29",
            values: { sales: 80 },
          },
        },
      },
      compare: {
        against: "year",
        period: "2025-11-01",
        from: "2025-11-01",
        to: "2025-11-29",
        values: { sales: 100 },
      },
    }
  );
  assert.equal(out.delta.value, 20);
  assert.equal(out.delta.caption, "vs 1–29 Nov 2025");
});

test("with nothing a year before, a card compared with a year before has no change, never the month before", () => {
  const sales = { name: "sales", kind: "metric", aggregate: "sum" };
  const out = number_figures(
    [month, sales],
    [
      ["2026-10-01", 80],
      ["2026-11-01", 120],
    ],
    {
      compare: {
        against: "year",
        period: "2025-11-01",
        from: "2025-11-01",
        to: "2025-11-30",
        values: { sales: null },
      },
    }
  );
  assert.equal(out.delta, null);
});

test("a card with no period, read over a range, has its change against the span just before (C2)", () => {
  const sales = { name: "sales", kind: "metric", aggregate: "sum" };
  const out = number_figures([sales], [[120]], {
    compare: {
      against: "previous",
      period: null,
      from: "2026-10-09",
      to: "2026-11-07",
      values: { sales: 100 },
    },
    locale: "en-GB",
  });
  assert.equal(out.delta.value, 20);
  assert.equal(out.delta.caption, "vs 9 Oct – 7 Nov");
  // nothing before its first row: no change
  const none = number_figures([sales], [[120]], {
    compare: {
      against: "previous",
      from: "2026-10-09",
      to: "2026-11-07",
      values: { sales: null },
    },
  });
  assert.equal(none.delta, null);
  // and no change at all without one
  assert.equal(number_figures([sales], [[120]], {}).delta, null);
});
