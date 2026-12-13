import { test } from "node:test";
import assert from "node:assert/strict";

import {
  ANY_TIME,
  from_words,
  mark_own,
  own_step,
  period_row,
  typed_period,
  period_groups,
  period_key,
  period_words,
  range_of_period,
} from "./periods.js";

const keys = (groups) => groups.flatMap((g) => g.items.map((i) => i.key));

test("the fiscal year is offered only where the site has one, the hours only on a time", () => {
  assert.ok(!keys(period_groups()).includes("This fiscal year"));
  assert.ok(!keys(period_groups()).includes("Last 24 hours"));
  assert.ok(keys(period_groups({ fiscal: true })).includes("This fiscal year"));
  assert.ok(keys(period_groups({ hours: true })).includes("Last 24 hours"));
  // weeks and the rows that take dates have headings of their own (critic 4 F-17)
  const labels = period_groups().map((g) => g.label);
  assert.deepEqual(labels, [
    "",
    "Years",
    "Quarters",
    "Months",
    "Weeks",
    "Days",
    "Custom",
  ]);
  const of = (label) =>
    period_groups()
      .find((g) => g.label === label)
      .items.map((i) => i.key);
  assert.deepEqual(of("Weeks"), ["This week", "Last week"]);
  assert.deepEqual(of("Custom"), ["Last…", "Before…", "After…", "Between…"]);
});

test("every preset reads back as itself", () => {
  for (const key of keys(period_groups({ fiscal: true, hours: true }))) {
    if (key.endsWith("…")) continue;
    assert.equal(period_key(range_of_period(key)), key, key);
  }
});

test("a range saved from Desk opens on the preset it is", () => {
  assert.equal(period_key({ last: 1, unit: "year" }), "Last 12 months");
  assert.equal(period_key({ last: 1, unit: "quarter" }), "Last 3 months");
  assert.equal(period_key(null), ANY_TIME);
  assert.deepEqual(period_key({ last: 5, unit: "week" }), {
    last: 5,
    unit: "week",
    to_date: false,
  });
});

test("a period of one's own: last N of a unit, before a day, after a day", () => {
  const own = [
    [{ last: 8, unit: "week" }, "Last 8 weeks", "last"],
    [
      { last: 12, unit: "week", periods: "to_date" },
      "Last 12 weeks to date",
      "last",
    ],
    [{ last: 45, unit: "day" }, "Last 45 days", "last"],
    [{ last: 2, unit: "quarter" }, "Last 6 months", null],
    [{ to: "2026-06-30" }, "Before 2026-07-01", "before"],
    [{ from: "2026-08-22" }, "After 2026-08-21", "after"],
  ];
  for (const [range, words, step] of own) {
    const key = period_key(range);
    assert.equal(period_words(range), words);
    assert.equal(own_step(key), step, words);
    // what the item opens on is what Apply writes back
    const back = range_of_period(key);
    assert.equal(period_words(back), words);
  }
  assert.deepEqual(range_of_period({ last: 8, unit: "week", to_date: false }), {
    last: 8,
    unit: "week",
  });
  // to date on a day is the day itself: not kept
  assert.deepEqual(range_of_period({ last: 3, unit: "day", to_date: true }), {
    last: 3,
    unit: "day",
  });
  // one of a unit keeps its number, apart from the calendar's "Last week"
  assert.equal(period_words({ last: 1, unit: "week" }), "Last 1 week");
  assert.equal(
    period_words({ calendar: "previous", unit: "week" }),
    "Last week"
  );
});

test("the list's own rows follow its presets; Is set only on a date filter", () => {
  const last = (o) =>
    period_groups(o)
      .at(-1)
      .items.map((i) => i.key);
  assert.deepEqual(last(), ["Last…", "Before…", "After…", "Between…"]);
  assert.deepEqual(last({ set: true }).slice(-2), ["Is set", "Is not set"]);
});

test("a range the list does not hold is said in words", () => {
  assert.equal(period_words({ last: 5, unit: "week" }), "Last 5 weeks");
  assert.equal(period_words({ last: 1, unit: "year" }), "Last 12 months");
  assert.equal(
    period_words(
      { from: "2026-04-02", to: "2026-09-30" },
      { day: (d) => d.slice(5) }
    ),
    "04-02 to 09-30"
  );
  assert.equal(period_words({ from: "2026-04-01" }), "After 2026-03-31");
  // whole months read as months, short enough for the item
  const months = (from, to) =>
    period_words({ from, to }, { day: (d) => d, locale: "en-US" });
  assert.equal(months("2025-01-01", "2026-10-31"), "Jan 2025 – Oct 2026");
  assert.equal(months("2026-02-01", "2026-02-28"), "Feb 2026");
  assert.equal(months("2026-04-01", "2026-09-30"), "Apr – Sep 2026");
  assert.equal(months("2024-02-01", "2024-02-29"), "Feb 2024");
  assert.equal(months("2025-01-01", "2026-10-30"), "2025-01-01 to 2026-10-30");
  assert.equal(months("2025-01-02", "2026-10-31"), "2025-01-02 to 2026-10-31");
});

test("two days are a range between them", () => {
  assert.deepEqual(range_of_period({ between: ["2026-04-01", "2026-09-30"] }), {
    from: "2026-04-01",
    to: "2026-09-30",
  });
  assert.equal(range_of_period(ANY_TIME), null);
});

test("a span typed in the search is offered as it reads", () => {
  assert.deepEqual(typed_period("last 8 weeks"), {
    last: 8,
    unit: "week",
    to_date: false,
  });
  assert.deepEqual(typed_period("Last 45 d"), {
    last: 45,
    unit: "day",
    to_date: false,
  });
  assert.deepEqual(typed_period("last 2 q"), {
    last: 2,
    unit: "quarter",
    to_date: false,
  });
  assert.equal(typed_period("last 8"), null);
  assert.equal(typed_period("last 0 weeks"), null);
  assert.equal(typed_period("last 3 hours"), null);
  assert.deepEqual(typed_period("last 3 hours", { hours: true }), {
    last: 3,
    unit: "hour",
    to_date: false,
  });
  assert.equal(typed_period("last week"), null);
});

test("the list opens on the row that holds the period, an own row saying its value", () => {
  const groups = period_groups();
  const words = (v) => period_words(range_of_period(v));
  assert.equal(period_row("This year"), "This year");
  assert.equal(period_row(null), ANY_TIME);
  assert.equal(
    period_row({ between: ["2026-10-01", "2026-10-31"] }),
    "Between…"
  );
  assert.equal(period_row({ last: 3, unit: "week", to_date: false }), "Last…");
  assert.equal(period_row({ before: "2026-06-30" }), "Before…");
  const hint = (g, key) =>
    g.flatMap((x) => x.items).find((i) => i.key === key).hint;
  const between = mark_own(
    groups,
    { between: ["2026-10-01", "2026-10-31"] },
    words
  );
  assert.equal(hint(between, "Between…"), "Oct 2026");
  assert.equal(hint(between, "Last…"), undefined);
  assert.equal(
    hint(
      mark_own(groups, { last: 8, unit: "week", to_date: true }, words),
      "Last…"
    ),
    "Last 8 weeks to date"
  );
  // a preset is marked on its own row: no row is changed
  assert.equal(mark_own(groups, "This year", words), groups);
});

test("before and after a day leave the day out, as Desk's Before and After do, in the picker's words (critic 5 C-14)", () => {
  assert.deepEqual(range_of_period({ before: "2026-06-01" }), {
    to: "2026-05-31",
  });
  assert.deepEqual(range_of_period({ after: "2026-06-01" }), {
    from: "2026-06-02",
  });
  assert.equal(
    period_words(range_of_period({ before: "2026-06-01" })),
    "Before 2026-06-01"
  );
  assert.equal(
    period_words(range_of_period({ after: "2026-06-01" })),
    "After 2026-06-01"
  );
  // read back, the item opens on the day picked
  assert.deepEqual(period_key(range_of_period({ before: "2026-03-01" })), {
    before: "2026-03-01",
  });
  assert.deepEqual(period_key(range_of_period({ after: "2024-02-28" })), {
    after: "2024-02-28",
  });
  assert.deepEqual(range_of_period({ after: "2024-02-28" }), {
    from: "2024-02-29",
  });
});

test("a date filter offers a day at least so long before today; a period does not", () => {
  assert.ok(keys(period_groups({ set: true })).includes("At least … ago"));
  assert.ok(!keys(period_groups()).includes("At least … ago"));
  const v = { ago: 30, unit: "day" };
  assert.equal(own_step(v), "ago");
  assert.equal(period_row(v), "At least … ago");
  assert.equal(period_words(range_of_period(v)), "At least 30 days ago");
  assert.equal(
    period_words(range_of_period({ ago: 1, unit: "month" })),
    "At least 1 month ago"
  );
});

test("a rolling range read by periods says the first day it reads (ticket 221)", () => {
  const range = { last: 3, unit: "month" };
  const covers = { from: "2026-09-01", to: "2026-12-08", interval: "month" };
  assert.equal(
    from_words("Last 3 months", range, covers),
    "Last 3 months, from 2026-09-01"
  );
  // with no periods, "Last 3 months" starts on a day the words do not say: it says it too
  assert.equal(
    from_words("Last 3 months", range, {
      ...covers,
      from: "2026-09-08",
      interval: null,
    }),
    "Last 3 months, from 2026-09-08"
  );
  // days, a calendar range, hours: their words already say the days
  assert.equal(
    from_words(
      "Last 30 days",
      { last: 30, unit: "day" },
      { ...covers, interval: null }
    ),
    "Last 30 days"
  );
  assert.equal(
    from_words("This year", { calendar: "current", unit: "year" }, covers),
    "This year"
  );
  assert.equal(
    from_words("Last 24 hours", { last: 24, unit: "hour" }, covers),
    "Last 24 hours"
  );
});

test("the last whole periods leave the running one out, in the spec and in words (R513)", () => {
  assert.deepEqual(range_of_period("Last 12 full months"), {
    last: 12,
    unit: "month",
    periods: "complete",
  });
  assert.equal(
    period_key({ last: 12, unit: "month", periods: "complete" }),
    "Last 12 full months"
  );
  // a span of one's own keeps it both ways
  const own = period_key({ last: 3, unit: "quarter", periods: "complete" });
  assert.deepEqual(own, {
    last: 3,
    unit: "quarter",
    to_date: false,
    complete: true,
  });
  assert.deepEqual(range_of_period(own), {
    last: 3,
    unit: "quarter",
    periods: "complete",
  });
  assert.equal(
    period_words({ last: 3, unit: "quarter", periods: "complete" }),
    "Last 3 full quarters"
  );
  assert.equal(
    period_words({ last: 1, unit: "week", periods: "complete" }),
    "Last 1 full week"
  );
});
