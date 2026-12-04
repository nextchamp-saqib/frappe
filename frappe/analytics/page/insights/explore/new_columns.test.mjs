// node --test frappe/analytics/page/insights/explore/new_columns.test.mjs
import assert from "node:assert/strict";
import test from "node:test";

import {
  arithmetic_text,
  arithmetic_tokens,
  as_field,
  column_fieldtype,
  column_key,
  inner_function,
  names_of,
  of_parent,
  summary,
  users_of,
  why_not,
  without_column,
} from "./new_columns.js";
import {
  list_spec,
  new_step,
  steps_from_rows,
  steps_from_spec,
  to_spec,
} from "./state.js";

const FIELDS = {
  transaction_date: {
    fieldname: "transaction_date",
    label: "Date",
    fieldtype: "Date",
    kind: "date",
  },
  delivery_date: {
    fieldname: "delivery_date",
    label: "Delivery Date",
    fieldtype: "Date",
    kind: "date",
  },
  customer: {
    fieldname: "customer",
    label: "Customer",
    fieldtype: "Link",
    kind: "text",
  },
  sales_partner: {
    fieldname: "sales_partner",
    label: "Sales Partner",
    fieldtype: "Link",
    kind: "text",
  },
  base_grand_total: {
    fieldname: "base_grand_total",
    label: "Grand Total",
    fieldtype: "Currency",
    kind: "number",
  },
  base_net_total: {
    fieldname: "base_net_total",
    label: "Net Total",
    fieldtype: "Currency",
    kind: "number",
  },
};
const of = (n) => FIELDS[n] || null;
const label = (n) => of(n)?.label || n;

test("each kind names what it reads and says what it gives", () => {
  const days = {
    key: "d",
    label: "Days",
    days_between: ["transaction_date", "delivery_date"],
  };
  const partner = {
    key: "p",
    label: "Partner",
    first_set: ["sales_partner"],
    else: "Direct",
  };
  const tax = {
    key: "t",
    label: "Tax",
    arithmetic: "{base_grand_total} - {base_net_total}",
    format: "currency",
  };
  const market = {
    key: "m",
    label: "Market",
    if: [
      {
        when: [["customer.territory.parent_territory", "=", "India"]],
        then: "Domestic",
      },
    ],
    else: "Export",
  };
  const word = {
    key: "w",
    label: "Word",
    text: "customer",
    take: "first_word",
    case: "lower",
  };
  assert.deepEqual(names_of(days), ["transaction_date", "delivery_date"]);
  assert.deepEqual(names_of(tax), ["base_grand_total", "base_net_total"]);
  assert.deepEqual(names_of(market), ["customer.territory.parent_territory"]);
  assert.equal(summary(days, label), "Date to Delivery Date");
  assert.equal(summary(partner, label), "Sales Partner, else Direct");
  assert.equal(summary(tax, label), "Grand Total − Net Total");
  assert.equal(summary(market, label), "Domestic or Export");
  assert.equal(summary(word, label), "first word of Customer, lower case");
  assert.equal(column_fieldtype(days), "Int");
  assert.equal(column_fieldtype(tax), "Currency");
  assert.equal(column_fieldtype(partner, of), "Link");
  // an If's words are all it can give: a filter on it lists them (a Select's checklist)
  assert.equal(column_fieldtype(market), "Select");
  assert.equal(as_field(market).options, "Domestic\nExport");
  assert.equal(
    column_fieldtype({ ...market, if: [{ when: [], then: 1 }], else: 0 }),
    "Float"
  );
});

test("the arithmetic's chips and its text are one", () => {
  const text = "({grand_total} - {discount_amount}) * {conversion_rate}";
  assert.equal(arithmetic_text(arithmetic_tokens(text)), text);
});

test("a column that cannot be kept says why in words", () => {
  const base = { key: "x", label: "X" };
  assert.equal(why_not({ ...base, label: "" }, of), "Give the column a name.");
  assert.equal(
    why_not({ ...base, days_between: ["transaction_date", "customer"] }, of),
    "Days between: Customer is not a date."
  );
  assert.equal(
    why_not({ ...base, arithmetic: "{customer} * 2" }, of),
    "Customer is not a number."
  );
  assert.equal(
    why_not({ ...base, arithmetic: "{base_grand_total} -" }, of),
    "The formula ends with a sign: add a field."
  );
  assert.equal(
    why_not({ ...base, first_set: ["sales_partner", "delivery_date"] }, of),
    "First set: Sales Partner holds text and Delivery Date dates."
  );
  assert.equal(
    why_not({ ...base, text: "transaction_date" }, of),
    "Date is not text."
  );
  assert.equal(
    why_not(
      { ...base, if: [{ when: [["customer", "=", "A"]], then: "a" }], else: 1 },
      of
    ),
    "If: the cases give text and a number."
  );
  assert.equal(
    why_not(
      { ...base, days_between: ["transaction_date", "delivery_date"] },
      of
    ),
    ""
  );
});

test("removing a column names what rests on it, and takes it along", () => {
  const step = new_step({ type: "DocType", name: "Sales Order" });
  step.calculated = [
    as_field({
      key: "days",
      label: "Days",
      days_between: ["transaction_date", "delivery_date"],
    }),
    as_field({
      key: "late",
      label: "Late",
      if: [{ when: [["days", ">", 14]], then: "Late" }],
      else: "On time",
    }),
  ];
  step.group = [{ field: "late" }];
  step.filters = [
    ["customer", "=", "A"],
    ["days", ">", 3],
  ];
  step.joins = ["and", "and"];
  step.numbers = [
    {
      kind: "field",
      aggregate: "Average",
      field: "days",
      label: "Average of Days",
    },
  ];
  // each thing by its kind and its name: a column is never called a value (critic 7 #31)
  assert.deepEqual(users_of(step, "days"), [
    "the value Average of Days",
    "the filter on it",
    "the column Late",
  ]);
  // grouped in ranges, the grouping goes with it and is named
  const ranged = {
    ...step,
    calculated: [
      ...step.calculated,
      {
        fieldname: "days_range",
        label: "Days in ranges",
        ui: { of: "days", ranges: [[0, 9, "Short"]] },
      },
    ],
    group: [{ field: "days_range" }],
  };
  assert.equal(users_of(ranged, "days")[0], "the grouping by it");
  // a filter and an order on the ranges are named too, as they go with it
  const on_ranges = {
    ...ranged,
    filters: [["days_range", "=", "Short"]],
    joins: ["and"],
    sort: { by: "days_range", order: "asc" },
  };
  const said = users_of(on_ranges, "days");
  assert.ok(
    said.includes("the filter on it") && said.includes("the order by it"),
    said
  );
  const left = without_column(ranged, "days");
  assert.deepEqual(left.group, []);
  assert.deepEqual(left.calculated, []);
  // a value with no name of its own is named as the panel names it
  const unnamed = {
    ...step,
    numbers: [{ kind: "field", aggregate: "Average", field: "days" }],
  };
  const named = users_of(unnamed, "days", (n) => (n === "days" ? "Days" : n));
  assert.ok(
    /^the value \S/.test(named[0]) && named[0].includes("Days"),
    named[0]
  );
  const out = without_column(step, "days");
  assert.deepEqual(out.calculated, []);
  assert.deepEqual(out.group, []);
  assert.deepEqual(out.numbers, []);
  assert.deepEqual(out.filters, [["customer", "=", "A"]]);
});

test("a new column is a field: grouped by, it is written as the spec's calculated", () => {
  const step = new_step({ type: "DocType", name: "Sales Order" });
  const partner = {
    key: "partner",
    label: "Partner",
    first_set: ["sales_partner"],
    else: "Direct",
  };
  step.calculated = [as_field(partner, of)];
  step.group = [{ field: "partner" }];
  const spec = to_spec([step], 0, { fields: [[]] });
  assert.deepEqual(spec.calculated, [partner]);
  assert.deepEqual(spec.group_by, ["partner"]);
});

test("a new column's key is free of every name the step holds", () => {
  assert.equal(column_key("Days to delivery", new Set()), "days_to_delivery");
  assert.equal(column_key("Customer", new Set(["customer"])), "customer_2");
});

test("a new column of a result's rows is not opened: the Columns section makes them of a DocType's", () => {
  const text = { key: "s", label: "S", text: "status" };
  const count = { key: "n", label: "N", doctype: "ToDo", aggregate: "count" };
  assert.ok(
    steps_from_spec({
      version: 1,
      metrics: [count],
      calculated: [text],
      group_by: ["s"],
    })
  );
  const on_result = {
    version: 1,
    metrics: [{ key: "n", label: "N", step: "by status", aggregate: "count" }],
    calculated: [text],
    group_by: ["s"],
    steps: { "by status": { metrics: [count], group_by: ["status"] } },
  };
  assert.equal(steps_from_spec(on_result), null);
});

test("a function typed inside another is refused with what to do", () => {
  assert.equal(
    inner_function("days between"),
    'A column does one thing: make Days between its own column, then pick it here with "Field…".'
  );
  assert.equal(
    inner_function("IF("),
    'A column does one thing: make If its own column, then pick it here with "Field…".'
  );
  assert.equal(
    inner_function("lower"),
    'A column does one thing: make Text its own column, then pick it here with "Field…".'
  );
  assert.equal(inner_function("Grand"), "");
  assert.equal(inner_function(""), "");
});

test("a list's date by its grain is a list's column only: a grouped spec leaves it out", () => {
  const step = new_step({ type: "DocType", name: "Sales Invoice" });
  const month = {
    key: "m",
    label: "Month of Date",
    period: "posting_date",
    interval: "month",
  };
  const tax = { key: "t", label: "Tax", arithmetic: "{a} - {b}" };
  step.calculated = [as_field(month), as_field(tax)];
  step.group = [{ field: "status" }];
  const spec = to_spec([step], 0, { fields: [[]] });
  assert.deepEqual(spec.calculated, [tax]);
});

test("a list keeps its date with no period of its own, so a dashboard's period reaches it", () => {
  const rows = {
    version: 1,
    source: { doctype: "ToDo" },
    columns: ["name"],
    date_field: "date",
  };
  assert.equal(list_spec(steps_from_rows(rows), 0, null).date_field, "date");
  // saved from Explore with no period: its date is the source's usual one
  const step = new_step({ type: "DocType", name: "Sales Order" });
  const fields = [
    [{ fieldname: "transaction_date", fieldtype: "Date", is_date: true }],
  ];
  const out = list_spec([step], 0, ["name"], { fields });
  assert.equal(out.date_field, "transaction_date");
  assert.equal(out.time, undefined);
});

test("a column of the rows' document only is not added up over its rows (Links.of_parent)", () => {
  const twice = {
    key: "twice",
    label: "Twice",
    arithmetic: "{parent.grand_total} * 2",
  };
  const earlier = { twice: { fieldname: "twice", column: twice } };
  const field_of = (n) => earlier[n] || null;
  assert.equal(of_parent(twice, field_of), true);
  // through a Link of the document, and through an earlier column of it
  assert.equal(
    of_parent({ key: "c", text: "parent.customer.territory" }, field_of),
    true
  );
  assert.equal(
    of_parent({ key: "a", arithmetic: "{twice} + 1" }, field_of),
    true
  );
  assert.equal(
    of_parent(
      {
        key: "r",
        if: [{ when: [["parent.is_return", "=", 1]], then: 1 }],
        else: 0,
      },
      field_of
    ),
    true
  );
  // a column that reads the row's own value is the row's
  assert.equal(
    of_parent(
      { key: "s", arithmetic: "{amount} / {parent.grand_total}" },
      field_of
    ),
    false
  );
  assert.equal(
    of_parent({ key: "q", arithmetic: "{qty} * 2" }, field_of),
    false
  );
  // a column that reads nothing is the same on every row, not the document's
  assert.equal(of_parent({ key: "k", arithmetic: "1" }, field_of), false);
});
