// node --test frappe/analytics/page/insights/list_table.test.mjs
// One table in the island: frappe-ui's List parts are composed in list_table.vue alone, so every
// list looks like frappe-ui's. reference_screen.vue draws frappe-ui's own List as the standard;
// mockups/ hold the design rounds Saqib picked from, as they were.

import assert from "node:assert/strict";
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join, relative } from "node:path";
import { test } from "node:test";

const ROOT = new URL(".", import.meta.url).pathname;
const ALLOWED = new Set(["list_table.vue", "reference/reference_screen.vue"]);
const SKIP = new Set(["mockups", "node_modules", "__pycache__"]);
const PARTS =
  /from\s+["']frappe-ui\/list["']|<(List|ListRow|ListRows|ListHeader|ListCell)[\s>]/;

function* sources(dir) {
  for (const name of readdirSync(dir)) {
    if (SKIP.has(name)) continue;
    const path = join(dir, name);
    if (statSync(path).isDirectory()) yield* sources(path);
    else if (/\.(vue|js)$/.test(name)) yield path;
  }
}

export function second_tables(root = ROOT) {
  const found = [];
  for (const path of sources(root)) {
    const file = relative(root, path);
    if (!ALLOWED.has(file) && PARTS.test(readFileSync(path, "utf8")))
      found.push(file);
  }
  return found;
}

test("no file but list_table.vue composes frappe-ui's List parts", () => {
  assert.deepEqual(second_tables(), []);
});

test("a <table> is not drawn by hand either", () => {
  const found = [];
  for (const path of sources(ROOT)) {
    if (/<table[\s>]/.test(readFileSync(path, "utf8")))
      found.push(relative(ROOT, path));
  }
  assert.deepEqual(found, []);
});
