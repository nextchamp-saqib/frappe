// node --test frappe/analytics/page/insights/list_fit.test.mjs

import assert from "node:assert/strict";
import { describe, test } from "node:test";

import { cut_at_word, plan_columns, plan_tracks } from "./list_fit.js";

// Explore's Sales Invoice list as measured at 14px: a name, a status, a date, an amount, an ID
const INVOICES = [
  { value: 205, head: 112 }, // Customer Name: "Safeguard Industrial Supplies"
  { value: 46, head: 58 }, // Status: "Unpaid"
  { value: 80, head: 96, figure: true }, // Posting Date
  { value: 92, head: 90, figure: true }, // Grand Total: "$ 50,704.48"
  { value: 150, head: 34 }, // ID: "ACC-SINV-2026-01395"
];
const used = (p) =>
  p.widths.reduce((a, b) => a + b, 0) + 16 * (p.widths.length - 1) + 24;

describe("a table that has the room", () => {
  test("cuts nothing, and gives what is left to the first text column, not the last", () => {
    const p = plan_columns(INVOICES, 811);
    assert.equal(p.scroll, false);
    assert.deepEqual(p.widths.slice(1), [58, 96, 92, 150]);
    assert.equal(p.grow, 0);
    assert.ok(p.widths[0] >= 205);
    assert.equal(plan_tracks(p)[0], `minmax(${p.widths[0]}px, 1fr)`);
    assert.equal(plan_tracks(p)[4], "150px");
  });
});

describe("a table with less room than its texts", () => {
  test("never cuts a figure: the texts give way, the narrowest made whole first", () => {
    const p = plan_columns(INVOICES, 570);
    assert.equal(p.scroll, false);
    assert.equal(p.widths[2], 80);
    assert.equal(p.widths[3], 92);
    // the status (its head "Status") and the ID are whole, the name takes the rest and is cut
    assert.equal(p.widths[1], 58);
    assert.equal(p.widths[4], 150);
    assert.equal(p.grow, 0);
    assert.ok(p.widths[0] < 205 && p.widths[0] >= 64);
    assert.ok(used(p) <= 570);
  });

  test("leftover room goes to the column that is cut, even when it is not the first", () => {
    const cols = [
      { value: 60, head: 40 }, // a short code, whole
      { value: 70, head: 60, figure: true },
      { value: 300, head: 50 }, // a long remark
    ];
    const p = plan_columns(cols, 400);
    assert.equal(p.widths[0], 60);
    assert.equal(p.grow, 2);
    assert.equal(used(p), 400);
  });

  test("heads are made whole only after every value is", () => {
    const cols = [
      { value: 200, head: 60 },
      { value: 92, head: 150, figure: true }, // "Outstanding Amount" over "₹ 1,23.00"
    ];
    const tight = plan_columns(cols, 300);
    assert.equal(tight.widths[1], 92);
    const wide = plan_columns(cols, 600);
    assert.equal(wide.widths[1], 150);
    assert.equal(wide.grow, 0);
  });
});

test("a head keeps a few letters over narrow figures", () => {
  // "Sales Invoices" over counts of three figures
  const p = plan_columns(
    [
      { value: 300, head: 60 },
      { value: 29, head: 110, figure: true },
    ],
    200
  );
  assert.equal(p.widths[1], 64);
});

test("a text gives way to its least width before the table scrolls (Total Stock Value at 390)", () => {
  const cols = [
    { value: 80, head: 97, figure: true },
    { value: 90, head: 122, figure: true },
    { value: 140, head: 34 },
  ];
  const p = plan_columns(cols, 346);
  assert.equal(p.scroll, false);
  assert.ok(p.widths[0] >= 80 && p.widths[1] >= 90);
});

describe("a table narrower than its figures", () => {
  test("scrolls sideways only then, with every text at its least width", () => {
    // Top 10 at 390: a name and three amounts in a 312px box
    const cols = [
      { value: 180, head: 60 },
      { value: 120, head: 70, figure: true },
      { value: 40, head: 110, figure: true },
      { value: 120, head: 140, figure: true },
    ];
    const p = plan_columns(cols, 312);
    assert.equal(p.scroll, true);
    assert.deepEqual(p.widths, [64, 120, 64, 120]);
    assert.equal(p.total, 64 + 120 + 64 + 120 + 48 + 24);
  });

  test("a text shorter than the least width keeps its own width", () => {
    const p = plan_columns(
      [
        { value: 40, head: 30 },
        { value: 500, head: 30, figure: true },
      ],
      200
    );
    assert.deepEqual(p.widths, [40, 500]);
  });
});

test("an icon before a text is not counted in its least width", () => {
  const p = plan_columns(
    [
      { value: 300, head: 40, extra: 24 },
      { value: 900, head: 40, figure: true },
    ],
    100
  );
  assert.equal(p.widths[0], 88);
});

test("a column with its own width keeps it", () => {
  const p = plan_columns(
    [
      { value: 300, head: 40 },
      { fixed: 32, value: 0 },
    ],
    1000
  );
  assert.equal(p.widths[1], 32);
  assert.equal(p.grow, 0);
});

describe("a cut text", () => {
  const width = (t) => t.length * 8; // 8px a letter
  test("ends at a word, never inside one", () => {
    assert.equal(cut_at_word("Jaipur Timber Works", 100, width), "Jaipur…");
    assert.equal(
      cut_at_word("Jaipur Timber Works", 120, width),
      "Jaipur Timber…"
    );
  });
  test("drops a dangling joiner before the ellipsis", () => {
    assert.equal(
      cut_at_word("Om Electricals & Controls", 150, width),
      "Om Electricals…"
    );
  });
  test("a text that fits is not cut, and a first word too long is the cell's to cut", () => {
    assert.equal(cut_at_word("Agra Builders", 200, width), null);
    assert.equal(cut_at_word("ACC-SINV-2026-01395", 80, width), null);
  });
});
