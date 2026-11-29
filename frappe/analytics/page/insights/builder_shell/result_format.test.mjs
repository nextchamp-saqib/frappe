// node --test frappe/analytics/page/insights/builder_shell/result_format.test.mjs

import assert from "node:assert/strict";
import { describe, test } from "node:test";

import {
  cell_text,
  fit_numbers,
  is_numeric,
  min_width,
  track,
} from "./result_format.js";

describe("a cell", () => {
  test("counts and amounts carry separators", () => {
    assert.equal(cell_text(1474, { type: "count" }), "1,474");
    assert.equal(cell_text(1395, { type: "count" }, {}, "en-IN"), "1,395");
    assert.equal(
      cell_text(13693670, { type: "count" }, {}, "en-IN"),
      "1,36,93,670"
    );
  });

  test("an amount takes its own currency's sign, from the column or the row", () => {
    assert.equal(
      cell_text(13693670, { type: "currency", currency: "INR" }, {}, "en-IN"),
      "₹1,36,93,670.00"
    );
    const col = { type: "currency", currency_key: "currency" };
    assert.equal(
      cell_text(88015761.94, col, { currency: "USD" }),
      "$88,015,761.94"
    );
    assert.equal(cell_text(5, { type: "currency" }), "5.00");
  });

  test("with the site's formats, an amount takes its currency's own grouping, as Desk", () => {
    const formats = {
      number_format: "#,##,###.##",
      currencies: { USD: "#,###.##", INR: "#,##,###.##" },
    };
    const col = { type: "currency", currency_key: "currency" };
    assert.equal(
      cell_text(88015761.94, col, { currency: "USD" }, "en-IN", formats),
      "$ 88,015,761.94"
    );
    assert.equal(
      cell_text(13693670, col, { currency: "INR" }, "en-IN", formats),
      "₹ 1,36,93,670.00"
    );
    assert.equal(
      cell_text(13693670, { type: "count" }, {}, "en-IN", formats),
      "1,36,93,670"
    );
    assert.equal(
      cell_text(1234, { type: "count" }, {}, "en-US", {
        number_format: "#.###,##",
      }),
      "1.234"
    );
  });

  test("an empty cell is none, so the table can say so; zero is a number", () => {
    assert.equal(cell_text(null, { type: "text" }), null);
    assert.equal(cell_text("", { type: "text" }), null);
    assert.equal(cell_text(0, { type: "count" }), "0");
  });

  test("text is itself", () => {
    assert.equal(cell_text("Agra Builders", { type: "text" }), "Agra Builders");
  });
});

describe("the columns", () => {
  test("numbers are numeric and get a fixed width; text takes the room", () => {
    assert.ok(is_numeric({ type: "currency" }));
    assert.ok(!is_numeric({ type: "text" }));
    assert.equal(track({ type: "count" }), "7rem");
    assert.equal(track({ type: "text" }), "minmax(8rem, 1fr)");
    assert.equal(track({ type: "text", width: "12rem" }), "12rem");
  });

  test("an amount is never cut: its column widens to its longest value", () => {
    const columns = [
      { key: "customer", type: "text" },
      { key: "total", type: "currency" },
      { key: "n", type: "count" },
    ];
    const rows = [
      { customer: "Agra Builders", total: "₹ 1,23,45,67,890.00", n: "12" },
      { customer: "Surat", total: "₹ 2,800.00", n: "3" },
    ];
    const fitted = fit_numbers(columns, rows, (r, c) => r[c.key]);
    assert.equal(fitted[0], columns[0]);
    assert.equal(track(fitted[1]), "13rem");
    // a short one keeps its usual width
    assert.equal(fitted[2], columns[2]);
    assert.equal(min_width(fitted), "29.5rem");
  });

  test("a numeric head is cut only where the table has no room", () => {
    const columns = [
      { key: "month", type: "date" },
      {
        key: "total",
        type: "currency",
        label: "Sum of Grand Total (Company Currency)",
      },
    ];
    const fitted = fit_numbers(
      columns,
      [{ total: "₹ 2,800.00" }],
      (r, c) => r[c.key]
    );
    // as wide as its head while there is room, its usual width when there is none
    assert.equal(track(fitted[1]), "minmax(10rem, 22rem)");
    assert.equal(min_width(fitted), "19.5rem");
  });

  test("a narrow window scrolls the table instead of crushing it", () => {
    assert.equal(
      min_width([{ type: "text" }, { type: "count" }, { type: "currency" }]),
      "26.5rem"
    );
  });
});
