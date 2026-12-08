// node --test frappe/analytics/page/insights/explore/head_menu.test.mjs
import assert from "node:assert/strict";
import test from "node:test";

import { head_options } from "./head_menu.js";

const calls = [];
const act = {
  sort: (by, order) => calls.push(["sort", by, order]),
  filter: (key) => calls.push(["filter", key]),
  group_again: () => calls.push(["again"]),
};
const at = {
  kind: "grouped",
  values: ["count"],
  period: null,
  sort: null,
  next: "",
};
const labels = (opts) =>
  opts.map((g) => [g.group, g.options.map((o) => o.label)]);

test("a group's head sorts A to Z, filters by its field, groups the rows again", () => {
  const out = head_options(
    { key: "customer", label: "Customer", type: "text" },
    at,
    act
  );
  assert.deepEqual(labels(out), [
    ["Sort", ["A to Z", "Z to A"]],
    ["Work on the result", ["Filter by Customer…", "Group these rows again…"]],
  ]);
  calls.length = 0;
  out[0].options[1].onClick();
  out[1].options[0].onClick();
  assert.deepEqual(calls, [
    ["sort", "customer", "desc"],
    ["filter", "customer"],
  ]);
});

test("a value's head sorts largest first and marks the sort that holds", () => {
  const out = head_options(
    { key: "count", label: "Count", type: "number" },
    { ...at, sort: { by: "count", order: "desc" } },
    act
  );
  assert.deepEqual(
    out[0].options.map((o) => [o.label, o.selected]),
    [
      ["High to low", true],
      ["Low to high", false],
    ]
  );
  assert.equal(out[1].options[0].label, "Filter by Count…");
});

test("a period's head is not sorted; a result that cannot go on says why", () => {
  const out = head_options(
    { key: "period", label: "Month", type: "date" },
    { ...at, period: "period", next: "No more steps" },
    act
  );
  assert.deepEqual(
    out.map((g) => g.group),
    ["Work on the result"]
  );
  assert.equal(out[0].options[1].disabled, true);
  assert.equal(out[0].options[1].description, "No more steps");
});

test("a list's head sorts and filters, and offers no second step", () => {
  const out = head_options(
    { key: "status", label: "Status", type: "text" },
    { ...at, kind: "rows", values: [] },
    act
  );
  assert.deepEqual(labels(out)[1], [
    "Work on the result",
    ["Filter by Status…"],
  ]);
});

test("an amount's head sorts largest and smallest, as a number's does", () => {
  const at = { kind: "rows", values: [], period: null, sort: null, next: "" };
  const act = { sort() {}, filter() {}, group_again() {} };
  const out = head_options(
    { key: "grand_total", label: "Grand Total", type: "currency" },
    at,
    act
  );
  assert.deepEqual(
    out[0].options.map((o) => o.label),
    ["High to low", "Low to high"]
  );
});

test("critic 4 F-31: a date sorts oldest or newest first, in rows and as a value", () => {
  const date = { key: "posting_date", label: "Posting Date", type: "date" };
  const rows = { ...at, kind: "rows", values: [] };
  assert.deepEqual(labels(head_options(date, rows, act))[0], [
    "Sort",
    ["Oldest first", "Newest first"],
  ]);
  const last = { key: "last", label: "Last Posting Date", type: "date" };
  const value = { ...at, values: ["last"] };
  assert.deepEqual(labels(head_options(last, value, act))[0], [
    "Sort",
    ["Oldest first", "Newest first"],
  ]);
});

test("a status's head sorts in its own order, said in its words (critic 7 #32)", () => {
  const out = head_options(
    { key: "docstatus", label: "Document Status", type: "text" },
    at,
    act
  );
  assert.deepEqual(
    out[0].options.map((o) => o.label),
    ["Draft first", "Cancelled first"]
  );
  const check = head_options(
    {
      key: "is_return",
      label: "Is Return",
      type: "text",
      field: { fieldname: "is_return", fieldtype: "Check" },
    },
    at,
    act
  );
  assert.deepEqual(
    check[0].options.map((o) => o.label),
    ["No first", "Yes first"]
  );
});

test("a head marks the order on its column when it is not the first (ticket 230)", () => {
  const out = head_options(
    { key: "count", label: "Count", type: "number" },
    {
      ...at,
      sort: {
        by: "customer",
        order: "asc",
        then: [{ by: "count", order: "asc" }],
      },
    },
    act
  );
  assert.deepEqual(
    out[0].options.map((o) => [o.label, o.selected]),
    [
      ["High to low", false],
      ["Low to high", true],
    ]
  );
});
