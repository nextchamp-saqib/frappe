// The one empty state, as a table: each case is a shape's input and what it says, with the keys of
// its buttons (critic 6 #11). A new wording or a new place is a row here, never a string elsewhere.
import assert from "node:assert/strict";
import { test } from "node:test";

import { empty_words, number_empty } from "./empty_words.js";

const __ = (t, a = []) => t.replace(/\{(\d)\}/g, (_, i) => a[i]);
const company = ["company", "Company", "Company Kaveri Traders"];
const territory = ["territory", "Territory", "Territory United States"];
const count = { name: "n", kind: "metric" };

// [what, input, message, button keys]
const CASES = [
  // -- no row of the DocType at all: every shape, no button
  [
    "card, none",
    {
      why: { cause: "none" },
      many: "Opportunities",
      own: ["Created On Last month"],
      reached: [company],
    },
    "No Opportunities yet",
    [],
  ],
  [
    "card, none the reader may read",
    { why: { cause: "none", limited: true }, many: "Opportunities" },
    "No Opportunities you can read",
    [],
  ],
  [
    "page, none",
    {
      where: "page",
      why: { cause: "none" },
      many: "Projects",
      own_period: "This month",
      own_keys: [["status", "Status"]],
    },
    "No Projects yet",
    [],
  ],
  [
    "page, none, a list narrowed by permissions",
    {
      where: "page",
      why: { cause: "none" },
      many: "Sales Invoices",
      limited: true,
    },
    "No Sales Invoices you can read",
    [],
  ],
  // -- a card: none under the bar's filters; the bar's controls
  [
    "card, the bar's filters",
    {
      why: { cause: "bar" },
      many: "Sales Invoices",
      own_period: "Last month",
      reached: [company, territory],
    },
    "No Sales Invoices for Company Kaveri Traders, Territory United States",
    ["filter:company", "filter:territory"],
  ],
  [
    "card, the bar's period and a filter",
    {
      why: { cause: "bar" },
      many: "Sales Invoices",
      period: "Last 3 months",
      period_reaches: true,
      reached: [territory],
    },
    "No Sales Invoices in last 3 months for Territory United States",
    ["period", "filter:territory"],
  ],
  // -- a card: none under its own; Open in Explore
  [
    "card, its own period and filter",
    {
      why: { cause: "own" },
      many: "Sales Invoices",
      own_period: "Last month",
      own: ["Status is Overdue"],
      reached: [company],
    },
    "No Sales Invoices in last month where Status is Overdue",
    ["explore"],
  ],
  [
    "card, the value's own conditions",
    {
      why: { cause: "own" },
      many: "Items",
      own_period: "Last month",
      period_reaches: true,
      title: "Active Subcontracted Items",
    },
    "No Items that Active Subcontracted Items counts",
    ["explore"],
  ],
  [
    "card, its own cause with no title and nothing named",
    { why: { cause: "own" }, many: "Opportunities" },
    "No Opportunities that this card counts",
    ["explore"],
  ],
  [
    "card, no cause told (several DocTypes) and nothing named",
    { many: "rows", title: "Pipeline" },
    "No rows",
    [],
  ],
  // -- a page (Explore, a saved chart): its own, each a button that opens it in the panel
  [
    "page, this month (Kaveri's count)",
    {
      where: "page",
      why: { cause: "own" },
      many: "Sales Invoices",
      own_period: "This month",
    },
    "No Sales Invoices in this month",
    ["filter:period"],
  ],
  [
    "page, a Status filter",
    {
      where: "page",
      why: { cause: "own" },
      many: "Sales Invoices",
      own: ["Status is Overdue"],
      own_keys: [["status", "Status"]],
    },
    "No Sales Invoices where Status is Overdue",
    ["filter:status"],
  ],
  [
    "page, the period and two filters (a list, a grouped result)",
    {
      where: "page",
      why: { cause: "own" },
      many: "Sales Invoices",
      own_period: "This month",
      own: ["Status is Overdue", "Is Return is Yes"],
      own_keys: [
        ["status", "Status"],
        ["is_return", "Is Return"],
      ],
    },
    "No Sales Invoices in this month where Status is Overdue and Is Return is Yes",
    ["filter:period", "filter:status", "filter:is_return"],
  ],
  [
    "page, the value's own conditions",
    {
      where: "page",
      why: { cause: "own" },
      many: "Sales Orders",
      title: "Grand Total − Advance Paid",
    },
    "No Sales Orders that Grand Total − Advance Paid counts",
    [],
  ],
  [
    "page, a later step (no cause told)",
    { where: "page", many: "Customers", title: "Count" },
    "No Customers",
    [],
  ],
  // -- a number whose last period is empty
  [
    "card, this month to date",
    {
      many: "Sales Invoices",
      last: { period: "Dec 2026 (to date)", grain: "month", partial: true },
    },
    "No Sales Invoices yet this month",
    ["explore"],
  ],
  [
    "card, a whole month, the bar's period reaches",
    {
      many: "Sales Invoices",
      period_reaches: true,
      last: { period: "Nov 2026", grain: "month" },
    },
    "No Sales Invoices in Nov 2026",
    ["period"],
  ],
  [
    "page, this month to date",
    {
      where: "page",
      many: "Sales Invoices",
      own_period: "Last 12 months",
      last: { period: "Dec 2026 (to date)", grain: "month", partial: true },
    },
    "No Sales Invoices yet this month",
    ["filter:period"],
  ],
  // -- a filter the reader's User Permissions pin to its one value: named, no button (critic 6 #11)
  [
    "card, bar, a filter the reader cannot change",
    {
      why: { cause: "bar" },
      many: "Sales Invoices",
      reached: [[...company, true], territory],
    },
    "No Sales Invoices for Company Kaveri Traders, Territory United States",
    ["filter:territory"],
  ],
];

for (const [what, input, message, keys] of CASES)
  test(`empty: ${what}`, () => {
    const out = empty_words(input, __);
    assert.equal(out.message, message);
    assert.deepEqual(
      out.actions.map((a) => a.key),
      keys
    );
    // one way to say it: no full stop, never "match these filters"
    assert.doesNotMatch(out.message, /\.$|match these filters/);
  });

test("a number says the same words wherever it is drawn (critic 5 A-5)", () => {
  assert.equal(
    number_empty(
      {
        result: {
          columns: [count],
          rows: [[0]],
          empty: { doctype: "Asset", cause: "none" },
        },
        number: { figures: [], period: "" },
        many: "Assets",
      },
      __
    ).message,
    "No Assets yet"
  );
  assert.equal(
    number_empty(
      {
        result: { columns: [count], rows: [], covers: { interval: "month" } },
        number: {
          figures: [],
          period: "Dec 2026 (to date)",
          nothing_yet: "Dec 2026",
        },
        many: "Sales Invoices",
        own_period: "Last 12 months",
      },
      __
    ).message,
    "No Sales Invoices yet this month"
  );
  const page = number_empty(
    {
      result: {
        columns: [count],
        rows: [],
        empty: { doctype: "Sales Invoice", cause: "own" },
      },
      number: { figures: [], period: "" },
      many: "Sales Invoices",
      own_period: "Last 12 months",
      where: "page",
    },
    __
  );
  assert.equal(page.message, "No Sales Invoices in last 12 months");
  assert.deepEqual(
    page.actions.map((a) => a.key),
    ["filter:period"]
  );
});

test("an answer whose every row is left out for its currencies says so, not a filter (critic 6 #2)", () => {
  const why = {
    cause: "left_out",
    left_out: [
      {
        label: "Paid minus total",
        rows: 3,
        unset: 3,
        unset_by: [
          { field: "Advance Paid", currency_field: "Party Account Currency" },
        ],
      },
    ],
  };
  const out = empty_words({
    why,
    many: "Sales Orders",
    own: [["docstatus", "!=", 2]],
  });
  assert.equal(
    out.message,
    "Paid minus total leaves out 3 rows: an amount on each says no currency. Advance Paid has no Party Account Currency: fill it in, or filter those rows out."
  );
});
