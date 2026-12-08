// node --test frappe/analytics/page/insights/explore/value_conditions.test.mjs
import assert from "node:assert/strict";
import test from "node:test";

import { filter_result, new_step, to_spec } from "./state.js";
import {
  amount_filter,
  condition_sign,
  hidden_step,
  keep_only,
  plain_condition,
  said_on_values,
  value_conditions,
} from "./value_conditions.js";

const SI = { type: "DocType", name: "Sales Invoice" };
const KEYS = ["revenue"];

function grouped() {
  const s = new_step(SI);
  s.group = [{ field: "customer" }];
  s.numbers = [
    {
      kind: "field",
      aggregate: "Sum",
      field: "base_net_total",
      label: "Revenue",
      id: "r",
    },
  ];
  return s;
}
const fmt = (n) => Number(n).toLocaleString("en-IN");

test("41 B: a condition on a value is the filter on its column in the step after, said on the value", () => {
  const { steps } = keep_only(
    [grouped()],
    0,
    -1,
    amount_filter("revenue", { op: "above", value: 100000 })
  );
  // the spec holds it as Filters' "The result's values" made it: the same steps
  const { steps: before } = filter_result(
    [grouped()],
    ["revenue", ">", 100000]
  );
  assert.deepEqual(steps, before);
  const held = value_conditions(steps, 0, KEYS);
  assert.deepEqual(held.get("revenue"), [
    { f: ["revenue", ">", 100000], k: 0 },
  ]);
  assert.equal(condition_sign(held.get("revenue")[0].f, { fmt }), "> 1,00,000");
  // the Filters list leaves it out; the step that holds only it is not drawn
  assert.deepEqual([...said_on_values(steps, 1, KEYS)], [0]);
  assert.equal(hidden_step(steps, 1, KEYS), true);
});

test("41 B: a filter on a grouping stays in Filters, and its step is drawn", () => {
  const { steps } = filter_result(
    [grouped()],
    ["customer", "=", "Asha Textiles"]
  );
  steps[1].filters.push(["revenue", "<", 5000]);
  assert.deepEqual([...said_on_values(steps, 1, KEYS)], [1]);
  assert.equal(hidden_step(steps, 1, KEYS), false);
});

test("41 B: filters joined by or stay in their step, all of them", () => {
  const { steps } = filter_result([grouped()], ["revenue", ">", 10]);
  steps[1].filters.push(["customer", "=", "Asha Textiles"]);
  steps[1].joins = ["and", "or"];
  assert.equal(value_conditions(steps, 0, KEYS).size, 0);
  assert.equal(hidden_step(steps, 1, KEYS), false);
});

test("41 B: changing and taking away a condition; the step goes with its last one", () => {
  let { steps } = filter_result([grouped()], ["revenue", ">", 10]);
  ({ steps } = keep_only(
    steps,
    0,
    0,
    amount_filter("revenue", { op: "below", value: 99 })
  ));
  assert.deepEqual(steps[1].filters, [["revenue", "<", 99]]);
  const out = keep_only(steps, 0, 0, null);
  assert.equal(out.steps.length, 1);
  assert.equal(out.at, 0);
});

test("41 B: a saved condition the editor does not hold is said in its own sign", () => {
  assert.equal(condition_sign(["revenue", ">=", 1000], { fmt }), "≥ 1,000");
  assert.equal(
    condition_sign(["revenue", "between", [1000, 5000]], { fmt }),
    "1,000 to 5,000"
  );
  assert.equal(plain_condition(["revenue", ">=", 1000]), false);
  assert.equal(plain_condition(["revenue", "<", 1000]), true);
});

test("41 B: the saved spec of a value's condition is the one Filters made", () => {
  const ctx = { label_of: (i, f) => f };
  const { steps: a } = keep_only(
    [grouped()],
    0,
    -1,
    amount_filter("revenue", { op: "above", value: 75000 })
  );
  const { steps: b } = filter_result([grouped()], ["revenue", ">", 75000]);
  assert.deepEqual(to_spec(a, 1, ctx), to_spec(b, 1, ctx));
});

test("41 B: a chart saved with a condition on a value opens with it on the value", async () => {
  const { steps_from_spec, number_keys } = await import("./state.js");
  const ctx = { label_of: (i, f) => f };
  const { steps } = filter_result([grouped()], ["revenue", ">", 75000]);
  const spec = to_spec(steps, 1, ctx);
  const back = steps_from_spec(spec);
  assert.equal(back.length, 2);
  const keys = number_keys(
    back[0],
    (f) => f,
    (t, a) => t.replace(/\{(\d)\}/g, (_, k) => a[k])
  );
  assert.ok(keys.includes("revenue"), keys.join());
  assert.deepEqual(value_conditions(back, 0, keys).get("revenue")?.[0]?.f, [
    "revenue",
    ">",
    75000,
  ]);
  assert.equal(hidden_step(back, 1, keys), true);
});

test("41 B review: the condition says the value's one currency; one in each currency says none", async () => {
  const { one_currency_of } = await import("./value_conditions.js");
  assert.equal(
    condition_sign(["revenue", ">", 75000], { fmt, money: "₹" }),
    "> ₹ 75,000"
  );
  const of = (columns, rows = []) =>
    one_currency_of({ columns, rows }, "revenue");
  assert.equal(of([{ name: "revenue", currency: "INR" }]), "INR");
  assert.equal(of([{ name: "revenue", currencies: ["INR"] }]), "INR");
  assert.equal(of([{ name: "revenue", currencies: ["INR", "USD"] }]), null);
  // each row says its own: one when all are the same
  const cols = [{ name: "revenue", currency_field: "cur" }, { name: "cur" }];
  assert.equal(
    of(cols, [
      [1, "INR"],
      [2, "INR"],
    ]),
    "INR"
  );
  assert.equal(
    of(cols, [
      [1, "INR"],
      [2, "USD"],
    ]),
    null
  );
  const by = [
    {
      name: "revenue",
      currency_by: { field: "company", currencies: { K: "INR", H: "USD" } },
    },
    { name: "company" },
  ];
  assert.equal(of(by, [{ revenue: 1, company: "K" }]), "INR");
  assert.equal(
    of(by, [
      { revenue: 1, company: "K" },
      { revenue: 2, company: "H" },
    ]),
    null
  );
});
