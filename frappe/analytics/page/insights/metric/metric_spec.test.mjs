// node --test frappe/analytics/page/insights/metric/metric_spec.test.mjs

import assert from "node:assert/strict";
import { test } from "node:test";

import {
  list_words,
  metric_fields,
  metric_inline,
  metric_spec,
  narrowed_kind,
  narrows,
} from "./metric_spec.js";

const ROWS = {
  version: 1,
  doctype: "Sales Invoice Item",
  parent_doctype: "Sales Invoice",
  aggregate: "sum",
  field: "amount",
  filters: [["parent.docstatus", "!=", 2]],
  date_field: "parent.posting_date",
  format: "currency",
  precision: 1,
  good_direction: "higher",
};

test("a stored metric reads back as it was stored through the page's fields", () => {
  const fields = metric_fields(ROWS);
  assert.equal(fields.aggregate, "Sum");
  assert.equal(fields.parent_doctype, "Sales Invoice");
  assert.equal(fields.good_direction, "Higher");
  assert.equal(fields.decimals, "1");
  assert.deepEqual(metric_spec(fields), ROWS);
  const count = { version: 1, doctype: "ToDo", aggregate: "count" };
  assert.deepEqual(metric_spec(metric_fields(count)), count);
});

test("a formula is typed with Metric names and stored with its parts", () => {
  const fields = {
    type: "Formula",
    formula: "{Net Sales} / {Orders} * 100",
    format: "Percent",
  };
  const stored = metric_spec(fields);
  assert.deepEqual(stored, {
    version: 1,
    formula: "{net_sales} / {orders} * 100",
    parts: [
      { metric: "Net Sales", key: "net_sales" },
      { metric: "Orders", key: "orders" },
    ],
    format: "percent",
  });
  assert.equal(metric_fields(stored).formula, fields.formula);
});

test("a formula's part keeps its key after the part was renamed", () => {
  const before = {
    version: 1,
    formula: "{net_sales} / {orders}",
    parts: [
      { metric: "Revenue", key: "net_sales" },
      { metric: "Orders", key: "orders" },
    ],
  };
  const fields = metric_fields(before);
  assert.equal(fields.formula, "{Revenue} / {Orders}");
  assert.deepEqual(metric_spec(fields, before), before);
});

test("a Metric's decimals are its places, as the spec reads a saved one", () => {
  const fields = {
    type: "Formula",
    formula: "{A} / {B}",
    format: "Percent",
    decimals: "1",
  };
  assert.equal(metric_inline(fields, "Conversion").precision, 1);
  assert.equal(
    metric_inline({ ...fields, decimals: "" }, "Conversion").precision,
    undefined
  );
  assert.equal(metric_inline(fields, "Conversion").key, "conversion");
  assert.equal(metric_inline(fields, "Conversion").version, undefined);
});

test("a balance made by the API keeps its over_time through the page, as a version 2 spec", () => {
  const stored = {
    version: 2,
    doctype: "Stock Ledger Entry",
    aggregate: "sum",
    field: "actual_qty",
    date_field: "posting_date",
    over_time: "to_date",
  };
  const fields = metric_fields(stored);
  assert.equal(fields.over_time, "to_date");
  assert.deepEqual(metric_spec(fields), stored);
});

test("a Dataset's amount in one currency reads back as stored, and only a sum, an average, a lowest or a highest converts", () => {
  const stored = {
    version: 2,
    dataset: "Bills",
    aggregate: "sum",
    field: "amount",
    date_field: "bill_date",
    convert: { to: "USD", rates: { dataset: "Rates" } },
    format: "currency",
  };
  const fields = metric_fields(stored);
  assert.equal(fields.convert_to, "USD");
  assert.equal(fields.convert_rates, "Rates");
  assert.deepEqual(metric_spec(fields), stored);
  assert.equal(
    metric_spec({ ...fields, aggregate: "Count", field: null }).convert,
    undefined
  );
  assert.equal(metric_spec({ ...fields, date_field: null }).convert, undefined);
  assert.equal(metric_spec({ ...fields, convert_to: null }).convert, undefined);
});

test("a DocType's amount in one currency, its rates from Currency Exchange, reads back as stored (ticket 212)", () => {
  const stored = {
    version: 2,
    doctype: "Sales Invoice",
    aggregate: "sum",
    field: "base_net_total",
    date_field: "posting_date",
    convert: { to: "USD", rates: { doctype: "Currency Exchange" } },
    format: "currency",
  };
  const fields = { ...metric_fields(stored), document_type: "Sales Invoice" };
  assert.equal(fields.convert_rates, "doctype:Currency Exchange");
  assert.deepEqual(metric_spec(fields), stored);
  assert.deepEqual(
    metric_spec({ ...fields, convert_rates: "Exchange Rates" }).convert.rates,
    { dataset: "Exchange Rates" }
  );
});

test("a formula that reads a part periods before is kept as made, a formula, not a share (ticket 220, C2)", () => {
  const growth = {
    version: 3,
    formula: "({p1} / {p2}) ^ (1 / 3) - 1",
    parts: [
      { metric: "Recurring Revenue", key: "p1" },
      { metric: "Recurring Revenue", key: "p2", offset: { periods: 3 } },
    ],
    format: "percent",
  };
  assert.equal(narrows(growth), true);
  assert.equal(narrowed_kind(growth), "formula");
  const fields = metric_fields(growth);
  assert.deepEqual(metric_spec(fields), growth);
  const share = {
    formula: "{part} / {whole}",
    parts: [
      { metric: "Trial Signups", key: "part", filters: [["paid", "=", 1]] },
      { metric: "Trial Signups", key: "whole" },
    ],
  };
  assert.equal(narrowed_kind(share), "share");
  assert.equal(
    narrows({
      formula: "{a} - {b}",
      parts: [
        { metric: "A", key: "a" },
        { metric: "B", key: "b" },
      ],
    }),
    false
  );
});

test("each Metric's row says how it counts and what it reads, whatever its kind (ticket 231)", () => {
  const ways = { Sum: "Sum", Count: "Count" };
  assert.deepEqual(list_words(ROWS, "Sales Invoice Item", ways), {
    how: "Sum",
    reads: "Sales Invoice Item",
  });
  assert.deepEqual(
    list_words(
      { version: 3, dataset: "Bills", aggregate: "count" },
      null,
      ways
    ),
    { how: "Count", reads: "Dataset Bills" }
  );
  assert.deepEqual(
    list_words(
      { version: 3, metric: "Trial Signups", filters: [["x", "=", 1]] },
      null,
      ways
    ),
    { how: "Variant", reads: "Metric Trial Signups" }
  );
  const share = {
    version: 3,
    formula: "{part} / {whole}",
    parts: [
      { key: "part", metric: "Trial Signups", filters: [["set_up", ">=", 1]] },
      { key: "whole", metric: "Trial Signups" },
    ],
  };
  assert.deepEqual(list_words(share, null, ways), {
    how: "Share",
    reads: "Metric Trial Signups",
  });
  assert.deepEqual(
    list_words(
      {
        version: 3,
        formula: "{a} / {b}",
        parts: [
          { key: "a", metric: "Sales Orders" },
          { key: "b", metric: "Quotations" },
        ],
      },
      null,
      ways
    ),
    { how: "Formula", reads: "Metrics Sales Orders, Quotations" }
  );
});
