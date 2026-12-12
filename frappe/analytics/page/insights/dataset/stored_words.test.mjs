import { test } from "node:test";
import assert from "node:assert/strict";

import {
  as_of_words,
  card_as_of,
  failed_refresh,
  oldest_stored,
  rows_from,
} from "./stored_words.js";

const today = "2026-12-06";

test("stored rows say when they are from: the time today, the day before", () => {
  assert.equal(as_of_words("2026-12-06 09:00:12.5", { today }), "09:00");
  assert.equal(as_of_words("2026-12-05 21:15:00", { today }), "5 Dec, 21:15");
  assert.equal(as_of_words("2025-12-31 08:00:00", { today }), "31 Dec 2025");
  assert.equal(as_of_words(null, { today }), "");
});

test("a foot says stored rows and how often they refresh, live rows as before", () => {
  const stored = [
    {
      name: "X",
      stored: true,
      as_of: "2026-12-06 09:00:00",
      refresh_every: "Hourly",
    },
  ];
  assert.equal(
    rows_from(stored, undefined, { today }),
    "rows as of 09:00, refreshed hourly"
  );
  assert.equal(
    rows_from([{ seconds: 0.4 }]),
    "read from its query now, in 0.4 s"
  );
  // a Stored Dataset with no file yet was read live, and says so
  assert.equal(
    rows_from([{ seconds: 0.4, stored: false, refresh_every: "Daily" }]),
    "read from its query now, in 0.4 s"
  );
});

test("of two stored Datasets the older rows are said", () => {
  const reads = [
    { name: "A", stored: true, as_of: "2026-12-06 09:00:00" },
    { name: "B", stored: true, as_of: "2026-12-06 07:00:00" },
    { name: "C", stored: false, as_of: "2026-12-06 10:00:00" },
  ];
  assert.equal(oldest_stored(reads).name, "B");
  assert.equal(card_as_of(reads, undefined, { today }), "as of 07:00");
  assert.equal(card_as_of([{ name: "C", stored: false, as_of: "x" }]), "");
});

test("a failed refresh is said only where the server says why", () => {
  assert.equal(failed_refresh([{ name: "A", stored: true, as_of: "t" }]), null);
  const failed = failed_refresh(
    [
      {
        name: "A",
        stored: true,
        as_of: "2026-12-06 09:00:00",
        refresh_failed: "Too many rows",
      },
    ],
    undefined,
    { today }
  );
  assert.deepEqual(failed, {
    dataset: "A",
    short: "Refresh failed: rows as of 09:00",
    why: "Too many rows",
  });
  assert.equal(
    failed_refresh([{ name: "A", stored: false, refresh_failed: "x" }]).short,
    "Refresh failed: read live for now"
  );
});

test("a far source's kept figures say their age on a card and in a foot (ticket 247)", () => {
  const kept = [
    { name: "Live", as_of: "2026-12-06 10:00:00" },
    {
      name: "Sales Invoice (ERP)",
      kept: true,
      as_of: "2026-12-06 09:12:00",
      keep_results: "An hour",
    },
  ];
  assert.equal(card_as_of(kept, undefined, { today }), "as of 09:12");
  assert.equal(
    rows_from(kept, undefined, { today }),
    "figures as of 09:12, kept an hour"
  );
  // read now, not kept: a live read says nothing of an age
  assert.equal(
    card_as_of(
      [{ name: "X", as_of: "2026-12-06 10:00:00", pushed: true }],
      undefined,
      { today }
    ),
    ""
  );
});
