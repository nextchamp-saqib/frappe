import { test } from "node:test";
import { condition_words } from "../explore/state.js";
import assert from "node:assert/strict";

import {
  condition_kind,
  condition_summary,
  condition_value,
  filter_kind,
  filter_of,
  UNDER,
} from "./conditions.js";

test("each field is matched by its kind", () => {
  assert.equal(
    condition_kind({ fieldname: "status", fieldtype: "Select" }),
    "list"
  );
  assert.equal(
    condition_kind({ fieldname: "docstatus", fieldtype: "Int" }),
    "list"
  );
  assert.equal(
    condition_kind({ fieldname: "grand_total", fieldtype: "Currency" }),
    "number"
  );
  assert.equal(
    condition_kind({ fieldname: "posting_date", fieldtype: "Date" }),
    "date"
  );
  assert.equal(
    condition_kind({ fieldname: "remarks", fieldtype: "Data" }),
    "text"
  );
});

test("a list of values reads back as the filter it came from", () => {
  for (const f of [
    ["status", "=", "Unpaid"],
    ["status", "!=", "Cancelled"],
    ["status", "in", ["Unpaid", "Overdue"]],
    ["status", "not in", ["Paid", "Return"]],
  ])
    assert.deepEqual(filter_of(f[0], "list", condition_value(f, "list")), f);
  // several values are one filter (critic 87 #20: a second pick used to replace the first)
  assert.deepEqual(filter_of("status", "list", ["Unpaid", "Overdue"]), [
    "status",
    "in",
    ["Unpaid", "Overdue"],
  ]);
  assert.equal(filter_of("status", "list", []), null);
});

test("a Check's keys go back as numbers", () => {
  const raw = (v) => Number(v);
  assert.deepEqual(filter_of("is_return", "list", ["1"], raw), [
    "is_return",
    "=",
    1,
  ]);
  assert.deepEqual(condition_value(["is_return", "=", 1], "list"), ["1"]);
});

test("a number, a text and a date read back", () => {
  for (const [f, kind] of [
    [["grand_total", ">", 300000], "number"],
    [["grand_total", "between", [10, 20]], "number"],
    [["remarks", "like", "%urgent%"], "text"],
    [["remarks", "=", "x"], "text"],
    [["due_date", "timespan", "this month"], "date"],
    [["due_date", "between", ["2026-04-01", "2026-09-30"]], "date"],
  ])
    assert.deepEqual(filter_of(f[0], kind, condition_value(f, kind)), f);
});

test("the item says what the filter does, short", () => {
  assert.deepEqual(
    condition_summary(["status", "in", ["Unpaid", "Overdue", "Paid"]], "list"),
    {
      text: "Unpaid, Overdue",
      more: 1,
    }
  );
  assert.equal(
    condition_summary(["status", "!=", "Cancelled"], "list").text,
    "not Cancelled"
  );
  assert.equal(
    condition_summary(["grand_total", ">", 300000], "number", {
      fmt: (n) => n.toLocaleString("en-IN"),
    }).text,
    "more than 3,00,000"
  );
  assert.equal(
    condition_summary(["docstatus", "=", 1], "list", {
      label: (v) => ({ 1: "Submitted" }[v]),
    }).text,
    "Submitted"
  );
  assert.equal(
    condition_summary(["remarks", "like", "%urgent%"], "text").text,
    "contains urgent"
  );
  assert.equal(
    condition_summary(["due_date", "timespan", "this month"], "date").text,
    "This month"
  );
});

test("a filter the step cannot edit is still said", () => {
  assert.equal(
    condition_summary(["customer", "is", "set"], "list").text,
    "is set"
  );
  assert.equal(condition_value(["customer", "is", "set"], "list"), null);
  assert.equal(
    condition_summary(["posting_date", ">", "2026-01-01"], "date").text,
    "after 2026-01-01"
  );
  assert.equal(
    condition_summary(["posting_date", "timespan", "last 7 days"], "date").text,
    "Last 7 days"
  );
  assert.equal(
    condition_kind({ fieldname: "reference_name", fieldtype: "Dynamic Link" }),
    "text"
  );
});

test("a contains on a Link and an any-of on a number come back as they were", () => {
  const customer = {
    fieldname: "customer",
    fieldtype: "Link",
    options: "Customer",
  };
  for (const op of ["like", "not like"]) {
    const filter = ["customer", op, "%Trading%"];
    const kind = filter_kind(customer, filter);
    assert.equal(kind, "text");
    const value = condition_value(filter, kind);
    assert.deepEqual(filter_of("customer", kind, value), filter);
  }
  assert.equal(
    condition_summary(["customer", "not like", "%Trading%"], "text").text,
    "does not contain Trading"
  );
  const total = { fieldname: "grand_total", fieldtype: "Currency" };
  const filter = ["grand_total", "in", [100, 200]];
  const kind = filter_kind(total, filter);
  assert.equal(kind, "list");
  assert.equal(condition_summary(filter, kind).text, "100, 200");
  const value = condition_value(filter, kind);
  assert.deepEqual(filter_of("grand_total", kind, value, Number), filter);
});

test("a group of a tree is it or under it, in words, and keeps that when edited", () => {
  const f = ["territory", UNDER, "India"];
  const value = condition_value(f, "list");
  assert.deepEqual(value, ["India"]);
  assert.deepEqual(condition_summary(f, "list"), {
    text: "India or under it",
    more: 0,
  });
  // Apply as it was: the operator stays
  assert.deepEqual(
    filter_of("territory", "list", value, String, { tree: true }),
    f
  );
  // a new pick of one group on a tree holds what is under it; two groups, or "is not", by name
  assert.deepEqual(
    filter_of("territory", "list", ["North India"], String, { tree: true }),
    ["territory", UNDER, "North India"]
  );
  assert.deepEqual(
    filter_of("territory", "list", ["India", "Nepal"], String, { tree: true }),
    ["territory", "in", ["India", "Nepal"]]
  );
  assert.deepEqual(
    filter_of("territory", "list", { not: true, values: ["India"] }, String, {
      tree: true,
    }),
    ["territory", "!=", "India"]
  );
  assert.equal(
    condition_words(f, (x) => ({ territory: "Territory" }[x])),
    "Territory is India or under it"
  );
});
