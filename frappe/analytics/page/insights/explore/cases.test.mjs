// node --test frappe/analytics/page/insights/explore/cases.test.mjs
//
// Each case of frappe/analytics/tests/cases goes through the builder's own reading of a spec
// (`steps_from_spec`) and its writing (`to_spec`), and must come out saying the same thing. A case
// the builder refuses or changes is listed in GAPS with the reason: its test asserts the gap, so it
// turns red when the gap closes, and the entry must then be removed.
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";

import {
  list_spec,
  own_value_name,
  renamed,
  same_steps,
  steps_from_rows,
  steps_from_spec,
  to_spec,
} from "./state.js";
import { keys_of, retype, tab_type } from "../builder_shell/chart_options.js";

const CASES = path.join(
  path.dirname(fileURLToPath(import.meta.url)),
  "../../../tests/cases"
);

const SEVERAL_SOURCES =
  "refused: numbers from a DocType and a step, for the engine to read";
const FORMULA = "refused: a formula over a part that is a step or a formula";
const ANY_OF = "refused: an any of these filter the panel cannot draw";
// its screen comes with the mockup of 79's choice 5 (spec-next row 3)
const OWN_ORDER =
  "refused: an order of a group's values of the person's choosing";
// "<case id>/<spec name>" -> why the builder refuses or changes it
const GAPS = {
  "RP-B1/main": [SEVERAL_SOURCES],
  "SQ01/main": [OWN_ORDER],
  "UR34/main": [SEVERAL_SOURCES],
};

/** What describe_source would give for the fields a spec names: its date fields, and the
 * currency fields its numbers sum. */
function fields_of(spec) {
  const out = new Map();
  for (const s of [spec, ...Object.values(spec.steps || {})])
    for (const m of s.metrics)
      for (const p of [m, ...(m.parts || [])]) {
        if (p.date_field)
          out.set(p.date_field, {
            fieldname: p.date_field,
            fieldtype: "Date",
            is_date: true,
          });
        if (p.field && p.format === "currency")
          out.set(p.field, {
            fieldname: p.field,
            fieldtype: "Currency",
            can_aggregate: true,
          });
      }
  return [...out.values()];
}

/** A spec with its internal names made plain: the steps are named by the order they are read in,
 * and a formula's parts by their place in the formula. Neither shows on a chart. Every other key
 * is what the spec says. */
function normalised(spec) {
  const names = {};
  const order = [];
  const visit = (s) => {
    for (const m of s.metrics) {
      if (m.step && !(m.step in names)) {
        names[m.step] = `step ${order.length + 1}`;
        order.push(m.step);
        if (spec.steps?.[m.step]) visit(spec.steps[m.step]);
      }
    }
  };
  visit(spec);
  const metric = (m) => {
    const out = { ...m };
    // "number" is the default format: the spec leaves it out when it dumps
    if (out.format === "number") delete out.format;
    if (out.step) out.step = names[out.step];
    if (out.formula) {
      const keys = {};
      let n = 0;
      out.formula = out.formula.replace(/\{([^{}]+)\}/g, (_, k) => {
        const part = (m.parts || []).find((p) => p.key === k);
        if (!part) return `{${k}}`;
        keys[k] ||= `part ${++n}`;
        return `{${keys[k]}}`;
      });
      out.parts = (m.parts || [])
        .map((p) => {
          const { label, ...rest } = p;
          return { ...metric(rest), key: keys[p.key] || p.key };
        })
        .sort((a, b) => a.key.localeCompare(b.key));
    }
    return out;
  };
  const one = (s) => ({ ...s, metrics: s.metrics.map(metric) });
  const out = one({ ...spec });
  delete out.steps;
  if (spec.steps)
    out.steps = Object.fromEntries(
      order
        .filter((n) => spec.steps[n])
        .map((n) => [names[n], one(spec.steps[n])])
    );
  return sorted(out);
}

function sorted(v) {
  if (Array.isArray(v)) return v.map(sorted);
  if (v && typeof v === "object")
    return Object.fromEntries(
      Object.keys(v)
        .sort()
        .map((k) => [k, sorted(v[k])])
    );
  return v;
}

/** The spec after a trip through the builder, or null when the builder does not open it. */
function round_trip(entry) {
  const steps = steps_from_spec(entry.spec, () => null, {
    chart_type: entry.chart_type || null,
  });
  if (!steps) return null;
  const fields = fields_of(entry.spec);
  return to_spec(steps, steps.length - 1, { fields: steps.map(() => fields) });
}

const cases = fs
  .readdirSync(CASES)
  .filter((f) => f.endsWith(".json"))
  .sort()
  .map((f) => JSON.parse(fs.readFileSync(path.join(CASES, f), "utf8")));

test("the case list has its 102 cases", () => {
  assert.equal(cases.length, 102);
  const ids = new Set(cases.map((c) => c.id));
  assert.equal(ids.size, 102);
});

test("every gap names a spec of the cases", () => {
  const known = new Set(
    cases.flatMap((c) => c.specs.map((e) => `${c.id}/${e.name}`))
  );
  for (const id of Object.keys(GAPS))
    assert.ok(known.has(id), `${id} is not a spec of the cases`);
});

/** Why the builder refuses a spec (normalised), read from the spec. */
function causes_of(before) {
  const causes = new Set();
  const sources = new Set();
  let odd_formula = false;
  for (const m of before.metrics) {
    if (!m.formula) sources.add(m.doctype || m.step);
    else {
      for (const p of m.parts || [])
        sources.add(p.doctype || p.step || `metric ${p.metric}`);
      if ((m.parts || []).some((p) => p.step || p.formula)) odd_formula = true;
    }
  }
  // values of several DocTypes each read their own (choice 6); a step beside a DocType does not
  if (sources.size > 1 && [...sources].some((s) => /^step /.test(s)))
    causes.add(SEVERAL_SOURCES);
  if (odd_formula) causes.add(FORMULA);
  // the panel draws an any of plain filters as rows joined by "or"; not one inside a value
  const plain = (fs) => (fs || []).every(Array.isArray);
  const rows = (fs) =>
    (fs || []).every((f) => Array.isArray(f) || f.any?.every(Array.isArray));
  const values = [
    ...before.metrics,
    ...before.metrics.flatMap((m) => m.parts || []),
  ];
  if (!rows(before.filters) || !values.every((s) => plain(s.filters)))
    causes.add(ANY_OF);
  if ((before.order_by || []).some((o) => o.values)) causes.add(OWN_ORDER);
  return causes;
}

for (const c of cases) {
  for (const entry of c.specs) {
    const id = `${c.id}/${entry.name}`;
    const gap = GAPS[id]?.join("; ");
    if (gap) {
      test(`${id}: ${c.title} [expected failure: ${gap}]`, () => {
        assert.equal(round_trip(entry), null, `the builder opens ${id}`);
        // exactly the named causes, so a gap that closes, or a new one, turns this red
        assert.deepEqual(
          [...causes_of(normalised(entry.spec))].sort(),
          [...GAPS[id]].sort(),
          `${id}: the refusal has other causes than GAPS names`
        );
      });
    } else {
      test(`${id}: ${c.title} opens in the builder and comes back the same`, () => {
        const back = round_trip(entry);
        assert.ok(back, `the builder refuses ${id}`);
        assert.deepEqual(normalised(back), normalised(entry.spec));
      });
    }
  }
}

// a List chart's cases (spec part 8, ticket 131): its rows open as Explore's list and are saved
// back as they were, new columns and the list's own period included
for (const c of cases.filter((x) => x.rows)) {
  test(`${c.id}: ${c.title} opens as a list and is saved back the same`, () => {
    const steps = steps_from_rows(c.rows);
    assert.ok(steps, `the builder refuses the list ${c.id}`);
    const back = list_spec(steps, 0, [], { fields: [[]] });
    assert.deepEqual(sorted(back), sorted(c.rows));
  });
}

// the Chart tab's cases (ticket 103): each is drawn with its options, and its type keeps them all
const CHART_CASES = [
  "DK16/main",
  "UR36/main",
  "UR38/area",
  "UR38/table",
  "RP-C4/main",
];
test("the Chart tab's cases keep their options through their own type", () => {
  for (const id of CHART_CASES) {
    const [case_id, name] = id.split("/");
    const entry = cases
      .find((c) => c.id === case_id)
      .specs.find((e) => e.name === name);
    const { chart_type, chart_options: options } = entry;
    assert.ok(Object.keys(options || {}).length, `${id} has its options`);
    for (const key of Object.keys(options))
      assert.ok(
        keys_of(chart_type).includes(key),
        `${id}: a ${chart_type} draws ${key}`
      );
    const kept = retype(chart_type, options, tab_type(chart_type, options));
    assert.deepEqual(kept, { chart_type, options, dropped: [] }, id);
    assert.ok(round_trip(entry), `the builder opens ${id}`);
  }
});

// a value renamed: the name is its label, its key stays, the formula over it still reads it;
// saved and read again it holds; cleared, the product's name is back
test("UR17: a value renamed and cleared comes back through the spec", () => {
  const entry = cases
    .find((c) => c.id === "UR17")
    .specs.find((e) => e.name === "main");
  const fields = fields_of(entry.spec);
  const label_of = (f) => ({ base_net_total: "Net Total" }[f] || f);
  const ctx = (steps) => ({
    fields: steps.map(() => fields),
    label_of: (i, f) => label_of(f),
  });
  const write = (steps) => to_spec(steps, steps.length - 1, ctx(steps));
  const steps = steps_from_spec(entry.spec, () => null);
  const step = steps[steps.length - 1];
  step.numbers = renamed(step, 1, "Net Sales", label_of);
  const spec = write(steps);
  assert.deepEqual(
    spec.metrics.map((m) => [m.key, m.label, m.formula]),
    [
      ["grand", "Grand", undefined],
      ["net", "Net Sales", undefined],
      ["tax", "Tax", "{grand} - {net}"],
    ]
  );
  // saved, left and reopened: the same spec, the name the person's
  const again = steps_from_spec(spec, () => null);
  assert.deepEqual(write(again), spec);
  const net = again[again.length - 1].numbers[1];
  assert.equal(net.label, "Net Sales");
  // cleared: the product's name, the key and the formula as they were
  const last = again[again.length - 1];
  last.numbers = renamed(last, 1, "", label_of);
  const cleared = write(again);
  assert.deepEqual(cleared.metrics[1].label, "Sum of Net Total");
  assert.equal(cleared.metrics[1].key, "net");
  assert.equal(cleared.metrics[2].formula, "{grand} - {net}");
  assert.deepEqual(write(steps_from_spec(cleared, () => null)), cleared);
  // reopened with the product's name, renamed and cleared again: nothing to save
  const reopened = steps_from_spec(cleared, () => null);
  const saved = JSON.parse(JSON.stringify(reopened));
  const now = reopened[reopened.length - 1];
  now.numbers = renamed(now, 1, "Net Sales", label_of);
  assert.equal(same_steps(saved, reopened, ctx(reopened)), false);
  now.numbers = renamed(now, 1, "", label_of);
  assert.deepEqual(write(reopened), cleared);
  assert.equal(same_steps(saved, reopened), false);
  assert.equal(same_steps(saved, reopened, ctx(reopened)), true);
});

test("a renamed value's twin, its column and a saved metric keep their names and keys", () => {
  const net = {
    doctype: "Sales Invoice",
    aggregate: "sum",
    field: "base_net_total",
    date_field: "posting_date",
    format: "currency",
  };
  const label_of = (f) => ({ base_net_total: "Net Total" }[f] || f);
  const write = (steps) =>
    to_spec(steps, steps.length - 1, {
      fields: steps.map(() => fields_of({ metrics: [net] })),
      label_of: (i, f) => label_of(f),
    });
  const steps = steps_from_spec(
    {
      version: 1,
      metrics: [
        { ...net, key: "sum_of_net_total", label: "Sum of Net Total" },
        { ...net, key: "sum_of_net_total_2", label: "Sum of Net Total (2)" },
        {
          ...net,
          key: "sum_of_net_total_percent_change",
          label: "Sum of Net Total: % change",
          show_as: "percent_change",
        },
        { metric: "Sales Invoices" },
      ],
      time: { interval: "month" },
    },
    () => ({ doctype: "Sales Invoice", date_field: "posting_date" })
  );
  const step = steps[0];
  const before = write(steps);
  // the second of two is the product's name, not the person's
  assert.equal(own_value_name(step.numbers[1], label_of), "");
  // the first renamed: the column beside the second is not its
  step.numbers = renamed(step, 0, "Net Sales", label_of);
  assert.deepEqual(
    write(steps).metrics.map((m) => [m.key, m.label || m.metric]),
    [
      ["sum_of_net_total", "Net Sales"],
      ["sum_of_net_total_2", "Sum of Net Total (2)"],
      ["sum_of_net_total_percent_change", "Sum of Net Total: % change"],
      [undefined, "Sales Invoices"],
    ]
  );
  // undone, the chart is as it was
  step.numbers = renamed(step, 0, "", label_of);
  assert.deepEqual(write(steps), before);
  assert.equal(step.numbers[0].key, undefined);
  // the second renamed: its column follows
  step.numbers = renamed(step, 1, "Returns", label_of);
  assert.deepEqual(
    write(steps)
      .metrics.slice(1, 3)
      .map((m) => [m.key, m.label]),
    [
      ["sum_of_net_total_2", "Returns"],
      ["sum_of_net_total_percent_change", "Returns: % change"],
    ]
  );
  // a saved metric renamed keeps the key what reads it uses, read again too
  step.numbers = renamed(step, 3, "Revenue", label_of);
  const spec = write(steps);
  assert.deepEqual(spec.metrics[3], {
    metric: "Sales Invoices",
    label: "Revenue",
    key: "sales_invoices",
  });
  const again = steps_from_spec(spec, () => ({
    doctype: "Sales Invoice",
    date_field: "posting_date",
  }));
  assert.deepEqual(write(again), spec);
});
