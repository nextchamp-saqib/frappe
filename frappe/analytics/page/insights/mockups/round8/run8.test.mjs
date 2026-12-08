import { test } from "node:test";
import assert from "node:assert/strict";

import { compounded, keep_rows, order_rows, top_rows } from "./run8.js";

const ROWS = [
  { name: "a", region: "North", revenue: 300 },
  { name: "b", region: "South", revenue: 500 },
  { name: "c", region: "North", revenue: 900 },
  { name: "d", region: "South", revenue: 100 },
];

test("rows ordered by two columns: a tie on the first is broken by the second", () => {
  const by = order_rows(ROWS, [
    { key: "region", desc: false },
    { key: "revenue", desc: true },
  ]);
  assert.deepEqual(
    by.map((r) => r.name),
    ["c", "a", "b", "d"]
  );
  assert.deepEqual(
    order_rows(ROWS, [{ key: "revenue", desc: false }]).map((r) => r.name),
    ["d", "a", "b", "c"]
  );
});

test("the first few, the last few, and the rest as one row Others", () => {
  const top = top_rows(ROWS, {
    key: "revenue",
    n: 2,
    others: true,
    label_key: "name",
  });
  assert.deepEqual(
    top.map((r) => [r.name, r.revenue]),
    [
      ["c", 900],
      ["b", 500],
      ["Others (2)", 400],
    ]
  );
  const bottom = top_rows(ROWS, {
    key: "revenue",
    n: 1,
    from: "bottom",
    label_key: "name",
  });
  assert.deepEqual(
    bottom.map((r) => r.name),
    ["d"]
  );
  // nothing left: no Others row
  assert.equal(
    top_rows(ROWS, { key: "revenue", n: 4, others: true, label_key: "name" })
      .length,
    4
  );
});

test("a condition on a value keeps the rows that pass it", () => {
  assert.deepEqual(
    keep_rows(ROWS, { key: "revenue", op: "above", value: 300 }).map(
      (r) => r.name
    ),
    ["b", "c"]
  );
  assert.equal(keep_rows(ROWS, null).length, 4);
});

test("a growth over three months, compounded: the rate each month that gives the last", () => {
  // 100 -> 133.1 over three steps is 10% a month
  assert.equal(compounded([100, 105, 120, 133.1]), 10);
  assert.equal(compounded([0, 5, 9]), null);
  assert.equal(compounded([50]), null);
});
