import { test } from "node:test";
import assert from "node:assert/strict";

import { home_options } from "./home_search.js";

const groups = () => [
  {
    label: "Metrics",
    shown: 6,
    items: [
      {
        key: "metric:aiv",
        label: "Average Invoice Value",
        hint: "Metric of Sales Invoice",
        terms: "Net Sales divided by the number of invoices",
      },
      { key: "metric:ns", label: "Net Sales", hint: "Metric of Sales Invoice" },
      {
        key: "metric:mns",
        label: "Monthly Net Sales",
        hint: "Metric of Sales Invoice",
      },
    ],
  },
  {
    label: "Charts",
    shown: 6,
    items: [
      {
        key: "chart:ns",
        label: "Net Sales by Month",
        hint: "Bar",
        hint_searched: false,
      },
    ],
  },
];

test("the name as typed comes first, a name that only mentions it in its description last", () => {
  const keys = home_options(groups(), "Net Sales").map((o) => o.key);
  assert.deepEqual(keys, ["metric:ns", "metric:mns", "metric:aiv", "chart:ns"]);
});

test("the group with the name as typed comes first", () => {
  const g = groups();
  g[1].items.push({ key: "chart:exact", label: "Sales", hint_searched: false });
  g[0].items = g[0].items.filter((it) => it.key !== "metric:ns");
  const options = home_options(g, "sales");
  assert.equal(options[0].key, "chart:exact");
  assert.equal(options[0].group, "Charts");
});

test("each group keeps its count after ranking, so the best rows are the ones kept", () => {
  const g = [
    {
      label: "Charts",
      shown: 1,
      items: [
        { key: "a", label: "Gross and Net Sales" },
        { key: "b", label: "Net Sales" },
      ],
    },
  ];
  assert.deepEqual(
    home_options(g, "net sales").map((o) => o.key),
    ["b"]
  );
});
