import { test } from "node:test";
import assert from "node:assert/strict";

import { made_from_spec, made_from_steps, why_fixed } from "./made_from.js";

const COUNT = { aggregate: "count", doctype: "Sales Invoice" };

test("a chart Explore cannot change says why, in a person's words", () => {
  assert.equal(
    why_fixed({ metrics: [COUNT], calculated: [{ name: "x" }] }),
    "it has a column of its own"
  );
  assert.equal(
    why_fixed({
      metrics: [COUNT],
      filters: [
        {
          any: [
            ["status", "=", "Paid"],
            {
              all: [
                ["a", "=", 1],
                ["b", "=", 2],
              ],
            },
          ],
        },
      ],
    }),
    "a filter matches any of several conditions"
  );
  assert.equal(
    why_fixed({
      metrics: [
        {
          ...COUNT,
          filters: [
            {
              any: [
                ["status", "=", "Paid"],
                ["x", "=", 1],
              ],
            },
          ],
        },
      ],
    }),
    "a filter matches any of several conditions"
  );
  assert.equal(
    why_fixed({
      metrics: [
        COUNT,
        {
          aggregate: "count",
          doctype: "Sales Invoice Item",
          parent_doctype: "Sales Invoice",
        },
      ],
    }),
    "Sales Invoice Item is a child table read beside Sales Invoice"
  );
  assert.equal(
    why_fixed({
      metrics: [
        {
          key: "avg",
          label: "Average Net Sales",
          formula: "{sales} / {customers}",
          parts: [
            { key: "sales", label: "Net Sales", metric: "Net Sales" },
            {
              key: "customers",
              label: "Customers",
              metric: "Active Customers",
            },
          ],
        },
      ],
    }),
    "it works out Average Net Sales as Net Sales / Customers"
  );
  // RP-B1: its formula is one Explore can show; the step beside a DocType is not
  assert.equal(
    why_fixed({
      metrics: [
        { key: "new", label: "New", step: "first invoice", aggregate: "count" },
        {
          key: "billed",
          label: "Billed",
          doctype: "Sales Invoice",
          aggregate: "count_distinct",
          field: "customer",
        },
        { key: "returning", label: "Returning", formula: "{billed} - {new}" },
      ],
      steps: {
        "first invoice": {
          metrics: [
            {
              key: "first",
              doctype: "Sales Invoice",
              aggregate: "min",
              field: "posting_date",
            },
          ],
          group_by: ["customer"],
        },
      },
    }),
    "it reads New from the step “first invoice” beside Billed from Sales Invoice"
  );
  assert.equal(
    why_fixed({ metrics: [{ metric: "Leads" }, { metric: "Opportunities" }] }),
    "it reads a Metric you cannot open"
  );
});

test("a list is made from its source's rows", () => {
  const list = {
    source: { doctype: "Sales Order" },
    columns: ["name", "customer"],
  };
  assert.deepEqual(
    made_from_spec(list, (s) => s),
    [{ label: "Sales Order", kind: "Source", icon: "lucide-table" }]
  );
});

test("a chart on a Dataset says it reads the Dataset", () => {
  const spec = {
    version: 2,
    metrics: [{ key: "n", dataset: "Document Changes", aggregate: "count" }],
    group_by: ["ref_doctype"],
  };
  assert.deepEqual(
    made_from_spec(spec, (s) => s).map((m) => [m.label, m.kind]),
    [["Document Changes", "Dataset"]]
  );
  assert.deepEqual(
    made_from_steps(
      [{ source: { type: "Dataset", name: "Document Changes" } }],
      (s) => s
    ).map((m) => m.kind),
    ["Dataset"]
  );
});

test("a balance, a value a year before and a change against one open read only, and say so", () => {
  const stock = {
    key: "stock",
    label: "Stock Qty",
    aggregate: "sum",
    field: "actual_qty",
    doctype: "Stock Ledger Entry",
    date_field: "posting_date",
  };
  assert.equal(
    why_fixed({ metrics: [{ ...stock, over_time: "to_date" }] }),
    "Stock Qty is a balance, read up to each period's end"
  );
  assert.equal(
    why_fixed({
      metrics: [
        stock,
        { ...stock, key: "ly", label: "Last year", offset: "year" },
      ],
    }),
    "Last year is read a year before"
  );
  assert.equal(
    why_fixed({
      metrics: [
        {
          key: "s",
          metric: "Net Sales",
          show_as: "percent_change",
          compare: "year",
        },
      ],
    }),
    "Net Sales is a change against a year before"
  );
});
