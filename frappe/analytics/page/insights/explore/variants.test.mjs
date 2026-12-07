// node --test frappe/analytics/page/insights/explore/variants.test.mjs
// A saved Metric narrowed in a chart, a share of a value, and a formula over a value N periods
// before (ticket 217, `mvp/defined-once-design.md` D6 and D7).
import assert from "node:assert/strict";
import test from "node:test";

import { saved_metric_rows } from "../builder_shell/saved_metrics.js";
import { names_of } from "./formula.js";
import {
  metrics_version,
  new_step,
  number_label,
  steps_from_spec,
  to_spec,
} from "./state.js";
import { back_words } from "./year_before.js";

const WS = { type: "DocType", name: "Workspace" };
const fields = [
  { fieldname: "signed_up", fieldtype: "Date", is_date: true },
  { fieldname: "country", fieldtype: "Data", can_group: true },
  { fieldname: "days_to_first_paid", fieldtype: "Int" },
];
const ctx = { fields: [fields] };
const info = () => ({ doctype: "Workspace", date_field: "signed_up" });
const INDIA = ["country", "=", "India"];

test("a saved Metric narrowed here says so in its name and its spec", () => {
  const n = { kind: "saved", name: "Trial Signups", where: [INDIA] };
  assert.equal(number_label(n), "Trial Signups · country is India");
  const s = new_step(WS);
  s.numbers = [{ ...n, id: "a" }];
  const spec = to_spec([s], 0, ctx);
  assert.equal(spec.version, 3);
  assert.deepEqual(spec.metrics[0], {
    metric: "Trial Signups",
    label: "Trial Signups · country is India",
    key: "trial_signups_country_is_india",
    filters: [INDIA],
  });
  // it opens again as it was
  const back = steps_from_spec(spec, info);
  assert.deepEqual(back[0].numbers[0].where, [INDIA]);
  assert.equal(
    number_label(back[0].numbers[0]),
    "Trial Signups · country is India"
  );
});

test("a share: its part's filter, and its only-where on both sides", () => {
  const s = new_step(WS);
  const base = { kind: "saved", name: "Trial Signups" };
  s.numbers = [
    { ...base, id: "b" },
    {
      kind: "formula",
      id: "f",
      label: "Share of Trial Signups where Days to First Paid at most 30",
      tokens: [{ part: 0 }, { op: "/" }, { part: 1 }],
      parts: [{ ...base, where: [["days_to_first_paid", "<=", 30]] }, base],
      where: [["signed_up", "<=", { ago: 30, unit: "day" }]],
      format: "percent",
    },
  ];
  const spec = to_spec([s], 0, ctx);
  assert.equal(spec.version, 3);
  const m = spec.metrics[1];
  assert.match(m.formula, /^\{(\w+_1)\} \/ \{(\w+_2)\}$/);
  assert.deepEqual(m.parts[0].filters, [["days_to_first_paid", "<=", 30]]);
  assert.equal(m.parts[1].filters, undefined);
  assert.deepEqual(m.filters, [["signed_up", "<=", { ago: 30, unit: "day" }]]);
  const back = steps_from_spec(spec, info)[0].numbers[1];
  assert.deepEqual(back.where, m.filters);
  assert.deepEqual(back.parts[0].where, m.parts[0].filters);
});

test("old specs keep their version", () => {
  assert.equal(metrics_version([{ metric: "A" }]), 1);
  assert.equal(metrics_version([{ metric: "A", offset: { periods: 3 } }]), 2);
  assert.equal(
    metrics_version([
      { formula: "{a}", parts: [{ metric: "A", filters: [INDIA] }] },
    ]),
    3
  );
});

test("a formula over a value 3 months before rests on that value", () => {
  assert.deepEqual(
    [...names_of({ tokens: [{ v: "x" }, { op: "/" }, { v: "x@before" }] })],
    ["x"]
  );
  assert.equal(back_words(1, "month"), "1 month before");
  assert.equal(back_words(3, "month"), "3 months before");
  const s = new_step(WS);
  s.group = [{ field: "signed_up", interval: "Monthly" }];
  s.year_before = "beside";
  s.year_back = 3;
  s.numbers = [
    { kind: "saved", name: "Recurring Revenue", id: "r" },
    {
      kind: "formula",
      id: "g",
      label: "Growth",
      tokens: [
        { p: "(" },
        { v: "r" },
        { op: "/" },
        { v: "r@before" },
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
    },
  ];
  const spec = to_spec([s], 0, ctx);
  const growth = spec.metrics.find((m) => m.formula);
  assert.equal(
    growth.formula,
    "({recurring_revenue} / {recurring_revenue_3_before}) ^ (1 / 3) - 1"
  );
  assert.ok(spec.metrics.some((m) => m.key === "recurring_revenue_3_before"));
  const back = steps_from_spec(spec, info)[0];
  assert.equal(back.year_back, 3);
  const g = back.numbers.find((n) => n.kind === "formula");
  const r = back.numbers.find((n) => n.kind === "saved");
  assert.deepEqual(g.tokens[3], { v: `${r.id}@before:3` });

  // 6 on the step, or "beside it" off: the formula keeps its own 3, read as a part of its own
  for (const [mode, back] of [
    ["beside", 6],
    [null, null],
  ]) {
    const again = steps_from_spec(spec, info)[0];
    again.year_before = mode;
    again.year_back = back;
    const out = to_spec([again], 0, ctx);
    const f = out.metrics.find((m) => m.formula);
    const own = f.parts.find((p) => p.offset);
    assert.deepEqual(own.offset, { periods: 3 });
    assert.equal(own.metric, "Recurring Revenue");
    assert.equal(
      f.formula,
      `({recurring_revenue} / {${own.key}}) ^ (1 / 3) - 1`
    );
    // and it opens again as the same token
    const reopened = steps_from_spec(out, info)[0];
    const g2 = reopened.numbers.find((n) => n.kind === "formula");
    const r2 = reopened.numbers.find((n) => n.kind === "saved");
    assert.deepEqual(g2.tokens[3], { v: `${r2.id}@before:3` });
    assert.equal(g2.parts.length, 0);
  }
});

test("a Dataset's step offers the saved metrics that read it, certified ones first", () => {
  const saved = [
    { name: "Trial Signups", dataset: "Workspaces", certified: 1 },
    { name: "Paid in 30 Days %", dataset: "Workspaces" },
    { name: "Recurring Revenue", dataset: "Subscription Bills" },
  ];
  const { certified, search } = saved_metric_rows(saved, {
    dataset: "Workspaces",
  });
  assert.deepEqual(
    certified.map((r) => r.label),
    ["Trial Signups"]
  );
  assert.deepEqual(
    search.map((r) => [r.label, r.hint]),
    [
      ["Paid in 30 Days %", "saved metric"],
      ["Recurring Revenue", "Dataset Subscription Bills"],
    ]
  );
});

test("a saved variant or share over a Dataset opens from a spec on that Dataset (ticket 221)", () => {
  const info = (name) =>
    name === "Paid in 30 Days"
      ? { dataset: "Workspaces", date_field: "signed_up_on" }
      : null;
  const steps = steps_from_spec(
    {
      version: 3,
      metrics: [{ metric: "Paid in 30 Days" }],
      time: { interval: "month" },
    },
    info
  );
  assert.ok(steps, "opens editable");
  assert.deepEqual(steps[0].source, { type: "Dataset", name: "Workspaces" });
  assert.equal(steps[0].numbers[0].kind, "saved");
  assert.equal(steps[0].numbers[0].name, "Paid in 30 Days");
});
