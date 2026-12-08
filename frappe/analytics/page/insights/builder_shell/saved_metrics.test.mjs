// node --test frappe/analytics/page/insights/builder_shell/saved_metrics.test.mjs

import assert from "node:assert/strict";
import { test } from "node:test";

import { saved_metric_rows } from "./saved_metrics.js";
import { search_groups } from "./option_list.js";

const SAVED = [
  { name: "Net Sales", doctype: "Sales Invoice", certified: 1 },
  { name: "Order Value", doctype: "Sales Order", certified: 1 },
  { name: "Sales Returns", doctype: "Sales Invoice", certified: 0 },
  { name: "Margin", doctype: null, certified: 0 },
];

test("the source's certified metrics come first; any other is found by name, with its DocType (critic 5 #6)", () => {
  const { certified, search } = saved_metric_rows(SAVED, "Sales Invoice");
  assert.deepEqual(
    certified.map((r) => r.key),
    ["saved:Net Sales"]
  );
  assert.deepEqual(
    search.map((r) => [r.key, r.hint]),
    [
      ["saved:Order Value", "Sales Order"],
      ["saved:Sales Returns", "saved metric"],
      ["saved:Margin", "several DocTypes"],
    ]
  );
  const level = {
    groups: [{ label: "Certified metrics", items: certified }],
    search_only: search,
    search_only_label: "Of a field",
  };
  assert.deepEqual(
    search_groups(level, "order value").map((g) => [
      g.label,
      g.items.map((i) => i.key),
    ]),
    [["Saved metrics", ["saved:Order Value"]]]
  );
});

test("a level's hint says how it reads, and a long name gives way to it (ticket 197)", () => {
  const stock = {
    name: "Stock",
    metric_name: "Stock Quantity On Hand In Every Warehouse",
    doctype: "Bin",
    certified: 1,
    over_time: "to_date",
  };
  const sales = {
    name: "Sales",
    metric_name: "Sales",
    doctype: "Bin",
    certified: 1,
  };
  const { certified } = saved_metric_rows([stock, sales], "Bin");
  assert.deepEqual(
    certified.map((r) => [r.hint, r.hint_whole]),
    [
      ["at month end", true],
      ["", undefined],
    ]
  );
});

test("a level by month keeps its name whole: its hint gives way (ticket 227)", () => {
  const nrr = {
    name: "Net Recurring Revenue",
    metric_name: "Net Recurring Revenue",
    doctype: "Bin",
    certified: 1,
    over_time: "snapshot",
    grain: "month",
  };
  const [row] = saved_metric_rows([nrr], "Bin").certified;
  assert.deepEqual([row.hint, row.hint_whole], ["level by month", undefined]);
});
