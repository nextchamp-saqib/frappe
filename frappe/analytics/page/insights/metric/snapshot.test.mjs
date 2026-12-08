// node --test frappe/analytics/page/insights/metric/snapshot.test.mjs
// A level stated for each month (ticket 223): the Metric page stores it, and a card, a chart and a
// value picker say which month a period reads.

import assert from "node:assert/strict";
import { test } from "node:test";

import { number_figures } from "../builder_shell/number_figures.js";
import { level_hint } from "../builder_shell/saved_metrics.js";
import { chart_config, reading_words } from "../chart/chart_config.js";
import { metric_fields, metric_spec } from "./metric_spec.js";

const stored = {
  version: 4,
  dataset: "Subscription Bills",
  aggregate: "sum",
  field: "amount",
  date_field: "period_month",
  over_time: "snapshot",
  grain: "month",
  format: "currency",
};

test("the page's fields of a snapshot store it again, at version 4", () => {
  const fields = metric_fields(stored);
  assert.equal(fields.over_time, "snapshot");
  assert.equal(fields.grain, "month");
  assert.deepEqual(metric_spec({ ...fields, format: "Currency" }), stored);
});

test("a snapshot picked with no grain yet reads by month", () => {
  const fields = { ...metric_fields(stored), grain: null };
  assert.equal(metric_spec(fields).grain, "month");
  // a flow stores neither key, and keeps its own version
  const flow = metric_spec({ ...fields, over_time: null });
  assert.equal(flow.grain, undefined);
  assert.equal(flow.over_time, undefined);
  assert.equal(flow.version, 2);
});

const level = {
  name: "rr",
  kind: "metric",
  fieldtype: "Float",
  aggregate: null,
  over_time: "snapshot",
  grain: "month",
};

test("a card of a quarter says the month it reads, not the quarter to date", () => {
  const quarter = { name: "period", kind: "time", interval: "quarter" };
  const out = number_figures(
    [
      quarter,
      {
        ...level,
        at: { "2026-07-01": "2026-09-01", "2026-10-01": "2026-12-01" },
      },
    ],
    [
      ["2026-07-01", 61541.44],
      ["2026-10-01", 88414.2],
    ],
    {
      partial: {
        last: { period: "2026-10-01", from: "2026-10-01", to: "2026-12-08" },
      },
    }
  );
  assert.equal(out.period, "at Dec 2026");
  assert.equal(out.figures[0].value, 88414.2);
});

test("a card at any time says the month it read", () => {
  const out = number_figures([{ ...level, at: "2026-12-01" }], [[88414.2]]);
  assert.equal(out.period, "at Dec 2026");
});

test("a chart by quarter says each quarter is its last month; by month it says nothing more", () => {
  const columns = (interval) => [
    { name: "period", kind: "time", interval },
    level,
  ];
  assert.equal(
    reading_words(columns("quarter")),
    " · at each quarter's last month"
  );
  assert.equal(reading_words(columns("month")), "");
});

test("a value picker says a snapshot is a level by its grain", () => {
  assert.equal(
    level_hint({ over_time: "snapshot", grain: "month" }, "Subscription Bills"),
    "level by month"
  );
  assert.equal(level_hint({ over_time: "to_date" }, ""), "at month end");
  assert.equal(level_hint({}, "Sales Invoice"), "Sales Invoice");
});

test("a table of a level by month says its Total is the range's last month", () => {
  const columns = [
    { name: "period", kind: "time", interval: "month", fieldtype: "Date" },
    {
      ...level,
      at: { "2026-11-01": "2026-11-01", "2026-12-01": "2026-12-01" },
      total: "last",
    },
  ];
  const rows = [
    ["2026-11-01", 77400.05],
    ["2026-12-01", 88414.2],
  ];
  const config = chart_config("Table", columns, rows, { totals: true });
  assert.equal(config.table.total_label, "Total, at Dec 2026");
  // a value that adds up keeps its plain Total
  const flow = [
    columns[0],
    { ...level, over_time: undefined, at: undefined, aggregate: "sum" },
  ];
  assert.equal(
    chart_config("Table", flow, rows, { totals: true }).table.total_label,
    "Total"
  );
});

test("Explore greys a date's grains finer than a level's, saying why", async () => {
  const { grey_finer_grains } = await import("../explore/level_grain.js");
  const { INTERVALS } = await import("../explore/state.js");
  // what levels.grain_level gives (levels.js needs the page's frappe-ui)
  const grain_level = () => ({
    groups: [
      {
        label: "",
        items: INTERVALS.filter((i) => !i.datetime).map((i) => ({
          key: i.value,
          label: i.label,
        })),
      },
    ],
  });
  const field = {
    fieldname: "posting_date",
    label: "Posting Date",
    fieldtype: "Date",
  };
  const list = () => ({
    groups: [
      {
        label: "",
        items: [{ key: "posting_date", field, next: () => grain_level(field) }],
      },
    ],
  });
  const columns = [
    { name: "period", kind: "time" },
    { ...level, label: "Recurring Revenue" },
  ];
  const items = grey_finer_grains(list(), columns).groups[0].items[0].next()
    .groups[0].items;
  const by = Object.fromEntries(items.map((it) => [it.key, it]));
  assert.equal(by.Daily.disabled, true);
  assert.equal(
    by.Weekly.title,
    "Recurring Revenue is read by month: group by month or longer"
  );
  assert.ok(
    !by.Monthly.disabled && !by.Quarterly.disabled && !by.Yearly.disabled
  );
  // a result with no level keeps every grain
  const flow = grey_finer_grains(list(), [columns[0]]).groups[0].items[0].next()
    .groups[0].items;
  assert.ok(flow.every((it) => !it.disabled));
});
