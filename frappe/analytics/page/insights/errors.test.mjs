// node --test frappe/analytics/page/insights/errors.test.mjs

import assert from "node:assert/strict";
import { test } from "node:test";

import { can_retry, error_text } from "./errors.js";

test("a refusal says the site's reason as plain text, never its markup (ticket 90)", () => {
  const e = Object.assign(new Error("x"), {
    exc_type: "PermissionError",
    messages: ["Insufficient Permission for <strong>Purchase Order</strong>"],
  });
  assert.equal(error_text(e), "You cannot read Purchase Order");
  assert.equal(can_retry(e), false);
});

test("a request that never reached the site says so, not the browser's words", () => {
  const e = new TypeError("Failed to fetch");
  assert.doesNotMatch(error_text(e), /Failed to fetch/);
  assert.match(error_text(e), /Could not reach the site/);
  assert.equal(can_retry(e), true);
});

test("a site that failed on the request says so, not its exception", () => {
  const e = Object.assign(
    new Error("TypeError: 'NoneType' object is not subscriptable"),
    {
      exc_type: "TypeError",
      status: 500,
      messages: [],
    }
  );
  assert.match(error_text(e), /could not answer/);
  assert.equal(can_retry(e), true);
});
