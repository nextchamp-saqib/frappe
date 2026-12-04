// node --test frappe/analytics/page/insights/errors.test.mjs

import assert from "node:assert/strict";
import { test } from "node:test";

import { can_retry, clock_text, error_text, stale_note } from "./errors.js";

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
  // as frappe-ui's frappeRequest rejects: a 500 with no messages of the site's gets a placeholder
  for (const [status, messages] of [
    [500, ["Internal Server Error"]],
    [502, ["Internal Server Error"]],
    [500, ["'NoneType' object is not subscriptable"]],
  ]) {
    const e = Object.assign(new Error("/api/method/x TypeError"), {
      exc_type: status === 500 ? "TypeError" : undefined,
      status,
      response: { status },
      messages,
    });
    assert.match(error_text(e), /could not answer/);
    assert.equal(can_retry(e), true);
  }
});

test("a refusal with no words of the site's says the plain reason", () => {
  const e = Object.assign(new Error("x"), {
    exc_type: "PermissionError",
    status: 403,
    messages: ["Internal Server Error"],
  });
  assert.match(error_text(e), /do not have permission/);
});

test("a fault in the page is not a site out of reach", () => {
  let e;
  try {
    null.x;
  } catch (err) {
    e = err;
  }
  assert.doesNotMatch(error_text(e), /Could not reach/);
  assert.equal(can_retry(e), false);
});

test("a failed refresh says the result on screen is old, and what failed (critic 5 B-3)", () => {
  const at = new Date(2026, 10, 30, 14, 5);
  const note = stale_note(new TypeError("Failed to fetch"), at);
  assert.equal(note.text, "Could not refresh: this is the result of 14:05");
  assert.match(note.description, /Could not reach the site/);
  assert.equal(note.short, "Not refreshed since 14:05");
  assert.match(
    stale_note(new TypeError("Failed to fetch"), null).text,
    /from before/
  );
  assert.equal(
    stale_note(new TypeError("Failed to fetch"), at, { more: true }).text,
    "Could not load more rows"
  );
});

test("a failed refresh tells the time on the site's clock, as the site writes a time (critic 6 #29)", () => {
  // 09:00 UTC is 14:30 in Kolkata, whatever the browser's zone; the site writes HH:mm:ss
  const at = new Date(Date.UTC(2026, 11, 1, 9, 0, 5));
  const asked = [];
  const host = {
    timezone: "Asia/Kolkata",
    format: (v, df) => (asked.push([v, df.fieldtype]), v),
  };
  const note = stale_note(new TypeError("Failed to fetch"), at, { host });
  assert.equal(note.text, "Could not refresh: this is the result of 14:30:05");
  assert.deepEqual(asked, [["14:30:05", "Time"]]);
  assert.doesNotMatch(note.text, /AM|PM/);
  // no host format: the 24-hour clock of the site's zone
  assert.equal(clock_text(at, { time_zone: "America/New_York" }), "04:00");
});

test("a refusal of what is asked offers no Retry; the site's rate limit does", () => {
  const refused = Object.assign(new Error("x"), {
    exc_type: "ParentValueError",
    status: 417,
    messages: [
      "<strong>Grand Total</strong> is a value of each Sales Invoice, not of its Sales Invoice Item rows: added up here, it counts once for each row. Add it up on Sales Invoice.",
    ],
  });
  assert.match(
    error_text(refused),
    /^Grand Total is a value of each Sales Invoice/
  );
  assert.equal(can_retry(refused), false);
  const limited = Object.assign(new Error("x"), {
    exc_type: "RateLimitExceededError",
    status: 429,
    messages: ["Too many requests"],
  });
  assert.equal(can_retry(limited), true);
});
