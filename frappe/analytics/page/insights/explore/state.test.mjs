// node --test frappe/analytics/page/insights/explore/state.test.mjs
import assert from "node:assert/strict";
import test from "node:test";

import { resting_on } from "./formula.js";
import {
  as_formula,
  keep_filters,
  condition_of_range,
  key_of,
  list_filters,
  mode,
  new_step,
  range_as_filter,
  range_of_condition,
  rows_time,
  same_work,
  result_name,
  steps_for,
  steps_from_spec,
  to_spec,
  metric_unit,
} from "./state.js";

const SI = { type: "DocType", name: "Sales Invoice" };
const fields = [
  { fieldname: "posting_date", fieldtype: "Date", is_date: true },
  { fieldname: "grand_total", fieldtype: "Currency", can_aggregate: true },
  { fieldname: "customer", fieldtype: "Link", can_group: true },
];
const ctx = { fields: [fields, []] };
const NET_SALES = () => ({
  doctype: "Sales Invoice",
  date_field: "posting_date",
});

test("rows until a group or a number", () => {
  const s = new_step(SI);
  assert.equal(mode(s), "rows");
  s.numbers = [{ kind: "field", aggregate: "Count" }];
  assert.equal(mode(s), "number");
  s.group = [{ field: "customer" }];
  assert.equal(mode(s), "grouped");
});

test("a key is made as the spec makes it", () => {
  // the same as frappe.analytics.spec.key_of
  assert.equal(key_of("Net Sales"), "net_sales");
  assert.equal(
    key_of("Sum of Grand Total: % change"),
    "sum_of_grand_total_change"
  );
  assert.equal(key_of("2026 sales"), "v_2026_sales");
  assert.equal(key_of("…"), "value");
});

test("a grouped step counts, and a date with a month is the time axis", () => {
  const s = new_step(SI);
  s.group = [
    { field: "posting_date", interval: "Monthly" },
    { field: "customer" },
  ];
  s.filters = [["docstatus", "=", 1]];
  const spec = to_spec([s], 0, ctx);
  assert.deepEqual(spec, {
    version: 1,
    metrics: [
      {
        key: "count",
        label: "Count",
        doctype: "Sales Invoice",
        aggregate: "count",
        date_field: "posting_date",
      },
    ],
    time: { interval: "month" },
    group_by: ["customer"],
    filters: [["docstatus", "=", 1]],
  });
});

test("only where, and a ratio as a formula with its own parts, by key", () => {
  const s = new_step(SI);
  s.group = [{ field: "customer" }];
  s.numbers = [
    {
      kind: "formula",
      tokens: [
        { part: 0 },
        { op: "*" },
        { n: "100" },
        { op: "/" },
        { part: 1 },
      ],
      parts: [
        { kind: "field", aggregate: "Count", where: [["status", "=", "Paid"]] },
        { kind: "field", aggregate: "Count" },
      ],
      label: "Paid share",
    },
    { kind: "field", aggregate: "Sum", field: "grand_total" },
  ];
  const [ratio, sum] = to_spec([s], 0, ctx).metrics;
  assert.equal(ratio.type, undefined);
  // a ratio is a number until the person picks Percent, "× 100" or not (ticket 215)
  assert.equal(ratio.format, "number");
  assert.deepEqual(
    ratio.parts.map((p) => p.key),
    ["paid_share_1", "paid_share_2"]
  );
  assert.deepEqual(ratio.parts[0].filters, [["status", "=", "Paid"]]);
  assert.equal(ratio.formula, "{paid_share_1} * 100 / {paid_share_2}");
  assert.equal(sum.label, "Sum of grand_total");
  assert.equal(sum.key, "sum_of_grand_total");
  assert.equal(sum.aggregate, "sum");
  assert.equal(sum.format, "currency");
});

test("a later step reads the earlier result as a step of the spec, by its trail", () => {
  const first = new_step(SI);
  first.group = [{ field: "customer" }];
  first.numbers = [{ kind: "field", aggregate: "Sum", field: "grand_total" }];
  const second = new_step({ type: "Result" });
  second.numbers = [
    { kind: "field", aggregate: "Average", field: "sum_of_grand_total" },
  ];
  const steps = [first, second];
  const name = result_name(steps, 0, ctx);
  assert.equal(name, "Sales Invoice › by customer");
  const spec = to_spec(steps, 1, ctx);
  assert.deepEqual(spec.metrics[0], {
    key: "average_of_sum_of_grand_total",
    label: "Average of sum_of_grand_total",
    step: name,
    aggregate: "avg",
    field: "sum_of_grand_total",
  });
  assert.deepEqual(Object.keys(spec.steps), [name]);
  // a step of a spec has no version and no steps of its own
  assert.deepEqual(spec.steps[name], {
    metrics: [
      {
        key: "sum_of_grand_total",
        label: "Sum of grand_total",
        doctype: "Sales Invoice",
        aggregate: "sum",
        field: "grand_total",
        date_field: "posting_date",
        format: "currency",
      },
    ],
    group_by: ["customer"],
  });
  assert.deepEqual(steps_for(steps, 1, ctx), spec.steps);
  // and back: the step before, then the step on its result
  const back = steps_from_spec(spec);
  assert.equal(back.length, 2);
  assert.deepEqual(back[0].group, [{ field: "customer" }]);
  assert.equal(back[1].source.type, "Result");
  assert.deepEqual(to_spec(back, 1, ctx), spec);
});

test("a long trail is cut to a step name the spec takes", () => {
  const first = new_step({ ...SI, label: "x".repeat(200) });
  first.group = [{ field: "customer" }];
  const name = result_name([first], 0, ctx);
  assert.ok(name.length <= 140);
  assert.ok(name.endsWith(" (1)"));
});

test("a saved metric by month opens as a group on its date field", () => {
  const spec = {
    version: 1,
    metrics: [{ metric: "Net Sales" }],
    time: { interval: "month", range: { calendar: "current", unit: "year" } },
    filters: [["company", "=", "Kaveri Traders"]],
  };
  const steps = steps_from_spec(spec, NET_SALES);
  assert.equal(steps.length, 1);
  assert.deepEqual(steps[0].source, SI);
  assert.deepEqual(steps[0].group, [
    { field: "posting_date", interval: "Monthly" },
  ]);
  assert.deepEqual(
    steps[0].numbers.map(({ id, ...n }) => n),
    [{ kind: "saved", name: "Net Sales" }]
  );
  // the time range is the step's period, not a filter: a dashboard's period takes its place
  assert.deepEqual(steps[0].filters, [["company", "=", "Kaveri Traders"]]);
  assert.deepEqual(steps[0].range, { calendar: "current", unit: "year" });
  const again = to_spec(steps, 0, ctx);
  assert.deepEqual(again.metrics, [{ metric: "Net Sales" }]);
  assert.deepEqual(again.time, {
    interval: "month",
    range: { calendar: "current", unit: "year" },
  });
  // saved metrics of two DocTypes (choice 6): the step reads the first's, by its date, and each
  // metric keeps its own
  const two = (n) =>
    n === "A"
      ? { doctype: "Sales Invoice", date_field: "posting_date" }
      : { doctype: "Sales Order", date_field: "transaction_date" };
  const both = {
    version: 1,
    metrics: [{ metric: "A" }, { metric: "B" }],
    time: { interval: "month" },
  };
  const opened = steps_from_spec(both, two);
  assert.deepEqual(opened[0].source, SI);
  assert.deepEqual(opened[0].group, [
    { field: "posting_date", interval: "Monthly" },
  ]);
  assert.deepEqual(to_spec(opened, 0, ctx), both);
});

test("a value of another DocType keeps its DocType and its own date (choice 6)", () => {
  const spec = {
    version: 1,
    metrics: [
      {
        key: "invoices",
        label: "Invoices",
        doctype: "Sales Invoice",
        aggregate: "count",
        date_field: "posting_date",
      },
      {
        key: "orders",
        label: "Orders",
        doctype: "Sales Order",
        aggregate: "count",
        date_field: "transaction_date",
      },
    ],
    time: { interval: "month" },
  };
  const steps = steps_from_spec(spec);
  assert.deepEqual(steps[0].source, SI);
  assert.equal(steps[0].numbers[0].doctype, undefined);
  assert.equal(steps[0].numbers[1].doctype, "Sales Order");
  assert.equal(steps[0].numbers[1].date_field, "transaction_date");
  assert.deepEqual(to_spec(steps, 0, ctx), spec);
  // a step's result beside a DocType stays the engine's
  assert.equal(
    steps_from_spec({
      version: 1,
      metrics: [
        { key: "a", label: "A", doctype: "Sales Invoice", aggregate: "count" },
        { key: "b", label: "B", step: "s", aggregate: "count" },
      ],
      steps: {
        s: {
          metrics: [
            { key: "x", label: "X", doctype: "Customer", aggregate: "count" },
          ],
        },
      },
    }),
    null
  );
});

test("a value of another Dataset opens as a value of another DocType does (ticket 238)", () => {
  // Tickets of one source beside Net Sales of another, grouped by a field both reach
  const spec = {
    version: 1,
    metrics: [
      {
        key: "tickets",
        label: "Tickets",
        dataset: "Tickets (Desk)",
        aggregate: "count",
      },
      {
        key: "net_sales",
        label: "Net Sales",
        dataset: "Sales Invoice (ERP)",
        aggregate: "sum",
        field: "net_total",
        date_field: "posting_date",
      },
    ],
    group_by: ["customer.customer_group"],
  };
  const steps = steps_from_spec(spec);
  assert.deepEqual(steps[0].source, {
    type: "Dataset",
    name: "Tickets (Desk)",
  });
  assert.equal(steps[0].numbers[0].dataset, undefined);
  assert.equal(steps[0].numbers[1].dataset, "Sales Invoice (ERP)");
  assert.equal(steps[0].numbers[1].date_field, "posting_date");
  assert.deepEqual(steps[0].group, [{ field: "customer.customer_group" }]);
  assert.deepEqual(to_spec(steps, 0, { fields: [[], []] }), spec);
  // a saved Metric of another Dataset, beside the step's own
  const info = (n) =>
    n === "Net Sales (ERP)"
      ? { dataset: "Sales Invoice (ERP)", date_field: "posting_date" }
      : null;
  const saved = {
    version: 1,
    metrics: [
      {
        key: "tickets",
        label: "Tickets",
        dataset: "Tickets (Desk)",
        aggregate: "count",
      },
      { metric: "Net Sales (ERP)" },
    ],
    group_by: ["customer.customer_group"],
  };
  const opened = steps_from_spec(saved, info);
  assert.deepEqual(opened[0].source, {
    type: "Dataset",
    name: "Tickets (Desk)",
  });
  assert.deepEqual(
    opened[0].numbers.map((n) => n.kind),
    ["field", "saved"]
  );
  assert.deepEqual(to_spec(opened, 0, { fields: [[], []] }), saved);
  // a child table's value beside its step stays read only
  assert.equal(
    steps_from_spec({
      version: 1,
      metrics: [
        { key: "a", label: "A", dataset: "Tickets (Desk)", aggregate: "count" },
        {
          key: "b",
          label: "B",
          doctype: "Sales Invoice Item",
          parent_doctype: "Sales Invoice",
          aggregate: "count",
        },
      ],
    }),
    null
  );
});

test("a range the date filter cannot show is kept as it came", () => {
  const spec = {
    version: 1,
    metrics: [{ metric: "Net Sales" }],
    time: { interval: "month", range: { last: 1, unit: "year" } },
  };
  const steps = steps_from_spec(spec, NET_SALES);
  assert.deepEqual(steps[0].filters, []);
  assert.deepEqual(steps[0].range, { last: 1, unit: "year" });
  assert.deepEqual(to_spec(steps, 0, ctx), spec);
});

test("a Number card compares the last period; the spec holds only its interval", () => {
  const s = new_step(SI);
  s.numbers = [{ kind: "saved", name: "Net Sales" }];
  s.compare = "Monthly";
  const spec = to_spec([s], 0, ctx);
  assert.deepEqual(spec.time, { interval: "month" });
  assert.equal(spec.compare_to_date, undefined);
  // reopened as a Number card it compares; as another chart it is a line over months
  const number = steps_from_spec(spec, NET_SALES, { chart_type: "Number" });
  assert.equal(number[0].compare, "Monthly");
  assert.deepEqual(number[0].group, []);
  const line = steps_from_spec(spec, NET_SALES, { chart_type: "Line" });
  assert.equal(line[0].compare, null);
  assert.deepEqual(line[0].group, [
    { field: "posting_date", interval: "Monthly" },
  ]);
});
// ---------------------------------------------------------------------------
// Links

import {
  distinct_labels,
  linked_field,
  plural,
  related_column,
  related_label,
  related_names,
  related_where,
  free_related_key,
  rows_of_related,
  short_label,
  source_of,
  rows_args,
} from "./state.js";

test("a field of a linked record keeps its path, and reads as one", () => {
  const f = linked_field(
    "customer.customer_group",
    ["Customer", "Customer Group"],
    {
      fieldname: "parent_customer_group",
      label: "Parent Customer Group",
      fieldtype: "Link",
      options: "Customer Group",
      can_group: true,
    }
  );
  assert.equal(f.fieldname, "customer.customer_group.parent_customer_group");
  assert.equal(f.label, "Customer › Customer Group › Parent Customer Group");
  assert.equal(f.via, "customer.customer_group");
  assert.equal(short_label(f.label), "Customer Group › Parent Customer Group");
  assert.equal(short_label("Customer › Territory"), "Customer › Territory");
});

test("two fields of one label are told apart", () => {
  const out = distinct_labels([
    { fieldname: "grand_total", label: "Grand Total" },
    { fieldname: "base_grand_total", label: "Grand Total" },
    { fieldname: "territory", label: "Territory" },
    { fieldname: "customer.territory", label: "Customer › Territory" },
  ]);
  assert.deepEqual(
    out.map((f) => f.label),
    [
      "Grand Total",
      "Grand Total (Company Currency)",
      "Territory",
      "Customer › Territory",
    ]
  );
});

test("related records are named as a list", () => {
  assert.equal(plural("Payment Entry"), "Payment Entries");
  assert.equal(plural("Sales Invoice"), "Sales Invoices");
  assert.equal(plural("Address"), "Addresses");
  assert.equal(plural("Items"), "Items");
  const names = related_names([
    {
      doctype: "Sales Invoice Item",
      label: "Items",
      link_field: "parent",
      kind: "child",
    },
    {
      doctype: "Sales Invoice",
      label: "Sales Invoice",
      link_field: "customer",
      link_label: "Customer",
      kind: "link",
    },
    {
      doctype: "Sales Invoice",
      label: "Sales Invoice",
      link_field: "return_against",
      link_label: "Return Against",
      kind: "link",
    },
  ]).map((r) => r.name);
  // a list is named by its DocType
  assert.deepEqual(names, [
    "Items",
    "Sales Invoice (Customer)",
    "Sales Invoice (Return Against)",
  ]);
});

test("a value from related records is a new column in the engine's words", () => {
  const entry = {
    doctype: "Sales Invoice",
    link_field: "customer",
    kind: "link",
    name: "Sales Invoice",
  };
  const c = related_column({
    entry,
    via: "customer",
    via_label: "Customer",
    how: "First",
    field: "posting_date",
    field_label: "Posting Date",
    field_type: "Date",
    filters: [["docstatus", "=", 1]],
  });
  assert.equal(c.label, "Customer › Sales Invoice: Minimum of Posting Date");
  assert.equal(c.fieldtype, "Date");
  assert.deepEqual(c.related, {
    doctype: "Sales Invoice",
    link_field: "customer",
    via: "customer",
    aggregate: "min",
    field: "posting_date",
    filters: [["docstatus", "=", 1]],
  });
  const count = related_column({
    entry: {
      ...entry,
      doctype: "Payment Entry",
      link_field: "party",
      name: "Payment Entry",
    },
  });
  assert.equal(count.label, "Payment Entry: Count");
  assert.equal(count.fieldtype, "Int");
  assert.equal(count.related.field, undefined);
  assert.equal(
    related_label({ name: "Items", how: "Sum", field_label: "Amount" }),
    "Items: Sum of Amount"
  );
});

test("a related value goes in the spec's related, without the screen's words", () => {
  const s = new_step({ type: "DocType", name: "Customer" });
  s.calculated = [
    related_column({
      entry: {
        doctype: "Payment Entry",
        link_field: "party",
        kind: "link",
        name: "Payment Entries",
      },
    }),
  ];
  s.group = [{ field: "territory" }];
  s.numbers = [
    { kind: "field", aggregate: "Sum", field: "payment_entries_count" },
  ];
  const spec = to_spec([s], 0, { fields: [[]] });
  assert.deepEqual(spec.related, [
    {
      key: "payment_entries_count",
      label: "Payment Entries: Count",
      doctype: "Payment Entry",
      link_field: "party",
      aggregate: "count",
    },
  ]);
  s.group = [];
  s.numbers = [];
  const args = rows_args([s], 0, ["name"]);
  assert.deepEqual(args.related, spec.related);
  // reopened, it is the same column
  const back = steps_from_spec({
    ...spec,
    metrics: [
      { key: "n", label: "N", doctype: "Customer", aggregate: "count" },
    ],
  });
  assert.deepEqual(back[0].calculated[0].related, s.calculated[0].related);
  assert.equal(back[0].calculated[0].fieldname, "payment_entries_count");
});

test("which of them: a related value's conditions are in its name after a comma, its key stays, and it reopens the same", () => {
  const entry = { dataset: "Bills", link_field: "account", name: "Bills" };
  const paid = related_column({
    entry,
    filters: [["status", "=", "Paid"]],
    where_words: "Status is Paid",
  });
  assert.equal(paid.label, "Bills: Count, Status is Paid");
  assert.deepEqual(paid.related, {
    dataset: "Bills",
    link_field: "account",
    aggregate: "count",
    filters: [["status", "=", "Paid"]],
  });
  // a second condition, then none: the key stays, the name follows
  const two = related_where(
    paid,
    [...paid.related.filters, ["amount", ">", 100]],
    "Status is Paid and Amount more than 100"
  );
  assert.equal(two.fieldname, paid.fieldname);
  assert.equal(
    two.label,
    "Bills: Count, Status is Paid and Amount more than 100"
  );
  const all = related_where(two, [], "");
  assert.equal(all.label, "Bills: Count");
  assert.equal(all.related.filters, undefined);
  // saved and opened again, it is the same column, and its conditions change its name still
  const s = new_step({ type: "Dataset", name: "Accounts" });
  s.calculated = [paid];
  s.group = [{ field: paid.fieldname }];
  const spec = to_spec([s], 0, { fields: [[]] });
  assert.deepEqual(spec.related[0].filters, [["status", "=", "Paid"]]);
  const back = steps_from_spec(spec);
  assert.deepEqual(back[0].calculated[0].related, paid.related);
  assert.equal(back[0].calculated[0].label, "Bills: Count, Status is Paid");
  const changed = related_where(
    back[0].calculated[0],
    [["status", "=", "Unpaid"]],
    "Status is Unpaid"
  );
  assert.equal(changed.label, "Bills: Count, Status is Unpaid");
  // one the person named keeps its name, however often its conditions change
  const named = related_column({ entry, label: "Paid bills" });
  const once = related_where(
    named,
    [["status", "=", "Paid"]],
    "Status is Paid"
  );
  assert.equal(once.label, "Paid bills");
  assert.equal(
    related_where(once, [["status", "=", "Unpaid"]], "Status is Unpaid").label,
    "Paid bills"
  );
  // a new pick of All of them beside the value made Paid takes a key of its own; the same pick
  // again is that column
  const made_paid = related_where(
    related_column({ entry }),
    [["status", "=", "Paid"]],
    "Status is Paid"
  );
  const fresh = related_column({ entry });
  assert.equal(fresh.fieldname, made_paid.fieldname);
  assert.equal(
    free_related_key(fresh, [made_paid]).fieldname,
    `${fresh.fieldname}_2`
  );
  assert.equal(free_related_key(made_paid, [made_paid]), made_paid);
});

test("rows of related records: the filters move onto the record the rows belong to", () => {
  const si = { type: "DocType", name: "Sales Invoice" };
  const items = rows_of_related(
    si,
    {
      doctype: "Sales Invoice Item",
      label: "Items",
      link_field: "parent",
      kind: "child",
    },
    [
      ["status", "=", "Paid"],
      ["name", "in", ["A", "B"]],
    ]
  );
  assert.equal(items.source.label, "Items of Sales Invoice");
  assert.equal(items.source.parent_doctype, "Sales Invoice");
  assert.deepEqual(items.filters, [
    ["parent.status", "=", "Paid"],
    ["parent", "in", ["A", "B"]],
  ]);
  const step = new_step(items.source);
  assert.deepEqual(source_of([step], 0), {
    doctype: "Sales Invoice Item",
    parent_doctype: "Sales Invoice",
  });

  const invoices = rows_of_related(
    { type: "DocType", name: "Customer" },
    {
      doctype: "Sales Invoice",
      label: "Sales Invoice",
      link_field: "customer",
      kind: "link",
    },
    [["territory", "=", "North India"]]
  );
  assert.equal(invoices.source.label, "Sales Invoices of Customer");
  assert.deepEqual(invoices.filters, [
    ["customer.territory", "=", "North India"],
    ["customer", "is", "set"],
  ]);
  const dynamic = rows_of_related(
    si,
    {
      doctype: "Payment Entry Reference",
      label: "Payment Entry Reference",
      link_field: "reference_name",
      kind: "dynamic",
    },
    [["status", "=", "Paid"]]
  );
  assert.equal(dynamic.dropped, 1);
  assert.deepEqual(dynamic.filters, []);
});

test("a step with linked fields and related columns survives a save and a reopen", () => {
  const s = new_step(SI);
  s.linked = [
    {
      fieldname: "customer.customer_group.parent_customer_group",
      label: "Customer › Customer Group › Parent Customer Group",
      fieldtype: "Link",
    },
  ];
  s.calculated = [
    related_column({
      entry: {
        doctype: "Payment Entry",
        link_field: "party",
        kind: "link",
        name: "Payment Entries",
      },
    }),
  ];
  s.group = [{ field: "customer.customer_group.parent_customer_group" }];
  const saved = JSON.parse(JSON.stringify([s]));
  assert.deepEqual(to_spec(saved, 0, ctx), to_spec([s], 0, ctx));
  assert.equal(
    saved[0].linked[0].label,
    "Customer › Customer Group › Parent Customer Group"
  );
});

import { related_cut } from "./state.js";

test("related lists: the rest, in name order, waits behind All", () => {
  const r = (kind, doctype) => ({ kind, doctype });
  const list = [
    r("child", "Party Account"),
    r("child", "Sales Team"),
    r("dynamic", "Quotation"),
    r("link", "Sales Order"),
    r("link", "Sales Invoice"),
    r("dynamic", "Payment Entry"),
    r("link", "Project"),
    r("dynamic", "Advance Payment Ledger Entry"),
    r("dynamic", "Appointment"),
    r("link", "Asset"),
    r("dynamic", "Bank Transaction"),
  ];
  assert.equal(related_cut(list), 7);
  assert.equal(related_cut(list.slice(0, 5)), 5);
});

// ---------------------------------------------------------------------------
// Show as, Custom Expression, Filters after counting, Group By in ranges

import {
  add_after,
  after_close,
  holds_filter,
  count_result,
  filter_result,
  keep_for_source,
  one_per_row,
  offers_next,
  is_empty_step,
  is_filter_step,
  number_label,
  number_labels,
  later_gone,
  other_after,
  range_words,
  takes_show,
  reads_groups,
  steps_after_gone,
  in_engine,
  ranges_column,
  shown_label,
  value_label,
} from "./state.js";

test("Show as goes on the metric, only with a time axis for a change", () => {
  const s = new_step(SI);
  s.group = [{ field: "posting_date", interval: "Monthly" }];
  s.numbers = [
    {
      kind: "field",
      aggregate: "Sum",
      field: "grand_total",
      show_as: "percent_change",
    },
    { kind: "field", aggregate: "Sum", field: "grand_total" },
  ];
  const spec = to_spec([s], 0, ctx);
  assert.equal(spec.metrics[0].show_as, "percent_change");
  assert.equal(spec.metrics[1].show_as, undefined);
  // two columns, two keys
  assert.deepEqual(
    spec.metrics.map((m) => m.key),
    ["sum_of_grand_total_change", "sum_of_grand_total"]
  );
  // an added column says what it shows, so it differs from the value it was added beside
  assert.deepEqual(number_labels(s), [
    "Sum of grand_total: % change",
    "Sum of grand_total",
  ]);
  assert.equal(value_label(s.numbers[0]), "Sum of grand_total");
  assert.equal(
    shown_label("Sum of grand_total", "percent_change", "Monthly"),
    "Sum of grand_total: % change from the month before"
  );
  const back = steps_from_spec(spec);
  assert.equal(back[0].numbers[0].show_as, "percent_change");
  assert.equal(back[0].numbers[0].label, undefined);
  assert.deepEqual(to_spec(back, 0, ctx), spec);
  // no date in Group By: a change is not sent, a running total is
  s.group = [{ field: "customer" }];
  s.numbers[0].show_as = "change";
  s.numbers[1].show_as = "running_total";
  const plain = to_spec([s], 0, ctx);
  assert.equal(plain.metrics[0].show_as, undefined);
  assert.equal(plain.metrics[1].show_as, "running_total");
});

test("two numbers of one label get two keys", () => {
  const s = new_step(SI);
  s.group = [{ field: "customer" }];
  s.numbers = [
    { kind: "field", aggregate: "Count" },
    { kind: "field", aggregate: "Count" },
  ];
  const spec = to_spec([s], 0, ctx);
  assert.deepEqual(
    spec.metrics.map((m) => [m.key, m.label]),
    [
      ["count", "Count"],
      ["count_2", "Count (2)"],
    ]
  );
});

test("a sort by a number's label is sent by its key; a limit sorts by the first number", () => {
  const s = new_step(SI);
  s.group = [{ field: "customer" }];
  s.numbers = [{ kind: "field", aggregate: "Sum", field: "grand_total" }];
  s.sort = { by: "Sum of grand_total", order: "desc" };
  assert.deepEqual(to_spec([s], 0, ctx).order_by, [
    { by: "sum_of_grand_total", order: "desc" },
  ]);
  s.sort = { by: "customer", order: "asc" };
  assert.deepEqual(to_spec([s], 0, ctx).order_by, [
    { by: "customer", order: "asc" },
  ]);
  s.sort = null;
  s.limit = 10;
  const spec = to_spec([s], 0, ctx);
  assert.equal(spec.limit, 10);
  assert.deepEqual(spec.order_by, [
    { by: "sum_of_grand_total", order: "desc" },
  ]);
  const back = steps_from_spec(spec);
  assert.deepEqual(back[0].sort, { by: "sum_of_grand_total", order: "desc" });
  assert.equal(back[0].limit, 10);
});

test("My order writes the group's values, the rest A to Z; the rest as Other only with a limit", () => {
  const s = new_step(SI);
  s.group = [{ field: "customer" }];
  s.sort = { by: "customer", values: ["B", "A"] };
  assert.deepEqual(to_spec([s], 0, ctx).order_by, [
    { by: "customer", values: ["B", "A"] },
  ]);
  s.other = true;
  assert.equal(to_spec([s], 0, ctx).other, undefined);
  s.limit = 5;
  const spec = to_spec([s], 0, ctx);
  assert.equal(spec.limit, 5);
  assert.equal(spec.other, true);
  // a second grouping added after: the switch stays, the spec no longer asks for it
  s.group = [{ field: "customer" }, { field: "territory" }];
  assert.equal(to_spec([s], 0, ctx).other, undefined);
  s.group = [{ field: "customer" }];
  s.other = false;
  assert.equal(to_spec([s], 0, ctx).other, undefined);
});

test("a formula names the chart's values as chips; a rename follows, the unit follows the formula (choice 13)", () => {
  const s = new_step(SI);
  s.group = [{ field: "posting_date", interval: "Monthly" }];
  s.numbers = [
    {
      kind: "field",
      aggregate: "Sum",
      field: "grand_total",
      label: "Billed",
      id: "a",
    },
    {
      kind: "field",
      aggregate: "Sum",
      field: "grand_total",
      label: "Grand",
      id: "b",
    },
    {
      kind: "formula",
      id: "c",
      label: "Tax",
      tokens: [{ v: "a" }, { op: "-" }, { v: "b" }],
    },
  ];
  const tax = to_spec([s], 0, ctx).metrics[2];
  // a difference of amounts is an amount
  assert.deepEqual(tax, {
    key: "tax",
    label: "Tax",
    formula: "{billed} - {grand}",
    format: "currency",
    precision: 2,
  });
  // a renamed value is renamed in the formula: it names the value, not its words
  s.numbers[0] = { ...s.numbers[0], label: "Invoiced" };
  assert.equal(to_spec([s], 0, ctx).metrics[2].formula, "{invoiced} - {grand}");
  // a ratio of them is a number; the person's pick of unit stays
  s.numbers[2] = {
    ...s.numbers[2],
    tokens: [{ v: "a" }, { op: "/" }, { v: "b" }],
  };
  assert.equal(to_spec([s], 0, ctx).metrics[2].format, "number");
  s.numbers[2].format = "percent";
  assert.equal(to_spec([s], 0, ctx).metrics[2].format, "percent");
  // and back: the formula reads its values by id again, its own unit not kept as a pick
  const back = steps_from_spec(to_spec([s], 0, ctx));
  const f = back[0].numbers[2];
  assert.equal(f.kind, "formula");
  assert.deepEqual(f.tokens, [
    { v: back[0].numbers[0].id },
    { op: "/" },
    { v: back[0].numbers[1].id },
  ]);
  assert.equal(f.format, "percent");
  s.numbers[2].format = undefined;
  assert.equal(
    steps_from_spec(to_spec([s], 0, ctx))[0].numbers[2].format,
    undefined
  );
});

test("a custom expression of a kept draft reads as a formula of two parts", () => {
  const old = {
    kind: "field",
    aggregate: "Sum",
    field: "grand_total",
    divide_by: { kind: "field", aggregate: "Count" },
    percent: true,
    label: "Share",
  };
  const n = as_formula(old);
  assert.equal(n.kind, "formula");
  assert.deepEqual(n.tokens, [{ part: 0 }, { op: "/" }, { part: 1 }]);
  assert.deepEqual(n.parts, [
    { kind: "field", aggregate: "Sum", field: "grand_total" },
    { kind: "field", aggregate: "Count" },
  ]);
  // its "percent" is the unit now, which shows the fraction as a percent (ticket 215)
  assert.equal(n.format, "percent");
  assert.equal(as_formula({ kind: "field", aggregate: "Count" }).kind, "field");
  // a formula over a part that is a step is not the builder's
  assert.equal(
    steps_from_spec({
      version: 1,
      metrics: [
        {
          key: "r",
          label: "R",
          formula: "{a} / {b}",
          parts: [
            { key: "a", step: "x", aggregate: "count" },
            { key: "b", doctype: "Sales Invoice", aggregate: "count" },
          ],
        },
      ],
    }),
    null
  );
});
test("Filters after counting: a step on the result, its filter on the result's column", () => {
  const first = new_step(SI);
  first.group = [{ field: "customer" }];
  const { steps, at } = add_after([first], "filters");
  assert.equal(at, 1);
  assert.equal(steps[1].source.type, "Result");
  assert.deepEqual(steps[1].shows, ["filters"]);
  steps[1].filters = [["count", ">", 20]];
  assert.equal(mode(steps[1]), "rows");
  assert.equal(is_filter_step(steps[1]), true);
  const args = rows_args(steps, 1, ["customer", "count"], ctx);
  assert.deepEqual(args.source, { step: "Sales Invoice › by customer" });
  assert.deepEqual(args.filters, [["count", ">", 20]]);
  assert.deepEqual(Object.keys(args.steps), ["Sales Invoice › by customer"]);
  // Group By after it groups the filtered rows in the same step
  const again = add_after(steps, "group");
  assert.equal(again.at, 1);
  assert.deepEqual(again.steps[1].shows, ["filters", "group"]);
});

test("call 6: Filters after counting is saved as the earlier rows read again, and reopens as it was", () => {
  const first = new_step(SI);
  first.group = [
    { field: "posting_date", interval: "Monthly" },
    { field: "customer" },
  ];
  first.numbers = [{ kind: "field", aggregate: "Sum", field: "grand_total" }];
  const later = new_step({ type: "Result" });
  later.filters = [["sum_of_grand_total", ">", 1000]];
  later.shows = ["filters"];
  const steps = [first, later];
  const spec = to_spec(steps, 1, ctx);
  const name = "Sales Invoice › by posting_date, customer";
  assert.deepEqual(spec.metrics, [
    {
      key: "sum_of_grand_total",
      label: "Sum of grand_total",
      aggregate: "max",
      step: name,
      field: "sum_of_grand_total",
      format: "currency",
    },
  ]);
  // grouped by the earlier groups, its period first: one row in, one row out
  assert.deepEqual(spec.group_by, ["period", "customer"]);
  assert.deepEqual(spec.filters, [["sum_of_grand_total", ">", 1000]]);
  assert.deepEqual(Object.keys(spec.steps), [name]);
  const back = steps_from_spec(spec);
  assert.equal(back.length, 2);
  assert.deepEqual(back[1].filters, later.filters);
  assert.deepEqual(back[1].numbers, []);
  assert.deepEqual(back[1].group, []);
  assert.deepEqual(to_spec(back, 1, ctx), spec);
});

test("critic 4 F-1: a filter on a result takes the first N and the rest from the groups it keeps", () => {
  const first = new_step(SI);
  first.group = [{ field: "customer" }];
  first.sort = { by: "count", order: "desc" };
  first.limit = 10;
  first.other = true;
  const later = new_step({ type: "Result" });
  later.filters = [["count", ">", 50]];
  later.shows = ["filters"];
  const steps = [first, later];
  assert.equal(takes_show(steps, 1), true);
  assert.equal(other_after(steps, 0, ["Count"]), "");
  const spec = to_spec(steps, 1, ctx);
  const name = "Sales Invoice › by customer";
  // the step read has neither its first N nor Other: Other is no customer
  assert.equal(spec.steps[name].limit, undefined);
  assert.equal(spec.steps[name].other, undefined);
  // the step that filters takes them, and adds the rest's counts up
  assert.equal(spec.limit, 10);
  assert.equal(spec.other, true);
  assert.deepEqual(spec.order_by, [{ by: "count", order: "desc" }]);
  assert.equal(spec.metrics[0].aggregate, "sum");
  // it reopens as it was: Show on the grouped step, the filter after it
  const back = steps_from_spec(spec);
  assert.equal(back.length, 2);
  assert.equal(back[0].limit, 10);
  assert.equal(back[0].other, true);
  assert.deepEqual(back[1].filters, later.filters);
  assert.deepEqual(to_spec(back, 1, ctx), spec);

  // an average of the rest is not its groups' averages: the first N, and Show says why no Other
  first.numbers = [
    { kind: "field", aggregate: "Average", field: "grand_total" },
  ];
  later.filters = [["average_of_grand_total", ">", 50]];
  const avg = to_spec(steps, 1, ctx);
  assert.equal(avg.limit, 10);
  assert.equal(avg.other, undefined);
  assert.equal(avg.metrics[0].aggregate, "max");
  assert.match(
    other_after(steps, 0, ["Average of Grand Total"]),
    /Average of Grand Total is not one number/
  );

  // a step that groups the result again keeps the first N it reads, never Other
  first.numbers = [];
  const regroup = new_step({ type: "Result" });
  regroup.group = [{ field: "customer" }];
  const again = to_spec([first, regroup], 1, ctx);
  assert.equal(again.steps[name].limit, 10);
  assert.equal(again.steps[name].other, undefined);
  assert.match(other_after([first, regroup], 0), /groups its result again/);

  // over time the first N stay on the groups over the whole range, and there is no Other
  first.group = [
    { field: "posting_date", interval: "Monthly" },
    { field: "customer" },
  ];
  later.filters = [["count", ">", 5]];
  assert.equal(takes_show(steps, 1), false);
  const dated = to_spec(steps, 1, ctx);
  assert.equal(dated.limit, undefined);
  assert.equal(Object.values(dated.steps)[0].limit, 10);
  assert.equal(Object.values(dated.steps)[0].other, undefined);
});

test("Group By again: a new step, counting the earlier step's field, unique", () => {
  const first = new_step(SI);
  first.group = [{ field: "customer" }];
  const { steps, at } = add_after([first], "group");
  assert.equal(at, 1);
  // no value until a column is picked: the step is empty, so the result before it shows
  assert.deepEqual(steps[1].numbers, []);
  assert.equal(is_empty_step(steps[1]), true);
  // a grouped later step: the next + makes a third step
  steps[1].group = [{ field: "count_range" }];
  assert.equal(add_after(steps, "filters").at, 2);
  assert.equal(is_empty_step(steps[1]), false);
  assert.equal(is_empty_step(new_step({ type: "Result" })), true);
  assert.equal(is_empty_step(new_step(SI)), false);
});

test("grammar A2, as ticket 220 E3 changed it: a step made after the values and closed before a pick stays, empty", () => {
  const first = new_step(SI);
  first.group = [{ field: "customer" }];
  for (const kind of ["group", "filters"]) {
    const { steps, at } = add_after([first], kind);
    assert.equal(after_close(steps, at, kind).length, 2);
  }
  // a filtering step given Group By loses it again; its filter stays
  const filtered = add_after([first], "filters").steps;
  filtered[1].filters = [["count", ">", 20]];
  const both = add_after(filtered, "group").steps;
  assert.deepEqual(both[1].shows, ["filters", "group"]);
  const out = after_close(both, 1, "group");
  assert.equal(out.length, 2);
  assert.deepEqual(out[1].shows, ["filters"]);
  assert.deepEqual(out[1].filters, [["count", ">", 20]]);
  // a step holding a pick of the person's stays as it is, its Count kept when its group went
  const grouped = add_after([first], "group").steps;
  grouped[1].group = [{ field: "count" }];
  grouped[1].numbers = numbers_without_group(grouped[1]);
  grouped[1].group = [];
  assert.equal(after_close(grouped, 1, "group").length, 2);
  assert.deepEqual(grouped[1].shows, ["group"]);
  // the first step never goes
  assert.deepEqual(after_close([first], 0, "group"), [first]);
});

test("Group By in ranges: each range's words, and a typed group in the spec", () => {
  assert.equal(range_words([1, 5]), "1–5");
  assert.equal(range_words([21, ""]), "More than 20");
  assert.equal(range_words([2.5, null]), "2.5 and more");
  assert.equal(range_words(["", 5]), "Up to 5");
  const c = ranges_column("count", "Count", [
    [1, 5],
    [6, 20],
    [21, ""],
    ["", ""],
  ]);
  assert.equal(c.fieldname, "count_range");
  assert.equal(c.fieldtype, "Data");
  assert.equal(c.expression, undefined);
  assert.deepEqual(c.ui, {
    ranges: [
      [1, 5, "1–5"],
      [6, 20, "6–20"],
      [21, "", "More than 20"],
    ],
    of: "count",
  });
  const first = new_step(SI);
  first.group = [{ field: "customer" }];
  const { steps } = add_after([first], "group");
  steps[1].calculated = [c];
  steps[1].group = [{ field: "count_range" }];
  const spec = to_spec(steps, 1, ctx);
  assert.equal(spec.calculated_fields, undefined);
  assert.deepEqual(spec.group_by, [
    {
      field: "count",
      key: "count_range",
      label: "Count",
      ranges: [
        { label: "1–5", from: 1, to: 5 },
        { label: "6–20", from: 6, to: 20 },
        { label: "More than 20", from: 21 },
      ],
    },
  ]);
  // reopened, the ranges keep their labels, as a migrated chart named them
  const named = {
    ...spec,
    group_by: [
      {
        ...spec.group_by[0],
        ranges: [
          { label: "No orders", to: 0 },
          { label: "Some", from: 1 },
        ],
      },
    ],
  };
  const back = steps_from_spec(named);
  assert.deepEqual(back[1].calculated[0].ui.ranges, [
    ["", 0, "No orders"],
    [1, "", "Some"],
  ]);
  assert.deepEqual(to_spec(back, 1, ctx), named);
});

test("Add Column: the value stays, the new column beside it says what it shows", () => {
  const s = new_step({ type: "DocType", name: "Customer" });
  s.group = [{ field: "first_invoice", interval: "Monthly" }];
  s.numbers = [
    { kind: "field", aggregate: "Count" },
    { kind: "field", aggregate: "Count", show_as: "percent_change" },
  ];
  const spec = to_spec([s], 0, { fields: [[]] });
  assert.deepEqual(
    spec.metrics.map((m) => [m.label, m.show_as]),
    [
      ["Count", undefined],
      ["Count: % change", "percent_change"],
    ]
  );
});

test("a child table's numbers name their parent", () => {
  const s = new_step({
    type: "DocType",
    name: "Sales Invoice Item",
    parent_doctype: "Sales Invoice",
  });
  s.group = [{ field: "item_code" }];
  const spec = to_spec([s], 0, { fields: [[]] });
  assert.equal(spec.metrics[0].parent_doctype, "Sales Invoice");
  assert.equal(spec.parent_doctype, undefined);
  const back = steps_from_spec(spec);
  assert.deepEqual(back[0].source, {
    type: "DocType",
    name: "Sales Invoice Item",
    parent_doctype: "Sales Invoice",
  });
});

test("call 6 after a group through a Link groups by the earlier result's column", () => {
  const first = new_step(SI);
  first.group = [{ field: "customer.territory" }];
  first.sort = { by: "customer.territory", order: "asc" };
  const later = new_step({ type: "Result" });
  later.filters = [["count", ">", 20]];
  later.shows = ["filters"];
  const spec = to_spec([first, later], 1, ctx);
  assert.deepEqual(spec.group_by, ["customer_territory"]);
  assert.deepEqual(spec.order_by, [{ by: "customer_territory", order: "asc" }]);
  assert.deepEqual(Object.values(spec.steps)[0].group_by, [
    "customer.territory",
  ]);
  const back = steps_from_spec(spec);
  assert.equal(back.length, 2);
  assert.deepEqual(back[1].filters, later.filters);
  assert.deepEqual(to_spec(back, 1, ctx), spec);
});

import { auto_chart_type } from "./state.js";

test("groups of a field draw as a Row; the spec has only the sort the person picked", () => {
  const s = new_step(SI);
  s.numbers = [{ kind: "field", aggregate: "Count" }];
  s.group = [{ field: "customer" }];
  assert.equal(auto_chart_type(s), "Row");
  assert.equal(to_spec([s], 0, ctx).order_by, undefined);
  // a top N is ordered: by its first number, largest first, unless a sort is picked
  s.limit = 5;
  assert.deepEqual(to_spec([s], 0, ctx).order_by, [
    { by: "count", order: "desc" },
  ]);
  s.limit = null;

  s.sort = { by: "customer", order: "asc" };
  assert.deepEqual(to_spec([s], 0, ctx).order_by, [
    { by: "customer", order: "asc" },
  ]);

  const t = new_step(SI);
  t.numbers = [{ kind: "field", aggregate: "Count" }];
  t.group = [{ field: "posting_date", interval: "Monthly" }];
  assert.equal(auto_chart_type(t), "Bar");
  assert.equal(to_spec([t], 0, ctx).order_by, undefined);

  const r = new_step(SI);
  r.numbers = [{ kind: "field", aggregate: "Count" }];
  r.calculated = [
    ranges_column("grand_total", "Grand Total", [
      [1, 5],
      [6, ""],
    ]),
  ];
  r.group = [{ field: "grand_total_range" }];
  assert.equal(auto_chart_type(r), "Bar");
  assert.equal(to_spec([r], 0, ctx).order_by, undefined);
});

test("a list's filters: its own DocType's lose the DocType, a child table's are left out", () => {
  const given = [
    ["Sales Invoice", "customer", "=", "C1"],
    ["Sales Invoice Item", "item_code", "=", "I1"],
    ["status", "=", "Paid"],
  ];
  assert.deepEqual(list_filters("Sales Invoice", given), {
    filters: [
      ["customer", "=", "C1"],
      ["status", "=", "Paid"],
    ],
    dropped: 1,
  });
  assert.deepEqual(list_filters("Sales Invoice"), { filters: [], dropped: 0 });
});

// ---------------------------------------------------------------------------
// What rests on what (ticket 80): a change takes what rested on it, and says so

import { cannot_save, reconcile, result_columns } from "./state.js";

const copy = (x) => JSON.parse(JSON.stringify(x));
const tctx = { fields: [fields, []] };

function grouped_with_result_filter() {
  const first = new_step(SI);
  first.group = [{ field: "customer" }];
  first.numbers = [
    { kind: "field", aggregate: "Count" },
    { kind: "field", aggregate: "Average", field: "grand_total" },
  ];
  const later = new_step({ type: "Result" });
  later.filters = [["count", ">", 300]];
  later.shows = ["filters"];
  return [first, later];
}

test("removing a value a result filter uses takes the filter with it, and says so", () => {
  const before = grouped_with_result_filter();
  const after = copy(before);
  after[0].numbers = after[0].numbers.slice(1);
  const { steps, gone } = reconcile(before, after, tctx);
  assert.deepEqual(steps[1].filters, []);
  assert.deepEqual(gone, ["the filter on Count"]);
  // the result before has no count column: the spec would have named one
  assert.equal(result_columns(steps, 0, tctx).has("count"), false);
});

test("a value whose key changes keeps what rests on it", () => {
  const first = new_step(SI);
  first.group = [{ field: "customer" }];
  first.numbers = [
    { kind: "field", aggregate: "Sum", field: "grand_total", label: "Billed" },
    { kind: "field", aggregate: "Count" },
    { kind: "field", aggregate: "Count", where: [["status", "=", "Paid"]] },
  ];
  const later = new_step({ type: "Result" });
  later.filters = [["count_where_status_is_paid", ">", 3]];
  const before = [first, later];
  const after = copy(before);
  after[0].numbers[2].label = "Paid";
  const { steps, gone } = reconcile(before, after, tctx);
  assert.deepEqual(gone, []);
  assert.deepEqual(steps[1].filters, [["paid", ">", 3]]);
});

test("removing the first Group By under a second one takes the second with it", () => {
  const first = new_step(SI);
  first.group = [{ field: "customer" }];
  const { steps: built } = add_after([first], "group");
  built[1].calculated = [
    ranges_column("count", "Count in ranges", [
      [1, 5],
      [6, 20],
      [21, ""],
    ]),
  ];
  built[1].group = [{ field: "count_range" }];
  const after = copy(built);
  after[0].group = [];
  const { steps, gone } = reconcile(built, after, tctx);
  // the first step shows rows now, which no later step reads: what went is named (critic 4 F-2)
  assert.equal(steps.length, 1);
  assert.deepEqual(gone, ["the group by Count"]);
});

test("critic 4 F-2: removing what a later step rests on names what goes with it, before it goes", () => {
  const first = new_step(SI);
  first.group = [{ field: "customer" }];
  const { steps } = filter_result([first], ["count", ">", 50]);
  // the grouping: the filter after it goes too
  const gone = later_gone(steps, 0, (s) => (s.group = []), tctx);
  assert.deepEqual(gone, ["the filter on Count"]);
  // a value the filter does not read: nothing to ask
  steps[0].numbers = [
    { kind: "field", aggregate: "Count", id: "a" },
    { kind: "field", aggregate: "Sum", field: "grand_total", id: "b" },
  ];
  assert.deepEqual(
    later_gone(steps, 0, (s) => (s.numbers = [s.numbers[0]]), tctx),
    []
  );
  assert.deepEqual(
    later_gone(steps, 0, (s) => (s.numbers = [s.numbers[1]]), tctx),
    ["the filter on Count"]
  );
  // the last step has nothing after it
  assert.deepEqual(
    later_gone(steps, 1, (s) => (s.filters = []), tctx),
    []
  );
});

test("critic 6 #9: removing the grouping a later step rests on asks the same whatever the values", () => {
  const first = new_step(SI);
  first.group = [{ field: "customer" }];
  const { steps } = filter_result([first], ["count", ">", 20]);
  const ungroup = (s) => (s.group = []);
  // Count alone, Count and an Average, an Average alone: no grouping is one row, which a later
  // step cannot read again, so the filter on it goes and is named
  assert.deepEqual(later_gone(steps, 0, ungroup, tctx), [
    "the filter on Count",
  ]);
  steps[0].numbers = [
    { kind: "field", aggregate: "Count", id: "a" },
    { kind: "field", aggregate: "Avg", field: "total_qty", id: "b" },
  ];
  assert.deepEqual(later_gone(steps, 0, ungroup, tctx), [
    "the filter on Count",
  ]);
  const after = copy(steps);
  ungroup(after[0]);
  const out = reconcile(steps, after, tctx);
  assert.equal(out.steps.length, 1);
  // another grouping in its place keeps the filter: the result still has its Count
  assert.deepEqual(
    later_gone(steps, 0, (s) => (s.group = [{ field: "territory" }]), tctx),
    []
  );
  // a later step grouped by the grouping that goes names it
  const again = new_step(SI);
  again.group = [{ field: "customer" }];
  const { steps: two } = add_after([again], "group");
  two[1].group = [{ field: "customer" }];
  assert.deepEqual(
    later_gone(two, 0, (s) => (s.group = [{ field: "territory" }]), tctx),
    ["the group by customer"]
  );
});

test("critic 6 #9: removing a step names what the steps after it lose", () => {
  const first = new_step(SI);
  first.group = [{ field: "customer" }];
  const { steps } = filter_result([first], ["count", ">", 20]);
  assert.deepEqual(steps_after_gone(steps, 1, tctx), []);
  assert.deepEqual(steps_after_gone(steps, 0, tctx), ["the filter on Count"]);
  // a later step that only counts the result's rows names its Count (the review of 155)
  const again = new_step(SI);
  again.group = [{ field: "customer" }];
  const { steps: two } = add_after([again], "group");
  two[1].group = [{ field: "customer" }];
  const counted = [
    ...two,
    {
      ...new_step({ type: "Result" }),
      numbers: [{ kind: "field", aggregate: "Count", id: "c" }],
    },
  ];
  assert.deepEqual(steps_after_gone(counted, 1, tctx), ["the value Count"]);
});

test("a grouping of another field under ranges keeps the ranges, on the new result's Count", () => {
  const first = new_step(SI);
  first.group = [{ field: "customer" }];
  const { steps: built } = add_after([first], "group");
  built[1].calculated = [ranges_column("count", "Count in ranges", [[1, 5]])];
  built[1].group = [{ field: "count_range" }];
  const after = copy(built);
  after[0].group = [{ field: "territory" }];
  const { steps, gone } = reconcile(built, after, tctx);
  assert.deepEqual(gone, []);
  assert.equal(steps[1].calculated[0].ui.of, "count");
});

test("removing the value a sort is on takes the sort with it", () => {
  const s = new_step(SI);
  s.group = [{ field: "customer" }];
  s.numbers = [
    { kind: "field", aggregate: "Count" },
    { kind: "field", aggregate: "Sum", field: "grand_total" },
  ];
  s.sort = { by: "Sum of grand_total", order: "desc" };
  const after = copy([s]);
  after[0].numbers = after[0].numbers.slice(0, 1);
  const { steps, gone } = reconcile([s], after, tctx);
  assert.equal(steps[0].sort, null);
  assert.deepEqual(gone, ["the sort by Sum of grand_total"]);
  // a sort the change did not touch stays
  const kept = copy([s]);
  kept[0].numbers.push({
    kind: "field",
    aggregate: "Max",
    field: "grand_total",
  });
  assert.deepEqual(reconcile([s], kept, tctx).steps[0].sort, s.sort);
});

test("a list of the first step's rows is saved as a list; a result's rows say why not", () => {
  const s = new_step(SI);
  assert.equal(cannot_save([s], 0), "");
  s.group = [{ field: "customer" }];
  assert.equal(cannot_save([s], 0), "");
  const { steps } = add_after([s], "filters");
  assert.match(cannot_save(steps, 1), /Group By or a Value/);
  steps[1].filters = [["count", ">", 2]];
  assert.equal(cannot_save(steps, 1), "");
});

test("a range open at one end is said and filtered, and comes back", () => {
  for (const [range, condition] of [
    [{ from: "2026-04-01" }, ["posting_date", ">=", "2026-04-01"]],
    [{ to: "2026-09-30" }, ["posting_date", "<=", "2026-09-30"]],
  ]) {
    assert.deepEqual(condition_of_range(range, "posting_date"), condition);
    assert.deepEqual(
      range_as_filter(range, "posting_date", "2026-11-29"),
      condition
    );
    assert.deepEqual(range_of_condition(condition), range);
  }
});

test("a draft that differs only by the sort the list took is no work to bring back (ticket 90)", () => {
  const fresh = [new_step({ type: "DocType", name: "Sales Invoice" })];
  const sorted = [{ ...fresh[0], sort: { by: "creation", order: "desc" } }];
  assert.equal(same_work(JSON.parse(JSON.stringify(sorted)), fresh), true);
  const filtered = [{ ...sorted[0], filters: [["status", "=", "Paid"]] }];
  assert.equal(same_work(filtered, fresh), false);
});

test("the periods to date, the fiscal year and the last hours: said, kept and read back as written", () => {
  for (const [range, preset] of [
    [{ last: 6, unit: "month", periods: "to_date" }, "last 6 months to date"],
    [{ calendar: "current", unit: "fiscal_year" }, "this fiscal year"],
    [{ calendar: "previous", unit: "fiscal_year" }, "last fiscal year"],
    [{ last: 24, unit: "hour" }, "last 24 hours"],
  ]) {
    const condition = ["posting_date", "timespan", preset];
    assert.deepEqual(condition_of_range(range, "posting_date"), condition);
    assert.deepEqual(range_of_condition(condition), range);
    // the server says where they start: a list of rows is read over them there, never unfiltered
    assert.equal(range_as_filter(range, "posting_date", "2026-11-29"), null);
    const s = new_step(SI);
    s.range = range;
    s.date_field = "posting_date";
    assert.deepEqual(rows_time([s], 0, ctx), {
      time_range: range,
      date_field: "posting_date",
    });
  }
  const s = new_step(SI);
  s.range = { last: 6, unit: "month" };
  assert.equal(rows_time([s], 0, ctx), null);
});

test("Assigned To and Tags group by each member, by the names the spec gives them", () => {
  const s = new_step(SI);
  s.group = [{ field: "_assign" }];
  const spec = to_spec([s], 0, ctx);
  assert.deepEqual(spec.group_by, [
    { field: "_assign", each: true, key: "assigned_to" },
  ]);
  const [back] = steps_from_spec(spec, {}, "Row");
  assert.deepEqual(back.group, [{ field: "_assign" }]);
  // a label written in the spec stays, as the server shows it
  const named = {
    ...spec,
    group_by: [{ ...spec.group_by[0], label: "Assigned To" }],
  };
  const [as_named] = steps_from_spec(named, {}, "Row");
  assert.deepEqual(to_spec([as_named], 0, ctx).group_by, named.group_by);
  // a key and a label of the spec's own come back as they were
  const own = {
    ...spec,
    group_by: [
      { field: "_user_tags", each: true, key: "labels", label: "Labels" },
    ],
  };
  const [kept] = steps_from_spec(own, {}, "Row");
  assert.deepEqual(to_spec([kept], 0, ctx).group_by, own.group_by);
  // its result column is the key: a sort on it stays a sort on it
  kept.sort = { by: "labels", order: "desc" };
  assert.deepEqual(to_spec([kept], 0, ctx).order_by, [
    { by: "labels", order: "desc" },
  ]);
});

test("an hour is one more grain, read back as an hour", () => {
  const s = new_step(SI);
  s.group = [{ field: "creation", interval: "Hourly" }];
  s.range = { last: 24, unit: "hour" };
  const spec = to_spec([s], 0, ctx);
  assert.deepEqual(spec.time, {
    interval: "hour",
    range: { last: 24, unit: "hour" },
  });
  const [back] = steps_from_spec(spec, {}, "Bar");
  assert.deepEqual(back.group, [{ field: "creation", interval: "Hourly" }]);
});

test("a later step grouped by the earlier Count counts under another key", () => {
  const a = new_step({ type: "DocType", name: "Sales Invoice" });
  a.group = [{ field: "customer" }];
  const b = new_step({ type: "Result" });
  b.group = [{ field: "count" }];
  const spec = to_spec([a, b], 1, { __: (s) => s });
  assert.deepEqual(spec.group_by, ["count"]);
  assert.notEqual(spec.metrics[0].key, "count");
});

import { offered_date_field } from "./state.js";

test("a child table's rows are dated by their document", () => {
  const s = new_step({
    type: "DocType",
    name: "Sales Invoice Item",
    parent_doctype: "Sales Invoice",
  });
  const fields = [
    { fieldname: "creation", is_date: true },
    { fieldname: "parent.posting_date", is_date: true, via: "parent" },
  ];
  assert.equal(offered_date_field(s, fields), "parent.posting_date");
  assert.equal(
    offered_date_field(new_step({ type: "DocType", name: "ToDo" }), fields),
    "creation"
  );
});

test("a Dataset of another site's child table is dated by its document too", () => {
  const s = new_step({ type: "Dataset", name: "Sales Invoice Item (ERP)" });
  const fields = [
    { fieldname: "creation", is_date: true },
    { fieldname: "service_start_date", is_date: true },
    { fieldname: "parent", fieldtype: "Link" },
    { fieldname: "parent.posting_date", is_date: true, via: "parent" },
  ];
  assert.equal(offered_date_field(s, fields), "parent.posting_date");
  // a Dataset with no parent reads its own
  assert.equal(
    offered_date_field(
      s,
      fields.filter((f) => f.fieldname !== "parent")
    ),
    "creation"
  );
});

import { period_grain } from "./state.js";

test("a later step's period reads by the grain the step before grouped by", () => {
  const first = {
    source: { type: "DocType", name: "Sales Invoice" },
    group: [{ field: "posting_date", interval: "Weekly" }],
  };
  const later = { source: { type: "Result" }, group: [] };
  assert.equal(period_grain([first, later], 1), "week");
  assert.equal(period_grain([first, later], 0), null);
  assert.equal(
    period_grain([{ ...first, group: [{ field: "customer" }] }, later], 1),
    null
  );
});

import { filters_from_spec, spec_filters } from "./state.js";

test('rows joined by "or" are one any; "and" holds the runs together (choice 11, C)', () => {
  const a = ["status", "=", "Overdue"];
  const b = ["outstanding_amount", ">", 100000];
  const c = ["company", "=", "Kaveri Traders"];
  assert.deepEqual(spec_filters([c, a, b], [undefined, "and", "or"]), [
    c,
    { any: [a, b] },
  ]);
  assert.deepEqual(spec_filters([a, b, c], [undefined, "or", "or"]), [
    { any: [a, b, c] },
  ]);
  assert.deepEqual(spec_filters([a, b], []), [a, b]);
  // a join on the first row means nothing: there is no row before it
  assert.deepEqual(spec_filters([a, b], ["or"]), [a, b]);
  assert.deepEqual(filters_from_spec([c, { any: [a, b] }]), {
    filters: [c, a, b],
    joins: ["and", "and", "or"],
  });
  // two groups side by side stay two groups
  const twice = [{ any: [a, b] }, { any: [c, a] }];
  const shown = filters_from_spec(twice);
  assert.deepEqual(spec_filters(shown.filters, shown.joins), twice);
  // an all inside an any is not drawn as rows
  assert.equal(filters_from_spec([{ any: [a, { all: [b, c] }] }]), null);
});

test("a spec with an any of these opens with its rows joined and writes it back", () => {
  const spec = {
    version: 1,
    metrics: [
      {
        key: "count",
        label: "Count",
        doctype: "Sales Invoice",
        aggregate: "count",
      },
    ],
    filters: [
      ["docstatus", "=", 1],
      {
        any: [
          ["status", "=", "Overdue"],
          ["outstanding_amount", ">", 100000],
        ],
      },
    ],
  };
  const steps = steps_from_spec(spec);
  assert.equal(steps[0].filters.length, 3);
  assert.equal(steps[0].joins[2], "or");
  assert.deepEqual(to_spec(steps, 0).filters, spec.filters);
  // an any inside a value's own filters is not drawn yet
  const own = {
    ...spec,
    filters: [],
    metrics: [{ ...spec.metrics[0], filters: [spec.filters[1]] }],
  };
  assert.equal(steps_from_spec(own), null);
});

test("a column beside a saved metric: its % change keeps the metric and says what it shows", () => {
  const info = () => ({ doctype: "Sales Invoice", date_field: "posting_date" });
  const spec = {
    version: 1,
    metrics: [
      { metric: "Sales Invoices" },
      {
        metric: "Sales Invoices",
        key: "sales_invoices_change",
        label: "Sales Invoices: % change",
        show_as: "percent_change",
      },
    ],
    time: { interval: "month" },
  };
  const steps = steps_from_spec(spec, info);
  assert.equal(steps[0].numbers[1].show_as, "percent_change");
  assert.equal(steps[0].numbers[1].label, undefined);
  assert.deepEqual(to_spec(steps, 0, ctx), spec);
});

test("a filter that goes takes its join: A and (B or C) without B is A and C", () => {
  const [A, B, C] = [
    ["a", "=", 1],
    ["b", "=", 1],
    ["c", "=", 1],
  ];
  const without = (k) =>
    keep_filters([A, B, C], ["and", "and", "or"], (f, i) =>
      i === k ? null : f
    );
  assert.deepEqual(without(1), { filters: [A, C], joins: ["and", "and"] });
  assert.deepEqual(without(2), { filters: [A, B], joins: ["and", "and"] });
  // (A or B) and C without A: B and C
  assert.deepEqual(
    keep_filters([A, B, C], ["and", "or", "and"], (f, i) => (i ? f : null)),
    { filters: [B, C], joins: ["and", "and"] }
  );
  // A and (B or C or D) without B: A and (C or D)
  const D = ["d", "=", 1];
  assert.deepEqual(
    keep_filters([A, B, C, D], ["and", "and", "or", "or"], (f, i) =>
      i === 1 ? null : f
    ),
    { filters: [A, C, D], joins: ["and", "and", "or"] }
  );
});

test("the formulas that rest on a value, through other formulas", () => {
  const x = { id: "x", kind: "field", aggregate: "Count" };
  const a = {
    id: "a",
    kind: "formula",
    tokens: [{ v: "x" }, { op: "/" }, { n: "2" }],
  };
  const b = {
    id: "b",
    kind: "formula",
    tokens: [{ v: "a" }, { op: "+" }, { n: "1" }],
  };
  const c = { id: "c", kind: "formula", tokens: [{ n: "1" }] };
  assert.deepEqual(resting_on([x, a, b, c], ["x"]), [a, b]);
  assert.deepEqual(resting_on([x, a, b, c], ["a"]), [b]);
});

import { numbers_with, numbers_without_group } from "./state.js";

test("the Count a grouping shows gives way to the first value, and comes back with none", () => {
  const s = new_step(SI);
  s.group = [{ field: "customer" }];
  const sum = {
    kind: "field",
    aggregate: "Sum",
    field: "grand_total",
    id: "s",
  };
  assert.deepEqual(numbers_with([s], 0, sum), [sum]);
  // a Count the person picked is theirs
  s.numbers = [{ kind: "field", aggregate: "Count", id: "c" }];
  assert.deepEqual(
    numbers_with([s], 0, sum).map((n) => n.id),
    ["c", "s"]
  );
  // not grouped: there is no Count to give way
  const flat = new_step(SI);
  assert.deepEqual(numbers_with([flat], 0, sum), [sum]);
});

test("the Count stays when the formula added names it, or a later step reads it", () => {
  const s = new_step(SI);
  s.group = [{ field: "customer" }];
  const share = {
    kind: "formula",
    id: "f",
    label: "Share",
    tokens: [{ v: "count" }, { op: "/" }, { n: "2" }],
  };
  assert.deepEqual(
    numbers_with([s], 0, share).map((n) => n.id),
    ["count", "f"]
  );
  const later = new_step({ type: "Result" });
  later.filters = [["count", ">", 20]];
  later.shows = ["filters"];
  const sum = {
    kind: "field",
    aggregate: "Sum",
    field: "grand_total",
    id: "s",
  };
  assert.deepEqual(
    numbers_with([s, later], 0, sum).map((n) => n.id),
    ["count", "s"]
  );
});

test("the Count stays when the step is sorted by it: the top ten keep their order", () => {
  const s = new_step(SI);
  s.group = [{ field: "customer" }];
  s.sort = { by: "count", order: "desc" };
  s.limit = 10;
  const sum = {
    kind: "field",
    aggregate: "Sum",
    field: "grand_total",
    id: "s",
  };
  assert.deepEqual(
    numbers_with([s], 0, sum).map((n) => n.id),
    ["count", "s"]
  );
});

test("a later step's last group goes, and its Count stays: it counts the result's rows", () => {
  const later = new_step({ type: "Result" });
  later.group = [{ field: "customer" }];
  assert.deepEqual(numbers_without_group(later), [
    { kind: "field", aggregate: "Count", id: "count" },
  ]);
  later.numbers = [{ kind: "field", aggregate: "Average", field: "count" }];
  assert.equal(numbers_without_group(later), null);
  const first = new_step(SI);
  first.group = [{ field: "customer" }];
  assert.equal(numbers_without_group(first), null);
});

import { reopened_steps, same_steps, shows_default_count } from "./state.js";

test("the product's Count says so; a reopened chart's Count is the person's (ticket 117)", () => {
  const s = new_step(SI);
  s.group = [{ field: "customer" }];
  assert.equal(shows_default_count(s), true);
  const back = steps_from_spec(to_spec([s], 0, ctx));
  assert.equal(back[0].numbers.length, 1);
  assert.equal(shows_default_count(back[0]), false);
  const sum = {
    kind: "field",
    aggregate: "Sum",
    field: "grand_total",
    id: "s",
  };
  assert.deepEqual(
    numbers_with(back, 0, sum).map((n) => n.aggregate),
    ["Count", "Sum"]
  );
  // the product's Count made the person's by opening it is no change to save
  const opened = {
    ...s,
    numbers: [{ kind: "field", aggregate: "Count", id: "count" }],
  };
  assert.ok(same_steps([s], [opened]));
  // nor is it reopened: a draft kept with the product's Count is the saved chart
  assert.ok(same_steps([s], [{ ...s, numbers: back[0].numbers }]));
  assert.ok(!same_steps([s], [{ ...s, numbers: [sum] }]));
  // a chart saves its steps too: they open with the Count the person's
  const kept = reopened_steps([s]);
  assert.equal(shows_default_count(kept[0]), false);
  assert.deepEqual(
    kept[0].numbers.map((n) => n.id),
    ["count"]
  );
  assert.equal(shows_default_count(s), true);
  // not grouped: no Count is shown
  assert.equal(shows_default_count(new_step(SI)), false);
});

test("choice 18 A: the way to a second step is in the last grouped step's pickers", () => {
  const first = new_step(SI);
  assert.equal(offers_next([first], 0), false);
  first.group = [{ field: "customer" }];
  assert.equal(offers_next([first], 0), true);
  // Filters' "The result's values": a step that filters the result, its filter on the column
  const { steps, at } = filter_result([first], ["count", ">", 20]);
  assert.equal(at, 1);
  assert.deepEqual(steps[1].filters, [["count", ">", 20]]);
  assert.deepEqual(steps[1].shows, ["filters"]);
  // the step before a step that only filters still offers it: a second filter joins the first
  assert.equal(offers_next(steps, 0), true);
  assert.equal(offers_next(steps, 1), false);
  const two = filter_result(steps, ["sum_of_grand_total", ">", 1000]);
  assert.equal(two.at, 1);
  assert.equal(two.steps[1].filters.length, 2);
  // Values' "Count of the result's rows": counted in that step, not grouped again
  const counted = count_result(two.steps);
  assert.equal(counted.at, 1);
  assert.equal(counted.steps[1].numbers[0].aggregate, "Count");
  assert.equal(mode(counted.steps[1]), "number");
  assert.equal(offers_next(counted.steps, 0), false);
  // with nothing after, a new step counts
  const alone = count_result([first]);
  assert.equal(alone.steps.length, 2);
  assert.equal(is_empty_step(alone.steps[1]), false);
  // a grouped second step is the one that offers a third
  const grouped = add_after([first], "group").steps;
  grouped[1].group = [{ field: "count" }];
  assert.equal(offers_next(grouped, 0), false);
  assert.equal(offers_next(grouped, 1), true);
});

test("critic 125 #15: a step moved to another source keeps what that source can hold", () => {
  const before = [
    {
      fieldname: "posting_date",
      label: "Posting Date",
      fieldtype: "Date",
      is_date: true,
    },
    { fieldname: "customer", label: "Customer", fieldtype: "Link" },
    { fieldname: "status", label: "Status", fieldtype: "Select" },
    { fieldname: "net_total", label: "Net Total", fieldtype: "Currency" },
  ];
  const after = [
    {
      fieldname: "parent.posting_date",
      label: "Posting Date",
      fieldtype: "Date",
      is_date: true,
    },
    { fieldname: "customer", label: "Customer", fieldtype: "Data" },
    { fieldname: "item_group", label: "Item Group", fieldtype: "Link" },
    { fieldname: "net_amount", label: "Net Amount", fieldtype: "Currency" },
  ];
  const step = new_step(SI);
  step.range = { last: 12, unit: "month" };
  step.date_field = "posting_date";
  step.group = [{ field: "posting_date", interval: "Monthly" }];
  step.filters = [
    ["status", "=", "Paid"],
    ["docstatus", "=", 1],
  ];
  step.joins = ["and", "and"];
  step.numbers = [
    { kind: "field", aggregate: "Count" },
    { kind: "field", aggregate: "Sum", field: "net_total" },
  ];
  step.chart_type = "Bar";
  const item = {
    type: "DocType",
    name: "Sales Invoice Item",
    parent_doctype: "Sales Invoice",
  };
  const { step: out, dropped } = keep_for_source(step, item, before, after);
  assert.deepEqual(out.source, item);
  // the period on the new source's own date
  assert.deepEqual(out.range, step.range);
  assert.equal(out.date_field, null);
  assert.deepEqual(out.filters, [["docstatus", "=", 1]]);
  assert.deepEqual(out.numbers, [{ kind: "field", aggregate: "Count" }]);
  // the month moves to the new source's date with the period
  assert.deepEqual(out.group, [
    { field: "parent.posting_date", interval: "Monthly" },
  ]);
  assert.equal(out.chart_type, "Bar");
  assert.deepEqual(dropped, ["the filter Status", "Sum of Net Total"]);
  // a Count stays, so the chart is not said to count anew
  assert.equal(keep_for_source(step, item, before, after).counts, false);
  const only_sum = { ...step, numbers: [step.numbers[1]] };
  assert.equal(keep_for_source(only_sum, item, before, after).counts, true);
  // a field of the same name and kind stays
  // a Link and a Data of one name are not one field
  const by_customer = { ...step, group: [{ field: "customer" }], numbers: [] };
  assert.deepEqual(
    keep_for_source(by_customer, item, before, after).step.group,
    []
  );
  const same = keep_for_source(
    by_customer,
    item,
    before,
    [
      ...after,
      { fieldname: "customer", label: "Customer", fieldtype: "Link" },
    ].filter((f) => f.fieldtype !== "Data")
  );
  assert.deepEqual(same.step.group, [{ field: "customer" }]);
  // rows: a column the new source lacks is said; none left is the source's own columns; a
  // chart whose numbers named no date gains none
  const rows = {
    ...new_step(SI),
    columns: ["status", "customer"],
    picks_date_field: false,
  };
  const moved = keep_for_source(rows, item, before, after);
  assert.equal(moved.step.columns, null);
  assert.equal(moved.step.picks_date_field, false);
  assert.deepEqual(moved.dropped, ["the column Status", "the column Customer"]);
  // a list sorted by a field the new source lacks loses the sort, said
  const sorted = keep_for_source(
    { ...new_step(SI), sort: { by: "status", order: "asc" } },
    item,
    before,
    after
  );
  assert.equal(sorted.step.sort, null);
  assert.deepEqual(sorted.dropped, ["the sort by Status"]);
});

test("a result grouped by one thing holds one row of it each", () => {
  const SI = { type: "DocType", name: "Sales Invoice" };
  const by_customer = { ...new_step(SI), group: [{ field: "customer" }] };
  const filter = {
    ...new_step({ type: "Result" }),
    filters: [["count", ">", 2]],
  };
  const again = new_step({ type: "Result" });
  assert.deepEqual([...one_per_row([by_customer, again], 1)], ["customer"]);
  // a filter of the result in between changes nothing
  assert.deepEqual(
    [...one_per_row([by_customer, filter, again], 2)],
    ["customer"]
  );
  // two groups, or a date by its month: a value repeats
  const two = {
    ...by_customer,
    group: [{ field: "customer" }, { field: "territory" }],
  };
  assert.deepEqual([...one_per_row([two, again], 1)], []);
});

import { title_values } from "./state.js";

test("critic 4 F-29: a chart's name says each value once, a share of it beside it adds nothing", () => {
  const label = (f) => ({ grand_total: "Grand Total" }[f] || f);
  const __ = (t, a = []) => t.replace(/\{(\d)\}/g, (_, i) => a[i]);
  const count = {
    kind: "field",
    aggregate: "Count",
    id: "c",
    label: "Invoices",
  };
  const share = {
    ...count,
    id: "p",
    label: "Invoices: % of total",
    show_as: "share_of_total",
  };
  const step = { group: [{ field: "territory" }], numbers: [count, share] };
  assert.deepEqual(title_values(step, label, __), ["Invoices"]);
  // a share alone is the value the chart is about: it stays
  const alone = { group: step.group, numbers: [share] };
  assert.equal(title_values(alone, label, __).length, 1);
  // two values each say themselves
  const sum = {
    kind: "field",
    aggregate: "Sum",
    field: "grand_total",
    id: "s",
  };
  assert.equal(
    title_values({ group: step.group, numbers: [count, sum] }, label, __)
      .length,
    2
  );
});

import { rows_of_result } from "./state.js";

test("a filter step after the first N keeps what the reader's permissions limit its rows to", () => {
  const limited_by = [{ doctype: "Company", values: ["A"], count: 1 }];
  const out = rows_of_result({
    columns: [{ name: "c", kind: "group" }],
    rows: [["x"]],
    limited_by,
  });
  assert.deepEqual(out.limited_by, limited_by);
  assert.equal(
    "limited_by" in rows_of_result({ columns: [], rows: [] }),
    false
  );
});

test("critic 6 #5: a filter step after the first N says which conditions are in each currency", () => {
  const in_each_currency = { filters: ["sum_of_grand_total"] };
  const out = rows_of_result({ columns: [], rows: [], in_each_currency });
  assert.deepEqual(out.in_each_currency, in_each_currency);
});

test("critic 5 C-13: a filter on a result keeps the grouped step's order, as its Order item says", () => {
  const first = new_step(SI);
  first.group = [{ field: "customer" }];
  const later = new_step({ type: "Result" });
  later.filters = [["count", ">", 20]];
  later.shows = ["filters"];
  const steps = [first, later];
  assert.equal(reads_groups(steps, 1), true);
  // no Order of its own: the groups A to Z, which the rows' first column gives
  assert.equal(rows_args(steps, 1, [], ctx).order_by, undefined);
  // a sort a product wrote on the later step once is not the order: the grouped step's is
  later.sort = { by: "count", order: "desc" };
  assert.equal(rows_args(steps, 1, [], ctx).order_by, undefined);
  first.sort = { by: "count", order: "asc" };
  assert.deepEqual(rows_args(steps, 1, [], ctx).order_by, [
    { by: "count", order: "asc" },
  ]);
  first.sort = { by: "customer", order: "desc" };
  assert.deepEqual(rows_args(steps, 1, [], ctx).order_by, [
    { by: "customer", order: "desc" },
  ]);
  assert.equal(in_engine(steps, 1), false);
  // My order is the engine's to keep: the rows are its query, as the saved chart's
  first.sort = { by: "customer", order: "asc", values: ["B", "A"] };
  assert.equal(in_engine(steps, 1), true);
  first.sort = null;
  first.limit = 5;
  assert.equal(in_engine(steps, 1), true);
  // a list read again is not grouped: its own sort holds
  const list = new_step(SI);
  const on_list = new_step({ type: "Result" });
  on_list.sort = { by: "name", order: "asc" };
  assert.equal(reads_groups([list, on_list], 1), false);
  assert.deepEqual(rows_args([list, on_list], 1, [], ctx).order_by, [
    { by: "name", order: "asc" },
  ]);
});

test("a grouped step with no step after it is read by none: the Order section asks of the next step, which may not exist", () => {
  const first = new_step(SI);
  first.group = [{ field: "customer" }];
  first.limit = 5;
  assert.equal(reads_groups([first], 1), false);
  assert.equal(takes_show([first], 1), false);
});

test("a formula over a saved metric is in the metric's unit: an amount ÷ 2 is an amount (U5, critic 5 C-3)", () => {
  const s = new_step(SI);
  s.numbers = [
    { kind: "saved", name: "Net Sales", id: "n" },
    {
      kind: "formula",
      id: "h",
      label: "Half of net sales",
      tokens: [{ v: "n" }, { op: "/" }, { n: "2" }],
    },
  ];
  const half = (units) =>
    to_spec([s], 0, { ...ctx, metric_units: units }).metrics.find(
      (m) => m.formula
    );
  assert.equal(half({ "Net Sales": "currency" }).format, "currency");
  // a metric whose unit is not known yet stays a number until it is
  assert.equal(half({}).format, "number");
  // so is one over a saved metric taken as the formula's own part, not shown (ticket 150)
  const own = new_step(SI);
  own.numbers = [
    {
      kind: "formula",
      id: "h",
      label: "Half ordered",
      parts: [{ kind: "saved", name: "Net Sales" }],
      tokens: [{ part: 0 }, { op: "/" }, { n: "2" }],
    },
  ];
  const own_half = to_spec([own], 0, {
    ...ctx,
    metric_units: { "Net Sales": "currency" },
  }).metrics[0];
  assert.equal(own_half.format, "currency");
  assert.deepEqual(own_half.parts, [
    { metric: "Net Sales", key: own_half.parts[0].key },
  ]);
  assert.equal(metric_unit({ spec: { format: "currency" } }), "currency");
  assert.equal(metric_unit({ spec: {} }), "number");
});

import { chart_type_at } from "./state.js";

test("groups of names with values of two units draw as a Bar, an axis each, not a Row of one (critic 8 O1)", () => {
  const s = new_step(SI);
  s.numbers = [
    { kind: "field", aggregate: "Sum", field: "advance_paid", id: "a" },
    { kind: "field", aggregate: "Count", id: "c" },
  ];
  s.group = [{ field: "status" }];
  const unit_of = (n) => (n.field === "advance_paid" ? "currency" : "number");
  assert.equal(auto_chart_type(s, unit_of), "Bar");
  // one unit: a Row, as before
  s.numbers = [s.numbers[1]];
  assert.equal(auto_chart_type(s, unit_of), "Row");
});

test("a step that only filters the result draws as the step it filters (ticket 166's finding 1)", () => {
  const by_month = new_step(SI);
  by_month.numbers = [{ kind: "field", aggregate: "Count", id: "c" }];
  by_month.group = [{ field: "posting_date", interval: "Monthly" }];
  const filter = new_step({ type: "Result" });
  filter.filters = [["count", ">", 0]];
  assert.equal(chart_type_at([by_month, filter], 1), "Bar");
  by_month.chart_type = "Line";
  assert.equal(chart_type_at([by_month, filter], 1), "Line");
  // a type picked on the filtering step is its own
  filter.chart_type = "Table";
  assert.equal(chart_type_at([by_month, filter], 1), "Table");
});

test("a linked Link to a tree is a tree, as the field on the source is (ticket 166's finding 2)", () => {
  const territory = {
    fieldname: "territory",
    label: "Territory",
    fieldtype: "Link",
    options: "Territory",
    tree: true,
  };
  assert.equal(linked_field("customer", ["Customer"], territory).tree, true);
  assert.equal(
    linked_field("customer", ["Customer"], { ...territory, tree: undefined })
      .tree,
    undefined
  );
});

test("a spec with a balance or a value a year before does not open as steps: it is shown read only", () => {
  const sum = {
    key: "qty",
    aggregate: "sum",
    field: "actual_qty",
    doctype: "Stock Ledger Entry",
    date_field: "posting_date",
  };
  const by_month = { time: { field: "posting_date", interval: "month" } };
  assert.ok(steps_from_spec({ version: 1, metrics: [sum], ...by_month }));
  assert.equal(
    steps_from_spec({
      version: 2,
      metrics: [{ ...sum, over_time: "to_date" }],
      ...by_month,
    }),
    null
  );
  assert.equal(
    steps_from_spec({
      version: 2,
      metrics: [sum, { ...sum, key: "ly", offset: "year" }],
      ...by_month,
    }),
    null
  );
  assert.equal(
    steps_from_spec({
      version: 2,
      metrics: [{ ...sum, show_as: "change", compare: "year" }],
      ...by_month,
    }),
    null
  );
});

test("a saved Metric's rows read as another value round-trip with its label (ticket 220, C4)", () => {
  const step = new_step(SI);
  step.numbers = [
    {
      kind: "saved",
      name: "Recurring Revenue",
      aggregate: "Sum",
      field: "net_amount",
      id: "a",
    },
  ];
  const spec = to_spec([step], 0, ctx);
  const [m] = spec.metrics;
  assert.equal(m.metric, "Recurring Revenue");
  assert.equal(m.aggregate, "sum");
  assert.equal(m.field, "net_amount");
  assert.equal(
    value_label(step.numbers[0], (f) =>
      f === "net_amount" ? "Net Amount" : f
    ),
    "Recurring Revenue: Sum of Net Amount"
  );
  // the column it makes says so too, not the Metric's name alone
  assert.equal(
    number_label(step.numbers[0], (f) =>
      f === "net_amount" ? "Net Amount" : f
    ),
    "Recurring Revenue: Sum of Net Amount"
  );
});

test("ticket 220 E4: a filter the step holds already, and with it, is not added twice", () => {
  const paid = ["status", "=", "Paid"];
  assert.equal(holds_filter([paid], ["and"], [...paid]), true);
  assert.equal(holds_filter([paid], ["and"], ["status", "=", "Unpaid"]), false);
  // one side of an "or" is not the step's own condition
  assert.equal(
    holds_filter([paid, ["x", "=", 1]], ["and", "or"], [...paid]),
    false
  );
});

import { other_source_value } from "./state.js";

test("a value of another Dataset picked in Values reads by its own date and names itself (choice 50 B)", () => {
  const fields = [
    { fieldname: "name", label: "ID", fieldtype: "Data" },
    {
      fieldname: "opened_on",
      label: "Opened On",
      fieldtype: "Date",
      is_date: true,
    },
    { fieldname: "minutes", label: "Minutes", fieldtype: "Int" },
  ];
  const source = { type: "Dataset", name: "Tickets (Desk)" };
  const count = other_source_value(source, { fields, name: "Tickets (Desk)" });
  assert.deepEqual(count, {
    kind: "field",
    dataset: "Tickets (Desk)",
    aggregate: "Count",
    date_field: "opened_on",
    label: "Count of Tickets (Desk)",
  });
  const sum = other_source_value(source, {
    aggregate: "Sum",
    field: fields[2],
    fields,
  });
  assert.equal(sum.field, "minutes");
  assert.equal(sum.label, "Sum of Minutes");
  // another DocType of the site reads it as choice 6's value does
  const doc = other_source_value(
    { type: "DocType", name: "Sales Invoice" },
    {
      fields: [{ fieldname: "posting_date", fieldtype: "Date", is_date: true }],
    }
  );
  assert.equal(doc.doctype, "Sales Invoice");
  assert.equal(doc.label, "Count of Sales Invoices");

  // beside the step's own Count, it is a metric of its own source and date, and reopens editable
  const s = new_step({ type: "Dataset", name: "Sales Invoice (ERP)" });
  s.numbers = [{ kind: "field", aggregate: "Count" }, sum];
  s.group = [{ field: "customer" }];
  const spec = to_spec([s], 0, {
    fields: [[{ fieldname: "posting_date", is_date: true }]],
  });
  const other = spec.metrics.find((m) => m.dataset === "Tickets (Desk)");
  assert.equal(other.aggregate, "sum");
  assert.equal(other.field, "minutes");
  assert.equal(other.date_field, "opened_on");
  assert.equal(other.label, "Sum of Minutes");
  // added to a grouped step that shows the product's Count, it goes beside the Count
  const g = new_step({ type: "Dataset", name: "Sales Invoice (ERP)" });
  g.group = [{ field: "customer" }];
  const added = numbers_with([g], 0, sum);
  assert.deepEqual(
    added.map((x) => x.dataset || "own"),
    ["own", "Tickets (Desk)"]
  );
  const back = steps_from_spec(spec);
  assert.ok(back, "opens in Explore, not read-only");
  assert.equal(back[0].numbers[1].dataset, "Tickets (Desk)");
  assert.equal(back[0].numbers[1].field, "minutes");

  // narrowed by "Only where…" on its own source's field (ticket 241): its own filter, never the
  // step's, and it reopens narrowed
  const narrowed = new_step({ type: "Dataset", name: "Sales Invoice (ERP)" });
  narrowed.numbers = [
    { kind: "field", aggregate: "Count" },
    { ...count, where: [["minutes", ">", 30]] },
  ];
  narrowed.group = [{ field: "customer" }];
  const nspec = to_spec([narrowed], 0, {
    fields: [[{ fieldname: "posting_date", is_date: true }]],
  });
  const own = nspec.metrics.find((m) => m.dataset === "Tickets (Desk)");
  assert.deepEqual(own.filters, [["minutes", ">", 30]]);
  assert.equal(nspec.metrics.find((m) => m !== own).filters, undefined);
  assert.deepEqual(nspec.filters || [], []);
  assert.deepEqual(steps_from_spec(nspec)[0].numbers[1].where, [
    ["minutes", ">", 30],
  ]);
});
