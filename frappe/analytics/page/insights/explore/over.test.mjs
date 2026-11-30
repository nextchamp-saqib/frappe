// node --test frappe/analytics/page/insights/explore/over.test.mjs
// A card's chart opened in Explore from its dashboard (critic 5 #3): the dashboard's filters,
// period and grain are shown over the chart, never saved as its own, and opening it is no change.
import assert from "node:assert/strict";
import test from "node:test";

import { spec_as_run } from "../dashboard/card_filters.js";
import { ANY_TIME } from "../dashboard/periods.js";
import {
  over_parts,
  same_steps,
  steps_from_rows,
  steps_from_spec,
  to_spec,
  with_over,
  without_over,
} from "./state.js";

const CHART = {
  version: 1,
  metrics: [
    {
      key: "net_sales",
      label: "Net Sales",
      doctype: "Sales Invoice",
      aggregate: "sum",
      field: "net_total",
      date_field: "posting_date",
    },
  ],
  filters: [["docstatus", "=", 1]],
  time: { interval: "month", range: { last: 12, unit: "month" } },
};
const RUN = {
  filters: [
    ["company", "in", ["Kaveri Traders"]],
    ["territory", "in", ["North India", "West India"]],
  ],
  time_range: { last: 3, unit: "month" },
  interval: "day",
};

// the card's spec, as dashboard_card.vue hands it to Open in Explore
const shown_spec = (chart, run = RUN) => spec_as_run(chart, run, []);

function opened(chart, run = RUN) {
  const own = steps_from_spec(chart);
  const parts = over_parts(chart, shown_spec(chart, run));
  return { own, parts, shown: with_over(own, 0, parts) };
}

test("the card's chart opens unchanged: its own steps are the chart's", () => {
  const { own, parts, shown } = opened(CHART);
  assert.deepEqual(parts.filters, RUN.filters);
  assert.deepEqual(parts.range, {
    own: { last: 12, unit: "month" },
    shown: { last: 3, unit: "month" },
  });
  assert.deepEqual(parts.interval, { own: "Monthly", shown: "Daily" });
  // what the screen shows is the card's run
  assert.equal(shown[0].filters.length, 3);
  assert.deepEqual(shown[0].range, { last: 3, unit: "month" });
  assert.equal(shown[0].group[0].interval, "Daily");
  // and nothing of the chart's changed: Save stays off
  assert.ok(same_steps(without_over(shown, 0, parts), own));
});

test("a save after a real change keeps only the chart's own filters, period and grain", () => {
  const { parts, shown } = opened(CHART);
  shown[0].filters.push(["status", "=", "Paid"]);
  shown[0].joins.push("and");
  const spec = to_spec(without_over(shown, 0, parts), 0);
  assert.deepEqual(spec.filters, [
    ["docstatus", "=", 1],
    ["status", "=", "Paid"],
  ]);
  assert.deepEqual(spec.time, {
    interval: "month",
    range: { last: 12, unit: "month" },
  });
});

test("a part of the dashboard's the person changed is theirs", () => {
  const { own, parts, shown } = opened(CHART);
  shown[0].filters[2] = ["territory", "in", ["North India"]];
  shown[0].range = { last: 6, unit: "month" };
  const mine = without_over(shown, 0, parts);
  assert.ok(!same_steps(mine, own));
  assert.deepEqual(mine[0].filters, [
    ["docstatus", "=", 1],
    ["territory", "in", ["North India"]],
  ]);
  assert.deepEqual(mine[0].range, { last: 6, unit: "month" });
  // removing a filter of the dashboard's is no change to the chart
  const { parts: p2, shown: s2 } = opened(CHART);
  s2[0].filters.splice(1, 1);
  s2[0].joins.splice(1, 1);
  assert.ok(same_steps(without_over(s2, 0, p2), own));
});

test("a number card: the dashboard's period over a chart with none, and Any time", () => {
  const number = { ...CHART, time: undefined };
  delete number.time;
  const { own, parts, shown } = opened(number, {
    filters: RUN.filters,
    time_range: { last: 3, unit: "month" },
  });
  assert.deepEqual(shown[0].range, { last: 3, unit: "month" });
  assert.ok(same_steps(without_over(shown, 0, parts), own));
  assert.equal(to_spec(without_over(shown, 0, parts), 0).time, undefined);

  const any = opened(CHART, { filters: [], time_range: ANY_TIME });
  assert.equal(any.shown[0].range, null);
  assert.ok(same_steps(without_over(any.shown, 0, any.parts), any.own));
});

test("a list card: the bar's filters over its rows are not its own", () => {
  const rows = {
    version: 1,
    source: { doctype: "Sales Order" },
    date_field: "transaction_date",
    columns: ["customer_name", "status"],
    filters: [["status", "=", "To Deliver and Bill"]],
  };
  const own = steps_from_rows(rows);
  const parts = over_parts(
    rows,
    shown_spec(rows, {
      filters: RUN.filters,
      time_range: { last: 3, unit: "month" },
    })
  );
  const shown = with_over(own, 0, parts);
  assert.equal(shown[0].filters.length, 3);
  assert.ok(same_steps(without_over(shown, 0, parts), own));
});

test("a run that differs in more than the dashboard's parts is not held apart", () => {
  assert.equal(over_parts(CHART, { ...CHART, limit: 10 }), null);
  assert.equal(over_parts(CHART, { ...CHART, filters: [] }), null);
  assert.equal(over_parts(CHART, CHART), null);
});
