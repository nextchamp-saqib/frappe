// node --test frappe/analytics/page/insights/metric_tile.test.mjs

import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { describe, test } from "node:test";

import { tile_card } from "./metric_tile.js";

const opts = { locale: "en-US" };

describe("a home Metric is frappe-ui's NumberCard, with only what it draws (choice 35)", () => {
  test("one figure and no change: one number a card, never its change beside it", () => {
    const card = tile_card(
      {
        figures: [{ value: 1200, currency: "USD", type: "currency" }],
        delta: { value: -12.34, unit: "%", tone: "bad", caption: "vs 1–8 Nov" },
      },
      opts
    );
    assert.equal(card.value, 1200);
    assert.match(card.format(1200), /1,200/);
    assert.deepEqual(Object.keys(card).sort(), ["format", "tooltip", "value"]);
    assert.equal(card.tooltip, "");
  });

  test("several currencies: the first figure, the others in the tooltip", () => {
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
  });

  test("no value is NumberCard's dash, with no sentence on hover (rule 4)", () => {
    const card = tile_card(
      { figures: [{ value: 0 }] },
      { ...opts, empty: true, empty_message: "No Purchase Invoices this month" }
    );
    assert.equal(card.value, null);
    assert.equal(card.tooltip, "");
  });

  test("the tile draws frappe-ui's NumberCard, not a card of our own, and passes it no change", () => {
    const source = readFileSync(
      new URL("./metric_tile.vue", import.meta.url),
      "utf8"
    );
    assert.match(source, /import \{ NumberCard \} from "frappe-ui\/charts"/);
    assert.doesNotMatch(source, /builder_shell\/number_card\.vue/);
    assert.doesNotMatch(source, /subtitle/);
    assert.doesNotMatch(source, /:delta/);
    // every home Metric is certified: a mark on each card says one thing four times (rule 3)
    assert.doesNotMatch(source, /badge-check|metric\.certified/);
  });
});
