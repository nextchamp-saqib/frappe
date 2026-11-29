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

const RANGE_AS_FILTER =
  "the time range comes back as a filter on the date field, which a dashboard's range no longer replaces";
const SORT_ADDED =
  "a group of a field comes back sorted largest first; the builder cannot save the groups in their own order";
const CHILD_DATE =
  "a child table's number loses its date field (parent.posting_date), and its range becomes a filter";
const SEVERAL_SOURCES =
  "refused: numbers from several DocTypes, or from a DocType and a step";
const FORMULA =
  "refused: a formula over the spec's other numbers, or of more than two parts";
const STEP_DATE =
  "a number on an earlier step gains a date field the step's rows do not have";
const PRECISION = "a number's precision is dropped";

// "<case id>/<spec name>" -> why the builder refuses or changes it
const GAPS = {
  "DK07/main": [RANGE_AS_FILTER],
  "DK10/main": [SORT_ADDED],
  "DK11/main": [RANGE_AS_FILTER, SORT_ADDED],
  "DK12/main": [SORT_ADDED],
  "DK13/main": [RANGE_AS_FILTER],
  "DK14/main": [SORT_ADDED],
  "DK15/main": [SORT_ADDED],
  "DK16/main": [SORT_ADDED],
  "DK17/main": [RANGE_AS_FILTER],
  "LS01/status": [RANGE_AS_FILTER, SORT_ADDED],
  "LS01/owner": [RANGE_AS_FILTER, SORT_ADDED],
  "NC02/main": [RANGE_AS_FILTER],
  "NC03/main": [RANGE_AS_FILTER],
  "NC04/main": [RANGE_AS_FILTER],
  "NC07/main": [RANGE_AS_FILTER, CHILD_DATE],
  "RP-A4/main": [SORT_ADDED],
  "RP-B1/main": [SEVERAL_SOURCES, FORMULA],
  "RP-D1/main": [RANGE_AS_FILTER, SORT_ADDED, STEP_DATE],
  "RP-E2/main": [SEVERAL_SOURCES],
  "RP-F3/main": [RANGE_AS_FILTER, SORT_ADDED, STEP_DATE],
  "RP-F4/main": [RANGE_AS_FILTER],
  "RV01/main": [RANGE_AS_FILTER, SORT_ADDED],
  "RV02/main": [SORT_ADDED],
  "RV03/main": [RANGE_AS_FILTER, SORT_ADDED, CHILD_DATE],
  "RV04/main": [SORT_ADDED],
  "RV05/main": [RANGE_AS_FILTER, SORT_ADDED],
  "RV06/main": [SORT_ADDED],
  "RV07/main": [RANGE_AS_FILTER],
  "SQ01/main": [SORT_ADDED],
  "SQ02/main": [SEVERAL_SOURCES],
  "SQ03/main": [RANGE_AS_FILTER],
  "UR03/main": [RANGE_AS_FILTER],
  "UR05/main": [RANGE_AS_FILTER],
  "UR06/main": [RANGE_AS_FILTER, SORT_ADDED],
  "UR07/main": [RANGE_AS_FILTER, SORT_ADDED],
  "UR08/main": [RANGE_AS_FILTER, CHILD_DATE],
  "UR10/main": [RANGE_AS_FILTER],
  "UR11/table": [RANGE_AS_FILTER, SORT_ADDED],
  "UR11/total": [RANGE_AS_FILTER],
  "UR15/main": [RANGE_AS_FILTER],
  "UR17/main": [FORMULA],
  "UR18/main": [SORT_ADDED],
  "UR22/main": [FORMULA],
  "UR23/main": [RANGE_AS_FILTER, SORT_ADDED, CHILD_DATE],
  "UR24/main": [RANGE_AS_FILTER, SORT_ADDED],
  "UR25/main": [RANGE_AS_FILTER, SORT_ADDED],
  "UR26/main": [RANGE_AS_FILTER],
  "UR27/main": [SORT_ADDED],
  "UR30/main": [RANGE_AS_FILTER, SORT_ADDED, STEP_DATE],
  "UR31/main": [RANGE_AS_FILTER],
  "UR32/main": [RANGE_AS_FILTER],
  "UR33/main": [RANGE_AS_FILTER, SORT_ADDED],
  "UR34/main": [SEVERAL_SOURCES, FORMULA],
  "UR38/area": [PRECISION],
  "UR38/table": [SORT_ADDED],
  "UR39/main": [RANGE_AS_FILTER, SORT_ADDED],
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

test("the case list has its 101 cases", () => {
  assert.equal(cases.length, 101);
  const ids = new Set(cases.map((c) => c.id));
  assert.equal(ids.size, 101);
});

test("every gap names a spec of the cases", () => {
  const known = new Set(
    cases.flatMap((c) => c.specs.map((e) => `${c.id}/${e.name}`))
  );
  for (const id of Object.keys(GAPS))
    assert.ok(known.has(id), `${id} is not a spec of the cases`);
});

for (const c of cases) {
  for (const entry of c.specs) {
    const id = `${c.id}/${entry.name}`;
    const gap = GAPS[id]?.join("; ");
    if (gap) {
      test(`${id}: ${c.title} [expected failure: ${gap}]`, () => {
        const back = round_trip(entry);
        assert.ok(
          back === null ||
            !node_equal(normalised(back), normalised(entry.spec)),
          `${id} now opens and comes back the same: remove it from GAPS`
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

function node_equal(a, b) {
  try {
    assert.deepEqual(a, b);
    return true;
  } catch {
    return false;
  }
}
