import { test } from "node:test";
import assert from "node:assert/strict";

import { currencies_of, pivot } from "./pivot.js";

const ROWS = [
  { customer: "Agra Builders", month: "Oct", net: 100 },
  { customer: "Agra Builders", month: "Nov", net: 50 },
  { customer: "Sunrise Cables", month: "Nov", net: 20 },
];

test("a row each down, a column each across, in the order the columns first come", () => {
  const p = pivot(ROWS, { down: "customer", across: "month", value: "net" });
  assert.deepEqual(p.columns, ["Oct", "Nov"]);
  assert.deepEqual(
    p.rows.map((r) => [r.label, r.cells, r.total]),
    [
      ["Agra Builders", { Oct: 100, Nov: 50 }, 150],
      ["Sunrise Cables", { Nov: 20 }, 20],
    ]
  );
});

test("one total row adds each column down, and the corner adds them all", () => {
  const p = pivot(ROWS, { down: "customer", across: "month", value: "net" });
  assert.equal(p.totals.length, 1);
  assert.deepEqual(p.totals[0].cells, { Oct: 100, Nov: 70 });
  assert.equal(p.totals[0].total, 170);
});

test("two currencies: a row is of one currency, and a total row is one per currency", () => {
  const rows = [
    { customer: "Agra Builders", month: "Nov", net: 100, cur: "INR" },
    { customer: "Gulf Fasteners LLC", month: "Nov", net: 7, cur: "USD" },
    { customer: "Gulf Fasteners LLC", month: "Oct", net: 3, cur: "USD" },
  ];
  assert.deepEqual(currencies_of(rows, "cur"), ["INR", "USD"]);
  const p = pivot(rows, {
    down: "customer",
    across: "month",
    value: "net",
    currency: "cur",
  });
  assert.deepEqual(
    p.totals.map((t) => [t.currency, t.total]),
    [
      ["INR", 100],
      ["USD", 10],
    ]
  );
  assert.equal(p.rows.find((r) => r.currency === "USD").total, 10);
  // no rupee row in October: its total there is not a 0
  assert.deepEqual(p.totals[0].cells, { Nov: 100 });
});

test("a customer in two currencies is two rows, never one added total", () => {
  const rows = [
    { customer: "Agra Builders", month: "Nov", net: 100, cur: "INR" },
    { customer: "Agra Builders", month: "Nov", net: 5, cur: "USD" },
  ];
  const p = pivot(rows, {
    down: "customer",
    across: "month",
    value: "net",
    currency: "cur",
  });
  assert.deepEqual(
    p.rows.map((r) => [r.label, r.currency, r.total]),
    [
      ["Agra Builders", "INR", 100],
      ["Agra Builders", "USD", 5],
    ]
  );
});
