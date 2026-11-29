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

import { steps_from_spec, to_spec } from "./state.js";

const CASES = path.join(
  path.dirname(fileURLToPath(import.meta.url)),
  "../../../tests/cases"
);

const SEVERAL_SOURCES =
  "refused: numbers from several DocTypes, or from a DocType and a step";
const FORMULA =
  "refused: a formula over the spec's other numbers, or of more than two parts";
// the screens that open these come with the primitives (spec-next rows 8 and 13)
const NEW_COLUMN = "refused: a new column (calculated)";
const ANY_OF = "refused: an any of these filter the panel cannot draw";
// its screen comes with the mockup of 79's choice 5 (spec-next row 3)
const OWN_ORDER =
  "refused: an order of a group's values of the person's choosing";
// "<case id>/<spec name>" -> why the builder refuses or changes it
const GAPS = {
  "RP-B1/main": [SEVERAL_SOURCES, FORMULA],
  "RP-B4/main": [NEW_COLUMN],
  "RP-C2/main": [NEW_COLUMN],
  "RP-D3/main": [NEW_COLUMN],
  "RP-D5/main": [NEW_COLUMN],
  "RP-E2/main": [SEVERAL_SOURCES],
  "SQ01/main": [OWN_ORDER],
  "SQ02/main": [SEVERAL_SOURCES],
  "UR16/main": [NEW_COLUMN],
  "UR17/arithmetic": [NEW_COLUMN],
  "UR17/main": [FORMULA],
  "UR18/main": [NEW_COLUMN],
  "UR19/main": [NEW_COLUMN],
  "UR22/main": [FORMULA],
  "UR25/main": [NEW_COLUMN],
  "UR34/main": [SEVERAL_SOURCES, FORMULA],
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
      for (const p of m.parts || []) sources.add(p.doctype || p.step);
      const parts = m.parts || [];
      if (
        parts.length !== 2 ||
        !/^\{[^{}]+\}( \* 100 \/| [-+*/]) \{[^{}]+\}$/.test(m.formula)
      )
        odd_formula = true;
    }
  }
  if (sources.size > 1) causes.add(SEVERAL_SOURCES);
  if (odd_formula) causes.add(FORMULA);
  if (before.calculated?.length) causes.add(NEW_COLUMN);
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
