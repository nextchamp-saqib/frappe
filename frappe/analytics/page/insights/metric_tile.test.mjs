// node --test frappe/analytics/page/insights/metric_tile.test.mjs

import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { describe, test } from "node:test";

import { tile_card } from "./metric_tile.js";

const opts = { locale: "en-US" };

describe("a home Metric is frappe-ui's NumberCard, with only what it draws (choice 35)", () => {
  test("one figure and its change: the value, a percent change and what it is against", () => {
    const card = tile_card(
      {
        figures: [{ value: 1200, currency: "USD", type: "currency" }],
        delta: { value: -12.34, unit: "%", tone: "bad", caption: "vs 1–8 Nov" },
      },
      opts
    );
    assert.equal(card.value, 1200);
    assert.match(card.format(1200), /1,200/);
    assert.equal(card.delta, -12.34);
    assert.equal(card.deltaSuffix, "%");
    assert.equal(card.deltaFormat(12.34), "12.3");
    assert.equal(card.deltaCaption, "vs 1–8 Nov");
    // a fall that is bad is red: the card's own reading of a fall
    assert.equal(card.negativeIsBetter, false);
    assert.equal(card.tooltip, "");
  });

  test("a fall that is good is green, a rise that is bad is red", () => {
    const one = (value, tone) =>
      tile_card(
        { figures: [{ value: 5 }], delta: { value, unit: "%", tone } },
        opts
      );
    assert.equal(one(-5, "good").negativeIsBetter, true);
    assert.equal(one(5, "bad").negativeIsBetter, true);
    assert.equal(one(5, "good").negativeIsBetter, false);
  });

  test("several currencies: the first figure, the others in the tooltip, no change", () => {
    const card = tile_card(
      {
        figures: [
          { value: 478376.5, currency: "INR", type: "currency" },
          { value: 1200, currency: "USD", type: "currency" },
        ],
        delta: { value: null, caption: "vs 1–8 Nov" },
      },
      opts
    );
    assert.equal(card.value, 478376.5);
    assert.match(card.tooltip, /1,200/);
    assert.doesNotMatch(card.tooltip, /478/);
    assert.equal(card.delta, undefined);
  });

  test("no value is NumberCard's dash, the reason on hover", () => {
    const card = tile_card(
      { figures: [{ value: 0 }] },
      { ...opts, empty: true, empty_message: "No Purchase Invoices this month" }
    );
    assert.equal(card.value, null);
    assert.equal(card.tooltip, "No Purchase Invoices this month");
  });

  test("a change from nothing is in the value's own unit", () => {
    const card = tile_card(
      {
        figures: [{ value: 300, currency: "USD", type: "currency" }],
        delta: {
          value: 300,
          unit: "",
          tone: "good",
          figure: { currency: "USD", type: "currency" },
        },
      },
      opts
    );
    assert.equal(card.deltaSuffix, "");
    assert.match(card.deltaFormat(300), /300/);
  });

  test("the tile draws frappe-ui's NumberCard, not a card of our own", () => {
    const source = readFileSync(
      new URL("./metric_tile.vue", import.meta.url),
      "utf8"
    );
    assert.match(source, /import \{ NumberCard \} from "frappe-ui\/charts"/);
    assert.doesNotMatch(source, /builder_shell\/number_card\.vue/);
    assert.doesNotMatch(source, /subtitle/);
  });
});
