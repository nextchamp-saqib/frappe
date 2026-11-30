import test from "node:test";
import assert from "node:assert/strict";
import { parse_text, unit_of, unknown_name } from "./formula.js";

// values by key: an amount, a count, a plain number and a percent
const FORMATS = {
  net: "currency",
  tax: "currency",
  count: "number",
  qty: "number",
  rate: "percent",
};
const unit = (text) =>
  unit_of(
    parse_text(text, (key) => (FORMATS[key] ? { v: key } : null)),
    (t) => FORMATS[t.v]
  );

test("a formula's unit follows what it divides and multiplies (U5)", () => {
  // an amount ÷ a count is an average: an amount
  assert.equal(unit("{net} / {count}"), "currency");
  assert.equal(unit("{net} / {qty}"), "currency");
  // an amount × or ÷ a plain number is an amount
  assert.equal(unit("{net} * 0.18"), "currency");
  assert.equal(unit("{net} / 12"), "currency");
  assert.equal(unit("2 * {net}"), "currency");
  // an amount ÷ an amount is a number, and with × 100 a percent
  assert.equal(unit("{tax} / {net}"), "number");
  assert.equal(unit("({net} - {tax}) / {net} * 100"), "percent");
  // a count ÷ a count is a number, and with × 100 a percent
  assert.equal(unit("{count} / {qty}"), "number");
  assert.equal(unit("{count} * 100 / {qty}"), "percent");
  // + and − keep the unit of their parts
  assert.equal(unit("{net} - {tax}"), "currency");
  assert.equal(unit("{net} + 100"), "currency");
  assert.equal(unit("{count} + {qty}"), "number");
  assert.equal(unit("{rate} - 5"), "percent");
  // parts in two units added are a plain number
  assert.equal(unit("{net} + {count}"), "number");
  assert.equal(unit("{net} / {count} - {tax} / {count}"), "currency");
  // a plain number alone is a number
  assert.equal(unit("100"), "number");
});

test("critic 5 C-29: words that name nothing the box can take are said, a number is not", () => {
  const labels = ["Billed net", "Payments Received"];
  assert.equal(
    unknown_name("zzz", labels, "value"),
    'No value named "zzz": pick one, or take the words out.'
  );
  assert.equal(unknown_name("bill", labels, "value"), "");
  assert.equal(unknown_name("12.5", labels, "value"), "");
  assert.equal(unknown_name("  ", labels, "value"), "");
});
