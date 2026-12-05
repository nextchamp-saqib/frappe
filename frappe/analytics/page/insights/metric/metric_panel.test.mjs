// node --test frappe/analytics/page/insights/metric/metric_panel.test.mjs

import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

const source = readFileSync(
  new URL("./metric_panel.vue", import.meta.url),
  "utf8"
);

test("Better when can be set on a metric that has none (ticket 184)", () => {
  const format = source.slice(source.indexOf('data-section="format"'));
  const grid = format.slice(
    format.indexOf('v-if="edit"'),
    format.indexOf("v-else")
  );
  const control = grid.indexOf('data-metric="good_direction"');
  assert.ok(control > 0, "the edit grid holds the Better when control");
  // nothing between the grid and the control hides it
  const before = grid.slice(0, control);
  const opened = (before.match(/<template v-if/g) || []).length;
  const closed = (before.match(/<\/template>/g) || []).length;
  assert.equal(opened, closed, "the control is not inside a conditional block");
});
