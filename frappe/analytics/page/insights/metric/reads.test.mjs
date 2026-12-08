// node --test frappe/analytics/page/insights/metric/reads.test.mjs

import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { describe, test } from "node:test";

import {
  READ_FLOW,
  READ_LEVEL,
  READ_OPEN,
  READ_SNAPSHOT,
  read_words,
  reading_of,
  set_date,
  set_reading,
} from "./reads.js";

const __ = (s) => s;
const doc = (o = {}) => ({
  date_field: "posting_date",
  end_date_field: null,
  over_time: null,
  grain: null,
  ...o,
});

describe("a Metric's Each month row (choice 36 A): new words, the same fields", () => {
  test("each reading in idea A's words", () => {
    const w = read_words(__);
    assert.equal(w[READ_FLOW], "Month's total");
    assert.equal(w[READ_LEVEL], "Balance at month end");
    assert.equal(w[READ_SNAPSHOT], "Latest in month");
    assert.equal(w[READ_OPEN], "Open at month end");
  });

  test("the fields a saved Metric holds read as before", () => {
    assert.equal(reading_of(doc()), READ_FLOW);
    assert.equal(reading_of(doc({ over_time: "to_date" })), READ_LEVEL);
    assert.equal(
      reading_of(doc({ over_time: "snapshot", grain: "month" })),
      READ_SNAPSHOT
    );
    assert.equal(
      reading_of(doc({ over_time: "to_date", end_date_field: "closed_on" })),
      READ_OPEN
    );
  });

  test("a picked reading sets the fields the Date list set before", () => {
    const d = doc({ over_time: "to_date" });
    set_reading(d, { key: READ_FLOW });
    assert.deepEqual(
      [d.over_time, d.end_date_field, d.grain],
      [null, null, null]
    );
    set_reading(d, { key: READ_LEVEL });
    assert.deepEqual([d.over_time, d.end_date_field], ["to_date", null]);
    set_reading(d, { key: READ_SNAPSHOT });
    assert.deepEqual([d.over_time, d.grain], ["snapshot", "month"]);
    set_reading(d, { key: "grain:week", grain: "week" });
    assert.deepEqual([d.over_time, d.grain], ["snapshot", "week"]);
    set_reading(d, { key: "open:a:b", start: "opened_on", end: "closed_on" });
    assert.deepEqual(
      [d.date_field, d.end_date_field, d.over_time, d.grain],
      ["opened_on", "closed_on", "to_date", null]
    );
  });

  test("no date reads nothing over time; a start that is the end drops the end", () => {
    const d = doc({ over_time: "to_date", end_date_field: "closed_on" });
    set_date(d, "closed_on");
    assert.equal(d.end_date_field, null);
    assert.equal(d.over_time, "to_date");
    set_date(d, "");
    assert.deepEqual(
      [d.date_field, d.over_time, d.end_date_field],
      [null, null, null]
    );
  });

  test("the panel's four rows: Source, Value, Date, Each month, and the Date row says only its date", () => {
    const panel = readFileSync(
      new URL("./metric_panel.vue", import.meta.url),
      "utf8"
    );
    const at = (s) => panel.indexOf(s);
    assert.ok(at('data-section="source"') < at('data-section="values"'));
    assert.ok(at('data-section="values"') < at('data-section="date"'));
    assert.ok(at('data-section="date"') < at('data-section="reads"'));
    for (const old of [
      "Each month shows",
      "Read it over time by",
      "Count or add up the rows of",
      "level by {0}",
    ])
      assert.ok(!panel.includes(old), old);
  });
});
