import { test } from "node:test";
import assert from "node:assert/strict";

import {
  about_lines,
  period_dates,
  currency_line,
  result_about,
  result_faults,
} from "./about_lines.js";

const not_converted = [
  {
    metric: "net",
    to: "USD",
    not_converted:
      "No rate from INR to USD on or before 03-01-2025 in <b>Rates</b>",
  },
];
const limited_by = [{ doctype: "Company", values: ["K"], count: 1 }];
const left_out = [
  { metric: "net", label: "Net", doctype: "Sales Invoice", rows: 3 },
];

test("only what is wrong now is a fault: a missing rate and rows left out, not a permission (choice 39 A)", () => {
  const faults = result_faults({
    convert: not_converted,
    left_out,
    limited_by,
  });
  assert.deepEqual(
    faults.map((f) => [f.key, f.short]),
    [
      ["convert", "Not all in USD"],
      ["left_out", "3 rows left out"],
    ]
  );
  assert.equal(
    faults[0].text,
    "In each currency: No rate from INR to USD on or before 03-01-2025 in Rates"
  );
  // what the reader's permissions narrow is no fault: it waits behind the ⓘ
  assert.deepEqual(result_faults({ limited_by }), []);
  assert.deepEqual(result_about({ limited_by }), [
    "Shows only what you can read: K",
  ]);
  // a converted result is no fault
  assert.deepEqual(
    result_faults({ convert: [{ metric: "net", to: "USD" }] }),
    []
  );
  assert.deepEqual(result_faults(null), []);
});

test("rows left out that leave nothing are said by the empty result alone, not again as a fault", () => {
  assert.deepEqual(
    result_faults({ left_out, empty: { cause: "left_out", left_out } }),
    []
  );
  assert.equal(
    result_faults({ left_out: [{ ...left_out[0], rows: 1 }] })[0].short,
    "1 row left out"
  );
});

test("a chart's description: what is wrong leads, then its period, filters, Metrics, currency, freshness", () => {
  const lines = about_lines({
    period: "Last 12 months, from 01-01-2026",
    filters: ["Status is Paid", "Status is Paid", ""],
    metrics: [
      ["Net Sales", "Is Return is No"],
      ["Count", ""],
    ],
    currency: currency_line(" · in USD, at each day's rate"),
    read: "rows as of 9:00, refreshed daily",
    notes: ["Shows only what you can read: K"],
    faults: [
      { key: "convert", label: "Rate", text: "in each currency: no rate" },
    ],
  });
  assert.deepEqual(
    lines.map((l) => [l.label, l.words, Boolean(l.wrong)]),
    [
      ["Rate", "In each currency: no rate", true],
      ["Period", "Last 12 months, from 01-01-2026", false],
      ["Filters", "Status is Paid", false],
      ["Metric", "Net Sales: Is Return is No", false],
      ["Currency", "In USD, at each day's rate", false],
      ["Read", "Rows as of 9:00, refreshed daily", false],
      ["Note", "Shows only what you can read: K", false],
    ]
  );
  // nothing to say is no line
  assert.deepEqual(about_lines({}), []);
});

test("a period its name does not date says the days it covers (choice 39 A, ux-review)", () => {
  const covers = { from: "2026-01-01", end: "2026-12-31" };
  assert.equal(
    period_dates("This year", covers),
    "This year: 2026-01-01 to 2026-12-31"
  );
  // a name that says its days already, or no days known: as it is
  assert.equal(
    period_dates("Last 12 months, from 01-12-2025", covers),
    "Last 12 months, from 01-12-2025"
  );
  assert.equal(period_dates("This year", null), "This year");
  assert.equal(period_dates("", covers), "");
});

test("a rolling period says its days as a card's About does, to the last it reads (ticket 231)", () => {
  assert.equal(
    period_dates("Last 12 months", {
      from: "2025-12-01",
      to: "2026-12-08",
      end: null,
    }),
    "Last 12 months: 2025-12-01 to 2026-12-08"
  );
});

// ticket 239: a chart across two sources whose filter on the first Dataset's own column did not
// reach the other's value says so, where the figure shows
const across = {
  columns: [
    { name: "customer_group", kind: "group", label: "Customer Group" },
    { name: "tickets", kind: "metric", label: "Tickets" },
    { name: "sales", kind: "metric", label: "Net Sales" },
  ],
  skipped_filters: [
    {
      metric: "sales",
      filter: ["status", "=", "Open"],
      reason: "other_source",
      label: "Status",
      of: "Tickets (Desk)",
    },
    { metric: "sales", filter: ["region", "=", "N"] },
  ],
};

test("a value of another source a filter did not reach is a fault that names the value, the filter and whose column it is", () => {
  const faults = result_faults(across);
  assert.deepEqual(faults, [
    {
      key: "not_filtered:sales",
      label: "Filter",
      text: "Net Sales is not filtered by Status: only Tickets (Desk) has it.",
      short: "Net Sales: every status",
    },
  ]);
  // and leads the ⓘ's lines, beside the filters it lists
  const lines = about_lines({ filters: ["Status is Open"], faults });
  assert.deepEqual(
    lines.map((l) => [l.label, l.wrong || false]),
    [
      ["Filter", true],
      ["Filters", false],
    ]
  );
});

test("a dashboard's bar filter, which the card says itself, is not said again as a fault", () => {
  assert.deepEqual(result_faults(across, { except: ["status"] }), []);
});
