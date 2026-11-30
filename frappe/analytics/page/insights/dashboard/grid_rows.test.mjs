// node --test frappe/analytics/page/insights/dashboard/grid_rows.test.mjs
import assert from "node:assert/strict";
import test from "node:test";

import { number_rows } from "./grid_rows.js";

const card = (_key, width, type = "Number") => ({ _key, width, type });
const is_number = (i) => i.type === "Number";

test("numbers in a row of numbers take the row's height; one beside a chart does not (critic 4 #8, #14)", () => {
  const items = [
    card("a", "Quarter"),
    card("b", "Quarter"),
    card("c", "Quarter"),
    card("d", "Quarter"),
    card("e", "Half", "Bar"),
    card("f", "Quarter"),
    card("g", "Quarter"),
    card("h", "Full", "Line"),
  ];
  assert.deepEqual([...number_rows(items, is_number)], ["a", "b", "c", "d"]);
  // below a wide container a Quarter takes half: a, b | c, d | e, f | g | h
  assert.deepEqual(
    [...number_rows(items, is_number, "mid")],
    ["a", "b", "c", "d"]
  );
});

test("critic 5 #14, #15: each figure of a row moves down to the lowest one's line", async () => {
  const { figure_pads } = await import("./grid_rows.js");
  // Net Sales names its company over its figure; Invoices has none; a subtitle of three lines
  assert.deepEqual(figure_pads([88, 66, 66.4, 100]), [12, 34, 33.5, 0]);
  assert.deepEqual(figure_pads([50, 50]), [0, 0]);
});
