import { test } from "node:test";
import assert from "node:assert/strict";

import {
  card_compare,
  opening_compare,
  periods_back,
  stored_compare,
  address_interval,
  address_period,
  interval_label,
  key_of_range,
  opening_interval,
  stored_interval,
  opening_period,
  own_key,
  own_value,
  period_key,
  period_label,
  range_label,
  range_of,
  stored_range,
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
  assert.equal(interval_label(null), "Show by: each card's own");
});

test("a period of one's own is an address key, a range and words, and opens its step", () => {
  const own = [
    [
      "last 8 weeks",
      { last: 8, unit: "week" },
      "Last 8 weeks",
      { last: 8, unit: "week", to_date: false },
    ],
    [
      "last 3 months to date",
      { last: 3, unit: "month", periods: "to_date" },
      "Last 3 months to date",
      { last: 3, unit: "month", to_date: true },
    ],
    [
      "..2026-06-30",
      { to: "2026-06-29" },
      "Before 30 Jun 2026",
      { before: "2026-06-30" },
    ],
    [
      "2026-08-22..",
      { from: "2026-08-23" },
      "After 22 Aug 2026",
      { after: "2026-08-22" },
    ],
  ];
  for (const [key, range, words, value] of own) {
    assert.equal(period_key(key), key);
    assert.deepEqual(range_of(key), range);
    assert.equal(period_label(key, { locale: "en-GB" }), words);
    assert.deepEqual(own_value(key), value);
    assert.equal(own_key(value), key);
  }
  // to date on days is the days: the key drops it
  assert.equal(own_key({ last: 3, unit: "day", to_date: true }), "last 3 days");
  assert.equal(period_key("last 0 weeks"), null);
  assert.equal(period_key(".."), null);
  // a preset stays a preset
  assert.equal(own_value("last 6 months"), null);
  assert.equal(
    own_key({ between: ["2026-01-01", "2026-03-31"] }),
    "2026-01-01..2026-03-31"
  );
});

test("the dashboard stores its period as the spec's range; the address keeps its words", () => {
  for (const key of [
    "this year",
    "last 30 days",
    "this fiscal year",
    "last 8 weeks",
    "last 3 months to date",
    "2026-01-01..2026-03-31",
    "..2026-06-30",
    "any",
  ]) {
    const stored = stored_range(key);
    assert.equal(key_of_range(JSON.parse(stored)), key, key);
  }
  assert.equal(stored_range("last 30 days"), '{"last":30,"unit":"day"}');
  assert.equal(stored_range("any"), '"any"');
  assert.equal(stored_range(null), "");
  assert.equal(key_of_range(null), null);
  // a range the list does not hold opens as each card's own
  assert.equal(key_of_range({ last: 2, unit: "fiscal_year" }), null);
});

test("a dashboard compares with N periods before, kept as the server reads it", () => {
  assert.equal(periods_back("periods:3"), 3);
  assert.equal(periods_back("periods:1"), null);
  assert.equal(periods_back("periods:25"), null);
  // saved as { periods: N }, asked as its JSON, opened from either
  assert.deepEqual(stored_compare("periods:3"), { periods: 3 });
  assert.equal(card_compare("periods:3"), '{"periods":3}');
  assert.equal(opening_compare(null, { periods: 6 }), "periods:6");
  assert.equal(opening_compare(null, 6), "periods:6");
  // the year and the period before stay as they were
  assert.equal(stored_compare("year"), "year");
  assert.equal(card_compare(null), "own");
  assert.equal(opening_compare("bogus", "year"), null);
});

test("the last whole periods have an address of their own (R513)", () => {
  assert.deepEqual(range_of("last 3 full months"), {
    last: 3,
    unit: "month",
    periods: "complete",
  });
  assert.equal(
    key_of_range({ last: 3, unit: "month", periods: "complete" }),
    "last 3 full months"
  );
  assert.deepEqual(range_of("last 12 full months"), {
    last: 12,
    unit: "month",
    periods: "complete",
  });
});
