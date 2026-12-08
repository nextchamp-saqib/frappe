// node --test frappe/analytics/page/insights/explore/number_span.test.mjs
import assert from "node:assert/strict";
import test from "node:test";

import { new_step, to_spec } from "./state.js";
import { number_span, set_span, span_words, spans_of } from "./number_span.js";

// the demo's "Recurring Revenue, 3-Month Growth Compounded", as its chart keeps its steps
function growth() {
  const s = new_step({ type: "Dataset", name: "Subscription Bills" });
  Object.assign(s, {
    group: [{ field: "period_month", interval: "Monthly" }],
    numbers: [
      { kind: "saved", name: "Recurring Revenue", id: "rr" },
      {
        kind: "formula",
        label: "3-Month Growth, Compounded",
        tokens: [
          { p: "(" },
          { v: "rr" },
          { op: "/" },
          { v: "rr@before" },
          { p: ")" },
          { op: "^" },
          { p: "(" },
          { n: "1" },
          { op: "/" },
          { n: "3" },
          { p: ")" },
          { op: "-" },
          { n: "1" },
        ],
        format: "percent",
        id: "g",
      },
    ],
    year_before: "beside",
    year_back: 3,
    date_field: "period_month",
    range: { last: 12, unit: "month" },
  });
  return s;
}
const ctx = { label_of: (i, f) => f, metric_units: {} };

test("42 A: a Number whose formula reads 3 months before says its span on the value", () => {
  const span = number_span(growth(), "Number");
  assert.deepEqual(span, { n: 3, grain: "month", ids: ["g"] });
  assert.equal(span_words(span), "over 3 months");
  assert.equal(span_words({ n: 1, grain: "month" }), "over a month");
  assert.deepEqual(spans_of(span), [3, 6, 12]);
  assert.deepEqual(spans_of({ n: 5, grain: "month" }), [3, 5, 6, 12]);
});

test("42 A: a chart, a Number grouped by more than its date, or one with no formula before, has none", () => {
  assert.equal(number_span(growth(), "Line"), null);
  const two = growth();
  two.group.push({ field: "company" });
  assert.equal(number_span(two, "Number"), null);
  const plain = growth();
  plain.numbers = plain.numbers.slice(0, 1);
  assert.equal(number_span(plain, "Number"), null);
});

test("42 A: the span on the value changes nothing in the spec", () => {
  // the panel only reads the step: the spec it saves is the one before
  const s = growth();
  const before = JSON.stringify(to_spec([s], 0, ctx));
  number_span(s, "Number");
  assert.equal(JSON.stringify(to_spec([s], 0, ctx)), before);
});

test("42 A: a span picked reads that far back, the compounding's root with it", () => {
  const s = growth();
  set_span(s, 6);
  assert.equal(s.year_back, 6);
  const f = s.numbers[1];
  assert.equal(f.tokens[9].n, "6");
  // a token with no N follows the step's
  assert.equal(f.tokens[3].v, "rr@before");
  assert.equal(number_span(s, "Number").n, 6);
  const spec = to_spec([s], 0, ctx);
  const formula = spec.metrics.find((m) => m.formula);
  assert.match(formula.formula, /\^ \(1 \/ 6\)/);
});

test("42 A: a span the period cannot reach back to is no span to pick", async () => {
  const { span_most } = await import("./number_span.js");
  assert.equal(span_most(growth(), "month"), 12);
  const s = growth();
  s.range = { calendar: "current", unit: "year" };
  assert.equal(span_most(s, "month"), null);
});

test("42 A review: a name that says the span says the new one; another name stays", async () => {
  const { span_named } = await import("./number_span.js");
  assert.equal(
    span_named("3-Month Growth, Compounded", 3, 6, "month"),
    "6-Month Growth, Compounded"
  );
  assert.equal(
    span_named("Growth over 3 months", 3, 12, "month"),
    "Growth over 12 months"
  );
  assert.equal(
    span_named("Growth over 3 months", 3, 1, "month"),
    "Growth over 1 month"
  );
  assert.equal(
    span_named("Top 3 Monthly Growth", 3, 6, "month"),
    "Top 3 Monthly Growth"
  );
  assert.equal(
    span_named("Compounded growth", 3, 6, "month"),
    "Compounded growth"
  );
  const s = growth();
  set_span(s, 6);
  assert.equal(s.numbers[1].label, "6-Month Growth, Compounded");
});
