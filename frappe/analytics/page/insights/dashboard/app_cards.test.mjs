// node --test frappe/analytics/page/insights/dashboard/app_cards.test.mjs
import assert from "node:assert/strict";
import test from "node:test";

import { app_place, is_reset_offered, reset_card } from "./app_cards.js";

const chart = (name, width = "Half") => ({
  item_type: "Chart",
  chart: name,
  width,
});
const shipped = [
  { item_type: "Text", text: "Notes", width: "Full" },
  chart("A"),
  chart("B"),
  chart("C", "Full"),
];
const card = (name, width = "Half", more = {}) => ({
  _key: name,
  ...chart(name, width),
  ...more,
});
const names = (items) => items.map((i) => i.chart || i.text);

test("a hidden card goes back after the nearest of the app's cards before it", () => {
  const items = [
    { _key: "t", item_type: "Text", text: "Notes" },
    card("C", "Full"),
    card("A"),
  ];
  assert.equal(app_place(shipped, items, "B"), 3);
  assert.equal(app_place(shipped, items, "A"), 1);
  // none of the app's cards before it on the draft: first
  assert.equal(app_place(shipped, [card("C")], "A"), 0);
});

test("Reset this card puts a moved, resized card back at the app's place and width", () => {
  const items = [
    card("C", "Full"),
    card("B", "Third", { customized: true }),
    card("A"),
  ];
  const after = reset_card(shipped, items, "B");
  assert.deepEqual(names(after), ["C", "A", "B"]);
  assert.equal(after[2].width, "Half");
  assert.equal(after[2].customized, false);
  assert.deepEqual(
    names(items),
    ["C", "B", "A"],
    "the draft given is not changed"
  );
  assert.equal(reset_card(shipped, items, "missing"), items);
});

test("Reset this card is offered for the app's cards the site moved or resized, not for its own", () => {
  assert.equal(is_reset_offered(shipped, card("A")), false);
  assert.equal(is_reset_offered(shipped, card("A", "Third")), true);
  assert.equal(
    is_reset_offered(shipped, card("A", "Half", { customized: true })),
    true
  );
  assert.equal(
    is_reset_offered(shipped, card("S", "Third", { added: true })),
    false
  );
  assert.equal(
    is_reset_offered(shipped, { _key: "t", item_type: "Text", text: "Ours" }),
    false
  );
});
