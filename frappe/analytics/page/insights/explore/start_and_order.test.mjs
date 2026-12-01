// node --test frappe/analytics/page/insights/explore/start_and_order.test.mjs
import assert from "node:assert/strict";
import test from "node:test";

import {
  NOT_CANCELLED,
  PARENT_NOT_CANCELLED,
  docstatus_as_list,
  filter_result,
  filters_from_spec,
  new_step,
  numbers_with,
  starting_filters,
  to_spec,
  with_id,
} from "./state.js";

const SI = { type: "DocType", name: "Sales Invoice" };
const fields = [
  { fieldname: "posting_date", fieldtype: "Date", is_date: true },
  { fieldname: "base_grand_total", fieldtype: "Currency", can_aggregate: true },
  { fieldname: "customer", fieldtype: "Link", can_group: true },
];
const ctx = { fields: [fields, []] };

test("a DocType that can be submitted starts without its cancelled documents (critic 6 #3)", () => {
  assert.deepEqual(starting_filters({ is_submittable: 1 }), [NOT_CANCELLED]);
  assert.deepEqual(NOT_CANCELLED, ["docstatus", "!=", 2]);
  // one that cannot, a child table, or a meta not read: nothing
  assert.deepEqual(starting_filters({ is_submittable: 0 }), []);
  assert.deepEqual(starting_filters(null), []);
  // a child table's rows by their document's status, read from the document (critic 7 #3)
  const child = { is_submittable: 0, istable: 1 };
  assert.deepEqual(starting_filters(child, { is_submittable: 1 }), [
    PARENT_NOT_CANCELLED,
  ]);
  assert.deepEqual(PARENT_NOT_CANCELLED, ["parent.docstatus", "!=", 2]);
  assert.deepEqual(starting_filters(child, { is_submittable: 0 }), []);
  assert.deepEqual(starting_filters(child), []);
  assert.deepEqual(starting_filters({ is_submittable: 1, istable: 1 }), []);
  assert.deepEqual(
    docstatus_as_list(["parent.docstatus", "<", 2]),
    PARENT_NOT_CANCELLED
  );
  // each start is its own list: changing one leaves the next as it was
  starting_filters({ is_submittable: 1 })[0][2] = 1;
  assert.deepEqual(starting_filters({ is_submittable: 1 }), [
    ["docstatus", "!=", 2],
  ]);
});

test("a status compared as a number reads as the statuses it holds (critic 6 #40)", () => {
  // Desk's charts write "docstatus < 2": it opens as "not Cancelled"
  assert.deepEqual(docstatus_as_list(["docstatus", "<", 2]), [
    "docstatus",
    "!=",
    2,
  ]);
  assert.deepEqual(docstatus_as_list(["docstatus", "<=", "1"]), [
    "docstatus",
    "!=",
    2,
  ]);
  assert.deepEqual(docstatus_as_list(["docstatus", ">", 0]), [
    "docstatus",
    "!=",
    0,
  ]);
  assert.deepEqual(docstatus_as_list(["docstatus", ">=", 2]), [
    "docstatus",
    "=",
    2,
  ]);
  assert.deepEqual(docstatus_as_list(["docstatus", "<", 1]), [
    "docstatus",
    "=",
    0,
  ]);
  // a list, or another field, is as it was
  assert.deepEqual(docstatus_as_list(["docstatus", "=", 1]), [
    "docstatus",
    "=",
    1,
  ]);
  assert.deepEqual(docstatus_as_list(["grand_total", "<", 2]), [
    "grand_total",
    "<",
    2,
  ]);
  assert.deepEqual(filters_from_spec([["docstatus", "<", 2]]).filters, [
    ["docstatus", "!=", 2],
  ]);
});

test("a filter on the Count, then a value: the Count stays, and the spec is the one made the other way (critic 6 #1)", () => {
  const sum = with_id({
    kind: "field",
    aggregate: "Sum",
    field: "base_grand_total",
  });
  // the filter first, then the value
  let first = new_step(SI);
  first.group = [{ field: "customer" }];
  let { steps } = filter_result([first], ["count", ">", 20]);
  steps[0] = { ...steps[0], numbers: numbers_with(steps, 0, sum, ctx) };
  const a = to_spec(steps, 1, ctx);
  // the Count made the person's, the value, then the filter
  first = new_step(SI);
  first.group = [{ field: "customer" }];
  first.numbers = [{ kind: "field", aggregate: "Count", id: "count" }];
  first.numbers = numbers_with([first], 0, sum, ctx);
  const b = to_spec(filter_result([first], ["count", ">", 20]).steps, 1, ctx);
  assert.deepEqual(a, b);
  assert.deepEqual(
    a.metrics.map((m) => m.key),
    ["count", "sum_of_base_grand_total"]
  );
  assert.deepEqual(a.filters, [["count", ">", 20]]);
});
