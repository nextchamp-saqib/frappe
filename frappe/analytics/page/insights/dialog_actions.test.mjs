// node --test frappe/analytics/page/insights/dialog_actions.test.mjs
// Every dialog of the island looks like frappe-ui's own (standard 1, critic 7 #16): its main button
// solid, every other button of its foot outline, as frappe-ui's dialog.confirm and dialog.prompt
// draw Cancel. A Button with no variant is frappe-ui's subtle, a grey fill that no dialog of
// frappe-ui's own has.
import assert from "node:assert/strict";
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join, relative } from "node:path";
import { test } from "node:test";

const ROOT = new URL(".", import.meta.url).pathname;
// the reference page shows frappe-ui's components as they come; the mockups are pictures
const SKIP = new Set(["node_modules", "__pycache__", "mockups", "reference"]);

function* components(dir) {
  for (const name of readdirSync(dir)) {
    if (SKIP.has(name)) continue;
    const path = join(dir, name);
    if (statSync(path).isDirectory()) yield* components(path);
    else if (name.endsWith(".vue")) yield path;
  }
}

/** The buttons of each dialog's foot: `<template #actions>` Buttons and `:actions` objects. */
function foot_buttons(source) {
  const out = [];
  for (const m of source.matchAll(
    /<template #actions>([\s\S]*?)<\/template>\s*<\/Dialog>/g
  ))
    for (const b of m[1].matchAll(/<Button\b([^>]*?)\/?>/g)) out.push(b[1]);
  for (const m of source.matchAll(/:actions="\[([\s\S]*?)\]"/g))
    for (const b of m[1].split(/\{\s*(?=label:)/).slice(1)) out.push(b);
  return out;
}

test("every button of a dialog's foot is solid or outline, as frappe-ui's own dialogs", () => {
  const wrong = [];
  for (const path of components(ROOT)) {
    const source = readFileSync(path, "utf8");
    if (!/<Dialog\b/.test(source)) continue;
    for (const b of foot_buttons(source))
      if (!/variant(="|: ')(solid|outline)/.test(b))
        wrong.push(`${relative(ROOT, path)}: ${b.replace(/\s+/g, " ").trim()}`);
  }
  assert.deepEqual(wrong, []);
});
