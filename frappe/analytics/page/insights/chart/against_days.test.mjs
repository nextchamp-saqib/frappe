// node --test frappe/analytics/page/insights/chart/against_days.test.mjs
// A change in a running period says the days it is against once, in the ⓘ (R491, R510).

import assert from "node:assert/strict";
import { test } from "node:test";

import { against_notes, chart_config } from "./chart_config.js";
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

test("a table's running row shows its change alone, as a settled row does (R510)", () => {
  const partial = { last: { period: "2026-12-01", to: "2026-12-12" } };
  const config = chart_config(
    "Table",
    columns,
    rows,
    {},
    { ...env, partial, today: "2026-12-12" }
  );
  const change = config.table.columns.find((c) => c.name === "change");
  const [nov, dec] = config.table.rows;
  assert.equal(change.format(dec.change, dec), "0");
  assert.equal(change.format(nov.change, nov), "-2");
  // the period's cell keeps its "(to date)"
  const period = config.table.columns.find((c) => c.name === "period");
  assert.match(period.format(dec.period, dec), /to date/);
});

test("a table's total row has no change: it says —, not a blank (R510)", () => {
  const percent = {
    ...columns[2],
    name: "pct",
    label: "Total: % Change",
    fieldtype: "Percent",
    format: "Percent",
    show_as: "percent_change",
  };
  const config = chart_config(
    "Table",
    [...columns.slice(0, 2), percent],
    [
      ["2026-11-01", 46, -4.2],
      ["2026-12-01", 12, 0],
    ],
    {},
    env
  );
  assert.equal(config.table.totals.total, 58);
  assert.deepEqual(config.table.total_texts.pct, ["—"]);
});

test("Explore's list shows the change alone too (R510)", () => {
  const listed = list_columns(columns);
  assert.equal(listed[2].suffix_key, undefined);
  const [nov, dec] = list_rows(columns, rows, { locale: "en-GB" });
  assert.equal(dec["change\u0000when"], undefined);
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
