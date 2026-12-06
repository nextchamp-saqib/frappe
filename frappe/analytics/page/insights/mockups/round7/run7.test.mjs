import { test } from "node:test";
import assert from "node:assert/strict";

import {
  change,
  change_text,
  month_label,
  months,
  open_at_end,
  running,
  year_rows,
} from "./run7.js";

test("a balance carries each month's movements from what stood before", () => {
  assert.deepEqual(running([120, -40, 0, 60], 800), [920, 880, 880, 940]);
  assert.deepEqual(running([], 5), []);
});

test("open at month end is opened so far less closed so far, from what was open before", () => {
  // 42 open before; 10 opened and 12 closed, then 8 and 3
  assert.deepEqual(open_at_end([10, 8], [12, 3], 42), [40, 45]);
});

test("a change against the year before: a percent, its tone, none without a year before", () => {
  assert.deepEqual(change(110, 100), { value: 10, unit: "%", tone: "good" });
  assert.deepEqual(change(90, 100, "Lower"), {
    value: -10,
    unit: "%",
    tone: "good",
  });
  assert.equal(change(5, null), null);
  assert.equal(change(5, 0), null);
  assert.equal(change_text(change(90, 100)), "−10%");
  assert.equal(change_text(change(100, 100)), "0%");
});

test("twelve months end with the last, and each row names the same month a year before", () => {
  const ms = months({ year: 2026, month: 10 });
  assert.equal(ms.length, 12);
  assert.equal(month_label(ms[0]), "Dec 2025");
  assert.equal(month_label(ms[11]), "Nov 2026");
  const rows = year_rows(ms.slice(0, 2), [10, 20], [8, null]);
  assert.equal(rows[0].before_label, "Dec 2024");
  assert.equal(rows[1].change, null);
});
