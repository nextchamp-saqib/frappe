import { test } from "node:test";
import assert from "node:assert/strict";

import {
  address_interval,
  address_period,
  interval_label,
  opening_interval,
  stored_interval,
  opening_period,
  period_key,
  period_label,
  range_label,
  range_of,
} from "./periods.js";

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
    "Jan – Mar 2026"
  );
  assert.equal(
    period_label("2026-01-02..2026-03-31", { locale: "en-GB" }),
    "2 Jan – 31 Mar 2026"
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

test("a dashboard opens on its saved period; the address overrides it for one visit", () => {
  assert.equal(opening_period(null, "this quarter"), "this quarter");
  assert.equal(opening_period("last year", "this quarter"), "last year");
  // an empty period in the address is each card's own, over a saved one
  assert.equal(opening_period("", "this quarter"), null);
  assert.equal(opening_period(null, null), null);
  // a saved period this version does not know opens as each card's own
  assert.equal(opening_period(null, "next decade"), null);
});

test("the address names the period only when it is not the saved one", () => {
  assert.equal(address_period("this quarter", "this quarter"), null);
  assert.equal(address_period("last year", "this quarter"), "last year");
  assert.equal(address_period(null, "this quarter"), "");
  assert.equal(address_period(null, null), null);
  assert.equal(address_period("any", null), "any");
});

test("Show by opens on the address's interval, else the dashboard's", () => {
  assert.equal(opening_interval(null, "Month"), "month");
  // every interval the Dashboard field stores, Hour too
  assert.equal(opening_interval(null, "Hour"), "hour");
  assert.equal(opening_interval("week", "Month"), "week");
  // an empty interval in the address is each card's own over a saved one
  assert.equal(opening_interval("", "Month"), null);
  assert.equal(opening_interval(null, ""), null);
  assert.equal(opening_interval("fortnight", "Month"), null);
});

test("the address says the interval only when it is not the saved one", () => {
  assert.equal(address_interval("month", "Month"), null);
  assert.equal(address_interval("week", "Month"), "week");
  assert.equal(address_interval(null, "Month"), "");
  assert.equal(address_interval(null, null), null);
  assert.equal(address_interval("week", null), "week");
});

test("the field stores an interval in Desk's words", () => {
  assert.equal(stored_interval("week"), "Week");
  assert.equal(stored_interval(null), "");
  assert.equal(interval_label("quarter"), "Show by quarter");
  assert.equal(interval_label(null), "Each card's interval");
});
