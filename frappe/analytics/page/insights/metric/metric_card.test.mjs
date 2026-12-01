// node --test frappe/analytics/page/insights/metric/metric_card.test.mjs

import assert from "node:assert/strict";
import { describe, test } from "node:test";

import { metric_card } from "./metric_card.js";

describe("a metric's card is one shape by either door (critic 7 #2, #13)", () => {
  test("a Number of the metric, a quarter wide, titled as the metric", () => {
    assert.deepEqual(
      metric_card("Sales Orders to Deliver", {
        title: "Sales Orders to Deliver",
      }),
      {
        title: "Sales Orders to Deliver",
        chart_type: "Number",
        width: "Quarter",
        spec: { version: 1, metrics: [{ metric: "Sales Orders to Deliver" }] },
      }
    );
  });

  test("never by month: no date of its own, so the card and its panel say the dashboard's period", () => {
    const card = metric_card("Net Sales");
    assert.equal(card.chart_type, "Number");
    assert.equal(card.spec.time, undefined);
    assert.equal(card.spec.interval, undefined);
  });

  test("a way the adder keeps on the metric is theirs, not the shared chart's (U1; critic 8 #1)", () => {
    // the way kept by the adder, as the engine offers it: not written into the card
    const refused = {
      ways: [
        {
          way: "per_company",
          spec: {
            version: 1,
            metrics: [{ metric: "Net Sales" }],
            group_by: ["company"],
          },
        },
      ],
    };
    assert.deepEqual(
      metric_card("Net Sales", { refused, kept: "per_company" }).spec,
      { version: 1, metrics: [{ metric: "Net Sales" }] }
    );
  });
});
