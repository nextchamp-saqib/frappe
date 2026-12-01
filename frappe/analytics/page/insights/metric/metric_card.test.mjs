// node --test frappe/analytics/page/insights/metric/metric_card.test.mjs

import assert from "node:assert/strict";
import { describe, test } from "node:test";

import { card_refusal, metric_card } from "./metric_card.js";

const refused = {
  says: "Net Sales adds amounts in ₹ and $.",
  ways: [
    {
      way: "per_currency",
      spec: {
        version: 1,
        metrics: [{ metric: "Net Sales" }],
        group_by: ["company.default_currency"],
      },
    },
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
    const card = metric_card("Net Sales", { refused, kept: "per_company" });
    assert.equal(card.chart_type, "Number");
    assert.equal(card.spec.time, undefined);
    assert.equal(card.spec.interval, undefined);
  });

  test("the way the person keeps on the metric is the card's, as a group the panel shows (U1)", () => {
    assert.deepEqual(
      metric_card("Net Sales", { refused, kept: "per_company" }).spec.group_by,
      ["company"]
    );
    assert.deepEqual(
      metric_card("Net Sales", { refused, kept: "per_currency" }).spec.group_by,
      ["company.default_currency"]
    );
  });

  test("no way kept, or one the engine no longer offers: the plain number, which each reader meets as the rule says", () => {
    for (const kept of ["", "per_year"])
      assert.deepEqual(metric_card("Net Sales", { refused, kept }).spec, {
        version: 1,
        metrics: [{ metric: "Net Sales" }],
      });
  });

  test("a way kept on a number that adds no currencies is not taken", () => {
    assert.equal(
      metric_card("Sales Orders to Deliver", { kept: "per_company" }).spec
        .group_by,
      undefined
    );
  });

  test("the metric page's refusal makes the same card, though the page reads by month and its own definition", () => {
    const page = {
      says: "Net Sales adds amounts in ₹ and $.",
      ways: [
        {
          way: "per_company",
          spec: {
            version: 1,
            metrics: [
              {
                doctype: "Sales Invoice",
                aggregate: "sum",
                field: "base_net_total",
              },
            ],
            time: { interval: "month" },
            group_by: ["company"],
          },
        },
        {
          way: "per_currency",
          spec: {
            version: 1,
            metrics: [{}],
            group_by: ["company.default_currency"],
          },
        },
      ],
    };
    for (const kept of ["per_company", "per_currency", ""])
      assert.deepEqual(
        metric_card("Net Sales", {
          refused: card_refusal("Net Sales", page),
          kept,
        }),
        metric_card("Net Sales", { refused, kept })
      );
    assert.equal(card_refusal("Net Sales", null), null);
  });
});
