import { test } from "node:test";
import assert from "node:assert/strict";

import { made_from_spec, why_fixed } from "./made_from.js";

const COUNT = { aggregate: "count", doctype: "Sales Invoice" };

test("a chart Explore cannot change says why, in a person's words", () => {
  assert.equal(
    why_fixed({ metrics: [COUNT], calculated: [{ name: "x" }] }),
    "it has a new column"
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
      metrics: [COUNT, { aggregate: "count", doctype: "Sales Order" }],
    }),
    "it reads more than one DocType or Metric"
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
  assert.equal(
    why_fixed({ metrics: [{ metric: "Leads" }, { metric: "Opportunities" }] }),
    "it reads more than one DocType or Metric"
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
