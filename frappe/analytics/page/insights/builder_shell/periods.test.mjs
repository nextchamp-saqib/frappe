import { test } from "node:test";
import assert from "node:assert/strict";

import {
  ANY_TIME,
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
});

test("every preset reads back as itself", () => {
  for (const key of keys(period_groups({ fiscal: true, hours: true }))) {
    if (key === "Between…") continue;
    assert.equal(period_key(range_of_period(key)), key, key);
  }
});

test("a range saved from Desk opens on the preset it is", () => {
  assert.equal(period_key({ last: 1, unit: "year" }), "Last 12 months");
  assert.equal(period_key({ last: 1, unit: "quarter" }), "Last 3 months");
  assert.equal(period_key(null), ANY_TIME);
  assert.equal(period_key({ last: 5, unit: "week" }), null);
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
  assert.equal(period_words({ from: "2026-04-01" }), "From 2026-04-01");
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
