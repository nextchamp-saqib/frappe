// node --test frappe/analytics/page/insights/explore/open_states.test.mjs
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import { filter_item_selector, not_on_site, unsaved } from "./open_states.js";

const here = (f) => new URL(f, import.meta.url);

test("critic 6 #30: a saved chart still loading has nothing to save", () => {
  const own = [{ source: "Sales Invoice" }];
  const saved = JSON.stringify(own);
  // the first result has not set the saved steps yet: Save is off
  assert.equal(
    unsaved({ chart: { name: "Net Sales" }, saved: null, own }),
    false
  );
  assert.equal(unsaved({ chart: { name: "Net Sales" }, saved, own }), false);
  const changed = [{ source: "Sales Invoice", group: ["status"] }];
  assert.equal(
    unsaved({ chart: { name: "Net Sales" }, saved, own: changed }),
    true
  );
  // the same steps said two ways, or a way taken for this visit only
  assert.equal(
    unsaved({ chart: {}, saved, own: changed, same: () => true }),
    false
  );
  assert.equal(
    unsaved({ chart: {}, saved, own: changed, only_visit: true }),
    false
  );
  // no saved chart: Explore's own work is never "unsaved changes to a chart"
  assert.equal(unsaved({ chart: null, saved, own: changed }), false);
});

test("critic 6 #44: only a DocType that does not exist is 'not on this site'", () => {
  const gone = { exc_type: "DoesNotExistError" };
  assert.equal(
    not_on_site(gone, { type: "DocType", name: "Salary Slip" }),
    true
  );
  assert.equal(not_on_site(gone, { type: "Result" }), false);
  assert.equal(
    not_on_site({ exc_type: "PermissionError" }, { type: "DocType" }),
    false
  );
  assert.equal(
    not_on_site(new TypeError("Failed to fetch"), { type: "DocType" }),
    false
  );
});

test("critic 6 #11: an empty result's button opens the row filters_section.vue draws", () => {
  const filters = readFileSync(here("./filters_section.vue"), "utf8");
  const steps = readFileSync(here("./step_sections.vue"), "utf8");
  // the rows and the step the selector names are the ones the panel draws
  assert.match(filters, /data-row="date"/);
  assert.match(filters, /:data-row="`filter:\$\{f\[0\]\}`"/);
  assert.match(filters, /data-section-filters/);
  assert.match(steps, /:data-step="index"/);
  assert.equal(
    filter_item_selector("period"),
    '[data-step="0"] [data-section-filters] [data-row=date] [data-item-open]'
  );
  assert.equal(
    filter_item_selector("1:status"),
    '[data-step="1"] [data-section-filters] [data-row="filter:status"] [data-item-open]'
  );
  // a linked field's name holds a dot and a colon is only the step's
  assert.equal(
    filter_item_selector("0:customer.territory"),
    '[data-step="0"] [data-section-filters] [data-row="filter:customer.territory"] [data-item-open]'
  );
});
