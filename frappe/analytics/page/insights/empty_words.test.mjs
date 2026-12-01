// The one empty state, as a table: each case is a shape's input and what it says, with the keys of
// its buttons (critic 6 #11). A new wording or a new place is a row here, never a string elsewhere.
import assert from "node:assert/strict";
import { test } from "node:test";

import {
  empty_words,
  many_of,
  number_empty,
  number_period_of_range,
} from "./empty_words.js";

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
    "No Sales Invoices in the last 3 months for Territory United States",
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
    "No Sales Invoices last month where Status is Overdue",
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
    "No Sales Invoices this month",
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
    "No Sales Invoices this month where Status is Overdue and Is Return is Yes",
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
  // -- critic 7 #6: only what the server says emptied it is named and offered (`why.by`)
  [
    "page, this month empties it; Document Status emptied nothing",
    {
      where: "page",
      why: { cause: "own", by: ["period"] },
      many: "Sales Invoices",
      own_period: "This month",
      own: [["docstatus", "Document Status is not Cancelled"]],
      own_keys: [["0:docstatus", "Document Status"]],
    },
    "No Sales Invoices this month",
    ["filter:period"],
  ],
  [
    "page, a status no invoice has; the period and Document Status left rows",
    {
      where: "page",
      why: { cause: "own", by: ["status"] },
      many: "Sales Invoices",
      own_period: "Last 12 months",
      own: [
        ["docstatus", "Document Status is not Cancelled"],
        ["status", "Status is Draft"],
      ],
      own_keys: [
        ["0:docstatus", "Document Status"],
        ["0:status", "Status"],
      ],
    },
    "No Sales Invoices where Status is Draft",
    ["filter:0:status"],
  ],
  [
    "page, two filters that left nothing only together: said, none offered",
    {
      where: "page",
      why: { cause: "own", by: [] },
      many: "Sales Invoices",
      own: [
        ["customer", "Customer is Agra Builders"],
        ["status", "Status is Paid"],
      ],
      own_keys: [
        ["0:customer", "Customer"],
        ["0:status", "Status"],
      ],
    },
    "No Sales Invoices where Customer is Agra Builders and Status is Paid",
    [],
  ],
  // -- critic 7 #5: a saved metric's own filter is the cause: named in words, nothing to press
  [
    "page, the metric's own filter (Subcontracting Order)",
    {
      where: "page",
      why: {
        cause: "own",
        by: [],
        value: [
          {
            label: "Purchase Order Grand Total",
            conditions: ["Is Subcontracted is Yes"],
          },
        ],
      },
      many: "Purchase Orders",
      own_period: "Last 12 months",
    },
    "No Purchase Orders where Is Subcontracted is Yes: Purchase Order Grand Total counts only those",
    [],
  ],
  [
    "card, the metric's own filter",
    {
      why: {
        cause: "own",
        by: [],
        value: [
          {
            label: "Purchase Order Grand Total",
            conditions: ["Is Subcontracted is Yes"],
          },
        ],
      },
      many: "Purchase Orders",
      period: "This year",
      period_reaches: true,
    },
    "No Purchase Orders where Is Subcontracted is Yes: Purchase Order Grand Total counts only those",
    [],
  ],
  // -- ticket 162's #6: Explore from an empty card; Company is pinned, so the server does not name it
  [
    "page from a card, Kaveri, Territory United States",
    {
      where: "page",
      why: { cause: "own", by: ["territory"] },
      many: "Sales Invoices",
      own_period: "This year",
      own: [
        ["company", "Company is Kaveri Traders"],
        ["territory", "Territory is United States"],
      ],
      own_keys: [
        ["0:company", "Company"],
        ["0:territory", "Territory"],
      ],
    },
    "No Sales Invoices where Territory is United States",
    ["filter:0:territory"],
  ],
  // -- ticket 162's #11: the card's own period (Dec to date) has nothing at all: it is the cause,
  // not the bar's Territory
  [
    "card, a number's own last period empties it alone",
    {
      why: { cause: "bar", by: ["period"] },
      many: "Sales Invoices",
      own_period: "Last 12 months",
      reached: [[...company, true], territory],
      last: { period: "Dec 2026 (to date)", grain: "month", partial: true },
    },
    "No Sales Invoices yet this month",
    ["explore"],
  ],
  [
    "card, a list's own period empties it alone",
    {
      why: { cause: "bar", by: ["period"] },
      many: "Sales Invoices",
      own_period: "Last month",
      reached: [territory],
    },
    "No Sales Invoices last month",
    ["explore"],
  ],
  [
    "card, a number under the bar's This month says it as its neighbours do",
    {
      why: { cause: "bar", by: ["period"] },
      many: "Sales Invoices",
      period: "This month",
      period_reaches: true,
      last: { period: "Dec 2026 (to date)", grain: "month", partial: true },
    },
    "No Sales Invoices this month",
    ["period"],
  ],
  [
    "card, the bar's period and its own Status each emptied it",
    {
      why: { cause: "own", by: ["period", "status"] },
      many: "Sales Invoices",
      period: "Last month",
      period_reaches: true,
      own: [["status", "Status is Partly Paid"]],
    },
    "No Sales Invoices last month where Status is Partly Paid",
    ["explore"],
  ],
  // -- ticket 162's #9: a period in the sentence as the subtitle says it, never "in today"
  [
    "card, the bar's Today",
    {
      why: { cause: "bar", by: ["period"] },
      many: "Sales Invoices",
      period: "Today",
      period_reaches: true,
      reached: [[...company, true]],
    },
    "No Sales Invoices today",
    ["period"],
  ],
  [
    "card, the bar's This week and a filter",
    {
      why: { cause: "bar", by: ["period", "territory"] },
      many: "Sales Invoices",
      period: "This week",
      period_reaches: true,
      reached: [territory],
    },
    "No Sales Invoices this week for Territory United States",
    ["period", "filter:territory"],
  ],
  [
    "card, the bar's filter alone, the period said nowhere",
    {
      why: { cause: "bar", by: ["territory"] },
      many: "Sales Invoices",
      period: "This year",
      period_reaches: true,
      reached: [[...company, true], territory],
    },
    "No Sales Invoices for Territory United States",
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
  assert.equal(page.message, "No Sales Invoices in the last 12 months");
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

test("a number whose period has nothing at all names that period, not the bar's filter (ticket 162's #11)", () => {
  const card = number_empty(
    {
      result: {
        columns: [{ name: "period", kind: "time" }, count],
        rows: [["2026-12-01", null]],
        covers: { interval: "month" },
        partial: { last: { period: "2026-12-01" } },
        empty: { doctype: "Sales Invoice", cause: "bar", by: ["period"] },
      },
      number: {
        figures: [],
        period: "Dec 2026 (to date)",
        bucket: "2026-12-01",
      },
      many: "Sales Invoices",
      own_period: "Last 12 months",
      reached: [territory],
    },
    __
  );
  assert.equal(card.message, "No Sales Invoices yet this month");
  assert.deepEqual(
    card.actions.map((a) => a.key),
    ["explore"]
  );
});

test("a number with nothing yet, emptied by a filter, names the filter, not 'yet' (review of ticket 163)", () => {
  const out = number_empty(
    {
      result: {
        columns: [{ name: "period", kind: "time" }, count],
        rows: [["2026-12-01", null]],
        covers: { interval: "month" },
        partial: { last: { period: "2026-12-01" } },
        empty: { doctype: "Sales Invoice", cause: "own", by: ["status"] },
      },
      number: {
        figures: [],
        period: "Dec 2026 (to date)",
        bucket: "2026-12-01",
        nothing_yet: "Dec 2026",
      },
      where: "page",
      many: "Sales Invoices",
      own_period: "Last 12 months",
      own: [["status", "Status is Draft"]],
      own_keys: [["0:status", "Status"]],
    },
    __
  );
  assert.equal(out.message, "No Sales Invoices where Status is Draft");
  assert.deepEqual(
    out.actions.map((a) => a.key),
    ["filter:0:status"]
  );
});

test("several DocTypes are named, never 'data' or 'rows' (ticket 162's #6)", () => {
  assert.equal(
    many_of(["Quotation", "Sales Order", "Sales Invoice"], __),
    "Quotations, Sales Orders, or Sales Invoices"
  );
  // the list's words are the reader's language's
  assert.equal(
    many_of(["Quotation", "Sales Order", "Sales Invoice"], __, "en-GB"),
    "Quotations, Sales Orders or Sales Invoices"
  );
  assert.equal(
    many_of(["Quotation", "Sales Order"], __, "de"),
    "Quotations oder Sales Orders"
  );
  assert.equal(many_of(["Sales Invoice"], __), "Sales Invoices");
  const card = empty_words(
    {
      why: {
        cause: "bar",
        by: ["territory"],
        doctypes: ["Quotation", "Sales Order", "Sales Invoice"],
      },
      many: many_of(["Quotation", "Sales Order", "Sales Invoice"], __, "en-GB"),
      period: "This year",
      period_reaches: true,
      reached: [[...company, true], territory],
    },
    __
  );
  assert.equal(
    card.message,
    "No Quotations, Sales Orders or Sales Invoices for Territory United States"
  );
  assert.deepEqual(
    card.actions.map((a) => a.key),
    ["filter:territory"]
  );
});

test("a Number's period beside its range says which of the range it is (ticket 162's #7)", () => {
  assert.equal(
    number_period_of_range("Dec 2026 (to date)", "Last 12 months", "month", __),
    "Dec 2026 (to date), the last month of the last 12 months"
  );
  assert.equal(
    number_period_of_range("Q4 2026 (to date)", "This year", "quarter", __),
    "Q4 2026 (to date), the last quarter of this year"
  );
  assert.equal(
    number_period_of_range("Dec 2026 (to date)", "", "month", __),
    "Dec 2026 (to date)"
  );
});
