import assert from "node:assert/strict";
import { test } from "node:test";

import { stale_words } from "./stale_words.js";

test("the save-conflict alert names a person by their full name, never their login", () => {
  const by = {
    by: "sales.kaveri@example.com",
    by_name: "Kaveri Sales",
    at: "x",
  };
  assert.equal(
    stale_words(by, "Administrator", "now"),
    "Kaveri Sales changed this dashboard now, after you opened it"
  );
  assert.equal(
    stale_words({ ...by, chart: "Net Sales" }, "Administrator", "now"),
    "Kaveri Sales changed the chart Net Sales now, after you opened this dashboard"
  );
  // no name known: no login either
  assert.equal(
    stale_words({ by: "sales.kaveri@example.com" }, "Administrator", "now"),
    "Someone changed this dashboard now, after you opened it"
  );
  assert.equal(
    stale_words({ ...by }, "sales.kaveri@example.com", "now"),
    "You changed this dashboard now, after you opened it"
  );
  assert.match(
    stale_words(null, "Administrator", "now"),
    /modified after you opened it/
  );
});
