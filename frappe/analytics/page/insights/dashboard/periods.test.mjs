import { test } from "node:test";
import assert from "node:assert/strict";

import { period_key, period_label, range_label, range_of } from "./periods.js";

test("every preset reads as a range the spec takes", () => {
  assert.deepEqual(range_of("this year"), {
    calendar: "current",
    unit: "year",
  });
  assert.deepEqual(range_of("last quarter"), {
    calendar: "previous",
    unit: "quarter",
  });
  assert.deepEqual(range_of("today"), { calendar: "current", unit: "day" });
  assert.deepEqual(range_of("last 30 days"), { last: 30, unit: "day" });
  assert.deepEqual(range_of("last 12 months"), { last: 12, unit: "month" });
  assert.deepEqual(range_of("this week"), {
    calendar: "current",
    unit: "week",
  });
  assert.deepEqual(range_of("this fiscal year"), {
    calendar: "current",
    unit: "fiscal_year",
  });
  assert.deepEqual(range_of("2026-01-01..2026-03-31"), {
    from: "2026-01-01",
    to: "2026-03-31",
  });
  assert.equal(range_of("any"), "any");
  assert.equal(range_of(null), null);
});

test("an old address's preset still reads; an unknown one is no pick", () => {
  assert.equal(period_key("This Year"), "this year");
  assert.equal(period_key("Last Month"), "last month");
  assert.equal(period_key("next year"), null);
});

test("the bar and a card say a period in words", () => {
  assert.equal(period_label(null), "Each card's period");
  assert.equal(period_label("last 30 days"), "Last 30 days");
  assert.equal(
    period_label("2026-01-01..2026-03-31", { locale: "en-GB" }),
    "1 Jan – 31 Mar 2026"
  );
  assert.equal(range_label({ last: 12, unit: "month" }), "Last 12 months");
  assert.equal(range_label({ last: 1, unit: "year" }), "Last 12 months");
  assert.equal(range_label({ last: 5, unit: "week" }), "Last 5 weeks");
  assert.equal(
    range_label({ calendar: "current", unit: "fiscal_year" }),
    "This fiscal year"
  );
  assert.equal(range_label(null), "Any time");
});
