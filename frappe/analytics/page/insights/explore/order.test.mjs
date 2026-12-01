// node --test frappe/analytics/page/insights/explore/order.test.mjs
import assert from "node:assert/strict";
import test from "node:test";

import { new_step } from "./state.js";
import {
  order_words,
  orderable_groups,
  other_refusal,
  show_words,
  values_to_order,
} from "./order.js";

const SI = { type: "DocType", name: "Sales Invoice" };
const label_of = (f) =>
  ({
    customer: "Customer",
    posting_date: "Posting Date",
    territory: "Territory",
  }[f] || f);
function parts(step) {
  const labels = step.numbers.length
    ? step.numbers.map((n) => n.label)
    : ["Count"];
  return {
    groups: orderable_groups(step, label_of),
    labels,
    names: labels.map((l) => [l, l.toLowerCase()]),
  };
}

test("at rest the items say what holds: A to Z and All; a limit ranks by the first value", () => {
  const s = new_step(SI);
  s.group = [{ field: "customer" }];
  assert.equal(order_words(s, parts(s)), "A to Z");
  assert.equal(show_words(s, parts(s)), "All");
  s.limit = 15;
  assert.equal(order_words(s, parts(s)), "Largest first");
  assert.equal(show_words(s, parts(s)), "Top 15");
  s.other = true;
  assert.equal(show_words(s, parts(s)), "Top 15, Other");
  // the engine takes the first N of each currency the groups keep apart (critic 5 A-12)
  s.other = false;
  assert.equal(
    show_words(s, parts(s), undefined, { each_currency: true }),
    "Top 15 in each currency"
  );
});

test("a sort reads back by a value's label or key, a grouping, or My order", () => {
  const s = new_step(SI);
  s.group = [{ field: "customer" }];
  s.sort = { by: "count", order: "asc" };
  assert.equal(order_words(s, parts(s)), "Smallest first");
  s.limit = 5;
  assert.equal(show_words(s, parts(s)), "First 5");
  s.sort = { by: "Count", order: "desc" };
  assert.equal(order_words(s, parts(s)), "Largest first");
  s.sort = { by: "customer", order: "desc" };
  assert.equal(order_words(s, parts(s)), "Z to A");
  s.sort = { by: "customer", order: "asc", values: ["B", "A"] };
  assert.equal(order_words(s, parts(s)), "My order");
});

test("with a date by its grain, the order and the limit name the grouping they are for", () => {
  const s = new_step(SI);
  s.group = [
    { field: "posting_date", interval: "Weekly" },
    { field: "customer" },
  ];
  assert.deepEqual(
    orderable_groups(s, label_of).map((g) => g.column),
    ["customer"]
  );
  s.sort = { by: "Count", order: "desc" };
  assert.equal(order_words(s, parts(s)), "Customer: largest first");
  s.sort = { by: "customer", order: "asc" };
  assert.equal(order_words(s, parts(s)), "Customer: A to Z");
  // two groupings and a value: the rows are ranked, not one grouping (critic 4 F-11)
  s.group = [{ field: "territory" }, { field: "company" }];
  s.sort = { by: "Count", order: "desc" };
  assert.equal(order_words(s, parts(s)), "Largest first");
  s.sort = null;
  s.limit = 10;
  assert.equal(order_words(s, parts(s)), "Largest first");
});

test("the rest as Other is refused, with the reason, where it cannot be one right number", () => {
  const s = new_step(SI);
  s.group = [{ field: "customer" }];
  assert.equal(other_refusal(s, parts(s)), "");
  s.group = [{ field: "customer" }, { field: "territory" }];
  // the groupings are named, and one a currency way added says why it is there (critic 4 F-16)
  assert.match(
    other_refusal(s, parts(s)),
    /one grouping besides a date: this step groups by Customer, Territory/
  );
  assert.match(
    other_refusal(s, { ...parts(s), added: ["territory"] }),
    /Territory was added to keep each currency apart/
  );
  s.group = [{ field: "customer" }];
  s.numbers = [
    {
      kind: "field",
      aggregate: "Sum",
      field: "grand_total",
      show_as: "percent_of_total",
      label: "Share",
    },
  ];
  assert.match(other_refusal(s, parts(s)), /Share is a share/);
  s.numbers = [];
  s.group = [{ field: "total_range" }];
  s.calculated = [
    {
      fieldname: "total_range",
      label: "Total in ranges",
      ui: { ranges: [[1, 2, "a"]], of: "total" },
    },
  ];
  assert.match(other_refusal(s, parts(s)), /in ranges/);
  assert.equal(order_words(s, parts(s)), "In the ranges' order");
  // a Check by Yes and No says its order in its own names
  s.calculated[0].ui.ranges = [
    [0, 0, "Sale"],
    [1, 1, "Return"],
  ];
  assert.equal(order_words(s, parts(s)), "Sale, then Return");
});

test("My order lists the person's values first, then the result's, never the rest's row", () => {
  const s = new_step(SI);
  s.group = [{ field: "status" }];
  const result = {
    columns: [{ name: "status" }, { name: "count" }],
    rows: [
      ["Closed", 4],
      ["Open", 9],
      [null, 1],
      ["Other", 3],
    ],
    other: true,
  };
  assert.deepEqual(values_to_order(s, "status", result), [
    "Closed",
    "Open",
    null,
  ]);
  s.sort = { by: "status", values: ["Open", "Gone"] };
  assert.deepEqual(values_to_order(s, "status", result), [
    "Open",
    "Gone",
    "Closed",
    null,
  ]);
});

test("critic 5 A-1, C-11: Show says an Other the step cannot hold, and first N taken after a filter", () => {
  const s = new_step(SI);
  s.group = [{ field: "customer" }];
  s.limit = 10;
  s.other = true;
  assert.equal(
    show_words(s, parts(s), undefined, { no_other: true }),
    "Top 10, no Other"
  );
  assert.equal(
    show_words(s, parts(s), undefined, { after: true }),
    "Top 10 after the filter, Other"
  );
  // a second grouping takes Other away: said, not dropped
  s.group.push({ field: "territory" });
  assert.equal(show_words(s, parts(s)), "Top 10, no Other");
  s.other = false;
  assert.equal(show_words(s, parts(s)), "Top 10");
});

test("a status's order is its own, said in its words, not A to Z (critic 7 #32)", () => {
  const s = new_step(SI);
  s.group = [{ field: "docstatus" }];
  const p = parts(s);
  assert.equal(order_words(s, p), "Draft first");
  s.sort = { by: "docstatus", order: "desc" };
  assert.equal(order_words(s, p), "Cancelled first");
  // beside another grouping it is named, its word keeps its capital
  s.group = [{ field: "docstatus" }, { field: "customer" }];
  assert.equal(order_words(s, parts(s)), "docstatus: Cancelled first");
  // a Check, from its field
  const c = new_step(SI);
  c.group = [{ field: "is_return" }];
  const field_of = (f) =>
    f === "is_return" ? { fieldname: f, fieldtype: "Check" } : null;
  const groups = orderable_groups(c, label_of, field_of);
  assert.equal(order_words(c, { ...parts(c), groups }), "No first");
});
