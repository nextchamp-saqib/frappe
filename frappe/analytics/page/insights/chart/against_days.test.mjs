// node --test frappe/analytics/page/insights/chart/against_days.test.mjs
// A change in a running period says the days it is against (R491).

import assert from "node:assert/strict";
import { test } from "node:test";

import { against_cut, against_notes, chart_config } from "./chart_config.js";
import { result_about } from "./about_lines.js";
import { list_columns, list_rows } from "../explore/result_columns.js";

const env = { locale: "en-GB" };
const against = {
  period: "2026-12-01",
  interval: "month",
  against: "previous",
  from: "2026-11-01",
  to: "2026-11-12",
};
const columns = [
  {
    name: "period",
    label: "Month",
    kind: "time",
    fieldtype: "Date",
    interval: "month",
  },
  { name: "total", label: "Total", kind: "metric", fieldtype: "Int" },
  {
    name: "change",
    label: "Total: Change",
    kind: "metric",
    fieldtype: "Int",
    show_as: "change",
    against_days: against,
  },
];
const rows = [
  ["2026-11-01", 46, -2],
  ["2026-12-01", 12, 0],
];

test("the running period's cell names the days it is against, no other cell", () => {
  assert.equal(against_cut(columns[2], "2026-12-01", env), " (vs 1–12 Nov)");
  assert.equal(against_cut(columns[2], "2026-11-01", env), "");
  assert.equal(against_cut(columns[1], "2026-12-01", env), "");
  const year = {
    ...against,
    against: "year",
    from: "2025-12-01",
    to: "2025-12-12",
  };
  assert.equal(
    against_cut({ against_days: year }, "2026-12-01", env),
    " (vs 1–12 Dec 2025)"
  );
});

test("the ⓘ says it once", () => {
  assert.deepEqual(
    against_notes([columns[2], { ...columns[2], name: "other" }], env),
    ["Dec 2026 to date: vs the same days last month (1–12 Nov)"]
  );
  assert.deepEqual(result_about({ columns: columns.slice(0, 2) }, env), []);
  assert.equal(
    result_about({ columns }, env)[0],
    "Dec 2026 to date: vs the same days last month (1–12 Nov)"
  );
  const quarters = {
    ...against,
    interval: "quarter",
    period: "2026-10-01",
    against: { periods: 4 },
  };
  assert.match(
    against_notes([{ against_days: quarters }], env)[0],
    /the same days 4 quarters before/
  );
});

test("a table's running row says it, a settled row does not", () => {
  const config = chart_config("Table", columns, rows, {}, env);
  const change = config.table.columns.find((c) => c.name === "change");
  const [nov, dec] = config.table.rows;
  assert.equal(change.format(dec.change, dec), "0 (vs 1–12 Nov)");
  assert.equal(change.format(nov.change, nov), "-2");
});

test("Explore's list says it beside the cell", () => {
  const listed = list_columns(columns);
  assert.equal(listed[2].suffix_key, "change\u0000when");
  const [nov, dec] = list_rows(columns, rows, { locale: "en-GB" });
  assert.equal(dec["change\u0000when"], "vs 1–12 Nov");
  assert.equal(nov["change\u0000when"], undefined);
});

test("a Number compared to date says the days in its ⓘ", () => {
  const result = {
    columns: [columns[0], columns[1]],
    rows: [["2026-12-01", 12]],
    partial: {
      last: {
        period: "2026-12-01",
        to: "2026-12-12",
        previous: {
          from: "2026-11-01",
          to: "2026-11-12",
          values: { total: 12 },
        },
      },
    },
  };
  assert.deepEqual(result_about(result, env), [
    "Dec 2026 to date: vs the same days last month (1–12 Nov)",
  ]);
  // a settled period says nothing
  assert.deepEqual(
    result_about({ columns: result.columns, rows: result.rows }, env),
    []
  );
});
