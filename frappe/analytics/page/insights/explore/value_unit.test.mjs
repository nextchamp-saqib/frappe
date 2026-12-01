// node --test frappe/analytics/page/insights/explore/value_unit.test.mjs
// A value's unit by one rule, whatever its parts are (grammar U5, critic 6 #7): the table of part
// kinds against operators.
import assert from "node:assert/strict";
import test from "node:test";

import { value_unit } from "./state.js";

const TYPES = { grand_total: "Currency", total_qty: "Float", gap: "Currency" };
const PARTS = {
  // a sum of an amount, a sum of a plain number, a count
  amount: {
    kind: "field",
    aggregate: "Sum",
    field: "grand_total",
    id: "amount",
  },
  number: { kind: "field", aggregate: "Sum", field: "total_qty", id: "number" },
  count: { kind: "field", aggregate: "Count", id: "count" },
  // a value that names its currency, a sum of a new column that is an amount
  said: {
    kind: "field",
    aggregate: "Sum",
    field: "total_qty",
    currency: "INR",
    id: "said",
  },
  made: { kind: "field", aggregate: "Sum", field: "gap", id: "made" },
  // saved metrics, in their Format
  metric: { kind: "saved", name: "Net Sales", id: "metric" },
  metric_n: { kind: "saved", name: "Sales Invoices", id: "metric_n" },
  // a value of another DocType, whose fields this step does not know: its Format is not guessed
  other: {
    kind: "field",
    aggregate: "Sum",
    field: "grand_total",
    doctype: "Sales Order",
    id: "other",
  },
};
// a formula over each: half of it (an amount stays an amount)
for (const [k, p] of Object.entries({ ...PARTS })) {
  PARTS[`half_${k}`] = {
    kind: "formula",
    tokens: [{ v: p.id }, { op: "/" }, { n: "2" }],
    id: `half_${k}`,
  };
}
const ctx = {
  field_type: (f, n) => (n.doctype ? null : TYPES[f]),
  metric_units: { "Net Sales": "currency", "Sales Invoices": "number" },
  values: Object.values(PARTS),
};
const own = {
  amount: "currency",
  number: "number",
  count: "number",
  said: "currency",
  made: "currency",
  metric: "currency",
  metric_n: "number",
  other: "number",
};
const unit = (n) => value_unit(n, ctx);
const formula = (a, op, b) => ({
  kind: "formula",
  tokens: [a, { op }, b],
  id: "f",
});

test("each kind of part is in its own unit, and half of it too", () => {
  for (const [k, u] of Object.entries(own)) {
    assert.equal(unit(PARTS[k]), u, k);
    assert.equal(unit(PARTS[`half_${k}`]), u, `half of ${k}`);
  }
});

test("each kind of part against each operator, as U5 says", () => {
  const two = { n: "2" };
  for (const [k, u] of Object.entries(own)) {
    const p = { v: PARTS[k].id };
    const f = { v: `half_${k}` };
    // with a plain number: + − × ÷ keep the unit
    for (const op of ["+", "-", "*", "/"])
      assert.equal(unit(formula(p, op, two)), u, `${k} ${op} 2`);
    // with itself, or with a formula over it: + and − keep it; ÷ is a ratio, a number
    for (const b of [p, f]) {
      assert.equal(unit(formula(p, "-", b)), u, `${k} − ${b.v}`);
      assert.equal(unit(formula(p, "+", b)), u, `${k} + ${b.v}`);
      assert.equal(unit(formula(p, "/", b)), "number", `${k} ÷ ${b.v}`);
    }
  }
  // an amount ÷ a count is an amount (an average); a count × an amount is one
  assert.equal(unit(formula({ v: "amount" }, "/", { v: "count" })), "currency");
  assert.equal(
    unit(formula({ v: "half_metric" }, "/", { v: "half_count" })),
    "currency"
  );
  assert.equal(unit(formula({ v: "count" }, "*", { v: "metric" })), "currency");
  // an amount × an amount is not an amount
  assert.equal(unit(formula({ v: "amount" }, "*", { v: "amount" })), "number");
});

test("a formula over a formula over a saved metric is an amount (critic 6 #7)", () => {
  // Net Sales, Half of net sales = Net Sales ÷ 2, Still owed = Net Sales − Half of net sales
  const still = formula({ v: "metric" }, "-", { v: "half_metric" });
  assert.equal(unit(still), "currency");
  // one over it again
  const values = [...ctx.values, { ...still, id: "still" }];
  assert.equal(
    value_unit(formula({ v: "still" }, "*", { n: "3" }), { ...ctx, values }),
    "currency"
  );
  // a unit the person picked wins over what the parts give
  assert.equal(unit({ ...still, format: "number" }), "number");
  // a formula's own part, a saved metric, is in its Format
  assert.equal(
    unit({
      kind: "formula",
      tokens: [{ part: 0 }, { op: "/" }, { n: "2" }],
      parts: [{ kind: "saved", name: "Net Sales" }],
    }),
    "currency"
  );
  // a formula that names itself through another is not followed round
  const a = { kind: "formula", tokens: [{ v: "b" }], id: "a" };
  const b = { kind: "formula", tokens: [{ v: "a" }], id: "b" };
  assert.equal(value_unit(a, { ...ctx, values: [a, b] }), "number");
});

test("the spec writes a formula over a formula in the unit the editor shows", async () => {
  const { new_step, to_spec } = await import("./state.js");
  const s = new_step({ type: "DocType", name: "Sales Invoice" });
  s.numbers = [
    { kind: "saved", name: "Net Sales", id: "ns" },
    {
      kind: "formula",
      label: "Half of net sales",
      tokens: [{ v: "ns" }, { op: "/" }, { n: "2" }],
      id: "half",
    },
    {
      kind: "formula",
      label: "Still owed",
      tokens: [{ v: "ns" }, { op: "-" }, { v: "half" }],
      id: "still",
    },
  ];
  // the later formula first: its part is worked out, not read from a spec not written yet
  s.numbers = [s.numbers[0], s.numbers[2], s.numbers[1]];
  const spec = to_spec([s], 0, {
    fields: [[]],
    metric_units: { "Net Sales": "currency" },
  });
  assert.deepEqual(
    spec.metrics.map((m) => m.format || null),
    [null, "currency", "currency"]
  );
});
