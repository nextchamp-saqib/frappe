// node --test frappe/analytics/page/insights/standard.test.mjs

import assert from "node:assert/strict";
import { describe, test } from "node:test";

import { copy_href, standard_menu, standard_note } from "./standard.js";

const __ = (text, args = []) => text.replace(/\{(\d+)\}/g, (_, i) => args[i]);

describe("a standard thing says whose it is (apps-design: A site's change)", () => {
  test("one the reader may copy offers Duplicate", () => {
    const who = {
      roles: [],
      owner: null,
      standard: "ERPNext",
      can_duplicate: true,
    };
    assert.equal(
      standard_note(who, __),
      "From ERPNext. Duplicate it to change it."
    );
  });
  test("one the reader may not copy is read only", () => {
    const who = {
      roles: [],
      owner: null,
      standard: "ERPNext",
      can_duplicate: false,
    };
    assert.equal(standard_note(who, __), "From ERPNext. Read only.");
  });
  test("a site's own says nothing here: its line names who can change it", () => {
    assert.equal(
      standard_note({ roles: ["System Manager"], owner: null }, __),
      ""
    );
    assert.equal(standard_note(null, __), "");
  });
  test("a copy opens on its own page", () => {
    assert.equal(
      copy_href("Metric", "Sales (copy)"),
      "/desk/insights/metrics/Sales%20(copy)"
    );
    assert.equal(
      copy_href("Dashboard", "Selling (copy)"),
      "/desk/insights/dashboards/Selling%20(copy)"
    );
    assert.equal(
      copy_href("Dataset", "Orders (copy)"),
      "/desk/insights/datasets/Orders%20(copy)"
    );
    assert.equal(
      copy_href("Chart", "ab12cd34ef"),
      "/desk/insights/charts/ab12cd34ef"
    );
  });
});

describe("a page menu offers what the server allows (ticket 191)", () => {
  const on = { duplicate: () => "dup", ship: () => "ship" };
  const labels = (rows) => rows.map((r) => r.label);

  test("a standard one offers Duplicate to whoever may make the copy", () => {
    const changers = { standard: "ERPNext", can_duplicate: true };
    assert.deepEqual(labels(standard_menu({ changers, on }, __)), [
      "Duplicate",
    ]);
    assert.deepEqual(
      labels(
        standard_menu(
          { changers: { ...changers, can_duplicate: false }, on },
          __
        )
      ),
      []
    );
  });

  test("the site's own offers no Duplicate here, and Ship only when the server says so", () => {
    assert.deepEqual(
      labels(
        standard_menu({ changers: { roles: ["System Manager"] }, on }, __)
      ),
      []
    );
    assert.deepEqual(
      labels(standard_menu({ may: { make_standard: false }, on }, __)),
      []
    );
    assert.deepEqual(
      labels(standard_menu({ may: { make_standard: true }, on }, __)),
      ["Ship with an app"]
    );
  });

  test("a row whose handler the page does not give is not offered", () => {
    assert.deepEqual(
      standard_menu({ may: { make_standard: true }, on: {} }, __),
      []
    );
  });
});
