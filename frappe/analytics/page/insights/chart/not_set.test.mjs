// node --test frappe/analytics/page/insights/chart/not_set.test.mjs
// An empty group is worded one way, "Not Set", in a row, a level and a pick (R510).

import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";

const root = new URL("..", import.meta.url).pathname;

function* sources(dir) {
  for (const e of readdirSync(dir, { withFileTypes: true })) {
    if (e.name === "mockups" || e.name === "node_modules") continue;
    const path = join(dir, e.name);
    if (e.isDirectory()) yield* sources(path);
    else if (/\.(js|vue)$/.test(e.name)) yield path;
  }
}

test('the screens say "Not Set", never "Not set"', () => {
  const odd = [...sources(root)].filter((p) =>
    readFileSync(p, "utf8").includes('__("Not set")')
  );
  assert.deepEqual(odd, []);
});
