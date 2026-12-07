// node --test frappe/analytics/page/insights/builder_shell/result_format.test.mjs

import assert from "node:assert/strict";
import { describe, test } from "node:test";

import { cell_text, is_numeric } from "./result_format.js";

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

test("numbers are numeric; text and dates are not", () => {
  assert.ok(is_numeric({ type: "currency" }));
  assert.ok(is_numeric({ type: "count" }));
  assert.ok(!is_numeric({ type: "text" }));
  assert.ok(!is_numeric({ type: "date" }));
});

test("a cell keeps its value's own decimals, as its figure does (critic 6 #22)", () => {
  assert.equal(
    cell_text(50, { type: "percent", precision: 1 }, {}, "en-US"),
    "50.0%"
  );
  assert.equal(
    cell_text(52.64, { type: "percent", precision: 1 }, {}, "en-US"),
    "52.6%"
  );
  assert.equal(cell_text(50, { type: "percent" }, {}, "en-US"), "50%");
  assert.equal(
    cell_text(3.5, { type: "number", precision: 2 }, {}, "en-US"),
    "3.50"
  );
  assert.equal(
    cell_text(
      1234.5,
      { type: "currency", currency: "USD", precision: 0 },
      {},
      "en-US"
    ),
    "$1,235"
  );
  const site = { number_format: "#,###.##", currencies: {} };
  assert.equal(
    cell_text(3.5, { type: "number", precision: 2 }, {}, "en-US", site),
    "3.50"
  );
  // a whole number keeps its decimals too: a percent column's "20.00%" beside "18.54%" (220 L5)
  assert.equal(
    cell_text(20, { type: "number", precision: 2 }, {}, "en-US", site),
    "20.00"
  );
});
