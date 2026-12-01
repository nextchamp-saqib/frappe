// node --test frappe/analytics/page/insights/explore_link.test.mjs

import assert from "node:assert/strict";
import { describe, test } from "node:test";

import { refusal_parts, refused_detail, refused_ways } from "./explore_link.js";

const __ = (text, args = []) => text.replace(/\{(\d+)\}/g, (_, i) => args[i]);

describe("one refusal for a chart, a metric, a dashboard and a card (critic 6 #9)", () => {
  test("a card that says only what is refused gets the one line and the ways out", () => {
    const parts = refusal_parts({ detail: "", actions: null }, __);
    assert.equal(parts.detail, refused_detail(__));
    assert.deepEqual(
      parts.actions.map((a) => a.key),
      refused_ways(__).map((a) => a.key)
    );
    assert.equal(parts.own, true);
  });

  test("a caller's own words and buttons stand", () => {
    const mine = [{ key: "role", label: "Ask" }];
    const parts = refusal_parts(
      { detail: "Ask for the role.", actions: mine },
      __
    );
    assert.deepEqual(parts, {
      detail: "Ask for the role.",
      actions: mine,
      own: false,
    });
  });
});
