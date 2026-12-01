// node --test frappe/analytics/page/insights/in_use.test.mjs

import assert from "node:assert/strict";
import { describe, test } from "node:test";

import { chart_holders, is_held, metric_holders } from "./in_use.js";

describe("a Delete confirm knows what holds the thing (critic 6 #28)", () => {
  test("a metric is held by its charts and formulas, each a link", () => {
    const h = metric_holders({
      charts: [{ name: "c1", title: "T153b Billed", dashboards: ["Sales"] }],
      metrics: ["Net Margin"],
      dashboards: [{ name: "Sales" }],
    });
    assert.deepEqual(
      h.items.map((i) => [i.name, i.href]),
      [
        ["T153b Billed", "/desk/insights/charts/c1"],
        ["Net Margin", "/desk/insights/metrics/Net%20Margin"],
      ]
    );
    assert.equal(is_held(h), true);
  });

  test("a chart and a metric of one name say their kind in words (critic 7 #21)", () => {
    const h = metric_holders({
      charts: [{ name: "c1", title: "Average Invoice Value", dashboards: [] }],
      metrics: ["Average Invoice Value"],
      dashboards: [],
    });
    assert.deepEqual(
      h.items.map((i) => [i.name, i.kind]),
      [
        ["Average Invoice Value", "Chart"],
        ["Average Invoice Value", "Metric"],
      ]
    );
  });

  test("a metric used only by what the person may not read is held too", () => {
    const h = metric_holders({
      charts: [],
      metrics: [],
      dashboards: [],
      unread: 2,
    });
    assert.deepEqual(h, { items: [], unread: 2 });
    assert.equal(is_held(h), true);
  });

  test("nothing uses it: Delete is offered; while asked: not known", () => {
    assert.equal(
      is_held(metric_holders({ charts: [], metrics: [], dashboards: [] })),
      false
    );
    assert.equal(metric_holders(null), null);
    assert.equal(is_held(null), false);
  });

  test("a chart is held by the dashboards it is a card on", () => {
    const h = chart_holders([{ name: "d1", dashboard_name: "Sales Overview" }]);
    assert.deepEqual(h.items[0].name, "Sales Overview");
    assert.equal(h.items[0].href, "/desk/insights/dashboards/d1");
    assert.equal(is_held(chart_holders([])), false);
  });
});
