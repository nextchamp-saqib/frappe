// node --test frappe/analytics/page/insights/explore/orders.test.mjs
// A step ordered by two columns (ticket 230, pick 37 A): the first is `sort`, the next in
// `sort.then`; the spec holds them as `order_by`, in that order, and reads them back.
import assert from "node:assert/strict";
import test from "node:test";

import {
  list_spec,
  new_step,
  orders_of,
  reconcile,
  sort_of,
  steps_from_rows,
  steps_from_spec,
  to_spec,
} from "./state.js";

const SI = { type: "DocType", name: "Sales Invoice" };
const fields = [
  { fieldname: "posting_date", fieldtype: "Date", is_date: true },
  { fieldname: "grand_total", fieldtype: "Currency", can_aggregate: true },
  { fieldname: "customer", fieldtype: "Link", can_group: true },
  { fieldname: "territory", fieldtype: "Link", can_group: true },
];
const ctx = { fields: [fields, []] };
const copy = (x) => JSON.parse(JSON.stringify(x));

test("a sort and its then are one list of orders, and back", () => {
  assert.deepEqual(orders_of(null), []);
  assert.deepEqual(orders_of({ by: "a", order: "asc" }), [
    { by: "a", order: "asc" },
  ]);
  const two = [
    { by: "a", order: "asc" },
    { by: "b", order: "desc" },
  ];
  assert.deepEqual(sort_of(two), {
    by: "a",
    order: "asc",
    then: [{ by: "b", order: "desc" }],
  });
  assert.deepEqual(orders_of(sort_of(two)), two);
  // one order is the sort an older chart holds, with no `then`
  assert.deepEqual(sort_of(two.slice(0, 1)), { by: "a", order: "asc" });
  assert.equal(sort_of([]), null);
});

test("a grouped step's two orders are the spec's, in order, and read back", () => {
  const s = new_step(SI);
  s.group = [{ field: "territory" }, { field: "customer" }];
  s.numbers = [{ kind: "field", aggregate: "Sum", field: "grand_total" }];
  s.sort = sort_of([
    { by: "territory", order: "asc" },
    { by: "Sum of grand_total", order: "desc" },
  ]);
  const spec = to_spec([s], 0, ctx);
  assert.deepEqual(spec.order_by, [
    { by: "territory", order: "asc" },
    { by: "sum_of_grand_total", order: "desc" },
  ]);
  const back = steps_from_spec(spec);
  assert.deepEqual(orders_of(back[0].sort), [
    { by: "territory", order: "asc" },
    { by: "sum_of_grand_total", order: "desc" },
  ]);
  // with a limit the first order ranks: the spec keeps both
  s.limit = 5;
  assert.deepEqual(to_spec([s], 0, ctx).order_by.length, 2);
});

test("My order on the second order keeps its values", () => {
  const s = new_step(SI);
  s.group = [{ field: "territory" }, { field: "customer" }];
  s.sort = sort_of([
    { by: "territory", order: "desc" },
    { by: "customer", order: "asc", values: ["B", "A"] },
  ]);
  assert.deepEqual(to_spec([s], 0, ctx).order_by, [
    { by: "territory", order: "desc" },
    { by: "customer", values: ["B", "A"] },
  ]);
});

test("an older chart's one order opens and saves as it was", () => {
  const spec = {
    version: 1,
    source: { doctype: "Sales Invoice" },
    metrics: [{ key: "count", label: "Count", aggregate: "count" }],
    group_by: ["customer"],
    order_by: [{ by: "count", order: "desc" }],
    limit: 10,
  };
  const [step] = steps_from_spec(spec);
  assert.deepEqual(step.sort, { by: "count", order: "desc" });
  assert.deepEqual(to_spec([step], 0, ctx).order_by, spec.order_by);
});

test("a list's two orders are its rows' order_by, and read back", () => {
  const s = new_step(SI);
  s.columns = ["customer", "grand_total"];
  s.sort = sort_of([
    { by: "customer", order: "asc" },
    { by: "grand_total", order: "desc" },
  ]);
  const rows = list_spec([s], 0, [], ctx);
  assert.deepEqual(rows.order_by, [
    { by: "customer", order: "asc" },
    { by: "grand_total", order: "desc" },
  ]);
  const [back] = steps_from_rows(rows);
  assert.deepEqual(orders_of(back.sort), rows.order_by);
});

test("removing the value the second order is on takes that order only", () => {
  const s = new_step(SI);
  s.group = [{ field: "customer" }];
  s.numbers = [
    { kind: "field", aggregate: "Count" },
    { kind: "field", aggregate: "Sum", field: "grand_total" },
  ];
  s.sort = sort_of([
    { by: "customer", order: "asc" },
    { by: "Sum of grand_total", order: "desc" },
  ]);
  const after = copy([s]);
  after[0].numbers = after[0].numbers.slice(0, 1);
  const { steps, gone } = reconcile([s], after, ctx);
  assert.deepEqual(steps[0].sort, { by: "customer", order: "asc" });
  assert.deepEqual(gone, ["the sort by Sum of grand_total"]);
});
