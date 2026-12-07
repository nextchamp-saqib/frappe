import { test } from "node:test";
import { condition_words } from "../explore/state.js";
import assert from "node:assert/strict";

import {
  condition_kind,
  condition_said,
  condition_summary,
  condition_value,
  filter_kind,
  filter_of,
  has_contains,
  has_set,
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
    condition_summary(["posting_date", ">=", "2026-01-01"], "date").text,
    "From 2026-01-01"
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

test("a contains on a Link is the Link's own step, and an any-of on a number comes back as it was", () => {
  const customer = {
    fieldname: "customer",
    fieldtype: "Link",
    options: "Customer",
  };
  for (const op of ["like", "not like"]) {
    const filter = ["customer", op, "%Trading%"];
    const kind = filter_kind(customer, filter);
    assert.equal(kind, "list");
    const value = condition_value(filter, kind);
    assert.deepEqual(value, { op, value: "Trading" });
    assert.deepEqual(filter_of("customer", kind, value), filter);
  }
  assert.equal(
    condition_summary(["customer", "not like", "%Trading%"], "list").text,
    "does not contain Trading"
  );
  assert.equal(
    condition_summary(["customer", "like", "%Trading%"], "list").text,
    "contains Trading"
  );
  // words with nothing typed say nothing: the filter goes
  assert.equal(filter_of("customer", "list", { op: "like", value: " " }), null);
  // a Check's or a Select's "contains", made in Desk, stays words: its step has no such choice
  const check = { fieldname: "is_return", fieldtype: "Check" };
  assert.equal(filter_kind(check, ["is_return", "like", "%1%"]), "text");
  assert.equal(
    filter_kind({ fieldtype: "Select" }, ["status", "like", "%Paid%"]),
    "text"
  );
  // a Dataset's key column lists its keys, and is searched by words, as a Link to it is
  const key = { fieldname: "account", fieldtype: "Data", key_of: "Accounts" };
  assert.equal(condition_kind(key), "list");
  assert.ok(has_contains(key));
  assert.ok(!has_contains({ fieldtype: "Select" }));
  assert.ok(!has_contains(check));
  assert.ok(!has_contains({ fieldname: "docstatus", fieldtype: "Select" }));
  const total = { fieldname: "grand_total", fieldtype: "Currency" };
  const filter = ["grand_total", "in", [100, 200]];
  const kind = filter_kind(total, filter);
  assert.equal(kind, "list");
  assert.equal(condition_summary(filter, kind).text, "100, 200");
  const value = condition_value(filter, kind);
  assert.deepEqual(filter_of("grand_total", kind, value, Number), filter);
});

test("is set and is not set, on every kind, by the engine's rule of what empty is", () => {
  for (const kind of ["list", "number", "text", "date"]) {
    for (const words of ["set", "not set"]) {
      const f = ["territory", "is", words];
      const value = condition_value(f, kind);
      assert.deepEqual(value, { set: words === "set" });
      assert.deepEqual(filter_of("territory", kind, value), f);
      assert.equal(
        condition_summary(f, kind).text,
        words === "set" ? "is set" : "is not set"
      );
    }
  }
  assert.ok(has_set({ fieldtype: "Link", options: "Territory" }));
  assert.ok(!has_set({ fieldtype: "Check" }));
  assert.ok(!has_set({ fieldname: "docstatus", fieldtype: "Select" }));
});

test("a date before or after a day leaves the day out, as Desk's Before and After do, said as the period says it (critic 5 C-14)", () => {
  const before = ["due_date", "<", "2026-06-30"];
  const after = ["due_date", ">", "2026-08-22"];
  assert.deepEqual(condition_value(before, "date"), { before: "2026-06-30" });
  assert.deepEqual(condition_value(after, "date"), { after: "2026-08-22" });
  assert.deepEqual(
    filter_of("due_date", "date", { before: "2026-06-30" }),
    before
  );
  assert.deepEqual(
    filter_of("due_date", "date", { after: "2026-08-22" }),
    after
  );
  assert.equal(condition_summary(before, "date").text, "Before 2026-06-30");
  assert.equal(condition_summary(after, "date").text, "After 2026-08-22");
  // Desk's On or Before is said and not held
  assert.equal(condition_value(["due_date", "<=", "2026-06-30"], "date"), null);
  assert.equal(
    condition_summary(["due_date", "<=", "2026-06-30"], "date").text,
    "Up to 2026-06-30"
  );
});

// critic 7 #15: said by its name, as the bar and the card say it; the step says what is under it
test("a group of a tree is said by its name, and keeps what is under it when edited", () => {
  const f = ["territory", UNDER, "India"];
  const value = condition_value(f, "list");
  assert.deepEqual(value, ["India"]);
  assert.deepEqual(condition_summary(f, "list"), {
    text: "India",
    more: 0,
  });
  // Apply as it was: the operator stays
  assert.deepEqual(
    filter_of("territory", "list", value, String, { tree: true }),
    f
  );
  // a new pick of one group on a tree holds what is under it, and of two groups what is under
  // either, one condition, so a step with no "Or…" (an If column's) applies it (ticket 171);
  // "is not" by name
  assert.deepEqual(
    filter_of("territory", "list", ["North India"], String, { tree: true }),
    ["territory", UNDER, "North India"]
  );
  assert.deepEqual(
    filter_of("territory", "list", ["India", "Nepal"], String, { tree: true }),
    ["territory", UNDER, ["India", "Nepal"]]
  );
  assert.deepEqual(
    condition_value(["territory", UNDER, ["India", "Nepal"]], "list"),
    ["India", "Nepal"]
  );
  assert.deepEqual(
    filter_of("territory", "list", { not: true, values: ["India"] }, String, {
      tree: true,
    }),
    ["territory", "!=", "India"]
  );
  assert.equal(
    condition_words(f, (x) => ({ territory: "Territory" }[x])),
    "Territory is India"
  ); // several groups, as a dashboard's card runs them: each is said
  assert.deepEqual(
    condition_summary(
      ["territory", UNDER, ["North India", "South India", "West India"]],
      "list"
    ),
    { text: "North India, South India", more: 1 }
  );
});

// critic 5 A-4: one condition, one sentence, wherever it is said. The same cases are read by
// `tests/test_describe.py`, so a metric's description says each as the line over a result does.
test("a condition reads one way: the cases a metric's description shares", async () => {
  const { readFileSync } = await import("node:fs");
  const cases = JSON.parse(
    readFileSync(new URL("./conditions.cases.json", import.meta.url), "utf8")
  );
  for (const c of cases) {
    const label = c.check
      ? (v) => (Number(v) ? "Yes" : "No")
      : c.docstatus
      ? (v) => ["Draft", "Submitted", "Cancelled"][v]
      : String;
    const each_currency = Boolean(c.each_currency);
    assert.equal(
      condition_said(c.label, c.filter, c.kind, { label, each_currency }),
      c.says
    );
    // the item says the same words after the field's name and its "is", never others
    const { text, more } = condition_summary(c.filter, c.kind, {
      label,
      each_currency,
    });
    // cut to two names and a count, never other words
    assert.ok(more || c.says.endsWith(text), `${c.says} / ${text}`);
  }
});

test("a day before today is a date filter's, kept as it is written", () => {
  const filter = ["creation", "<=", { ago: 30, unit: "day" }];
  const value = condition_value(filter, "date");
  assert.deepEqual(value, { ago: 30, unit: "day" });
  assert.deepEqual(filter_of("creation", "date", value), filter);
  assert.equal(condition_summary(filter, "date").text, "at least 30 days ago");
  // another comparison with it is said, never opened as this one
  assert.equal(
    condition_value(["creation", ">", { ago: 3, unit: "week" }], "date"),
    null
  );
});
