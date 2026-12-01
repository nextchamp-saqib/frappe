// node --test frappe/analytics/page/insights/vue_names.test.mjs
// A name a component's script uses and never defines throws only when that line runs: Vite builds
// it and the repository's ESLint does not read .vue files. `missed` in a dashboard card's subtitle
// blanked every card under Show by (critic 6 #1). Each component is compiled as Vite compiles it,
// and TypeScript's checker names every name that is not defined.

import assert from "node:assert/strict";
import { readdirSync, readFileSync, statSync } from "node:fs";
import { createRequire } from "node:module";
import { join, relative } from "node:path";
import { test } from "node:test";

const ROOT = new URL(".", import.meta.url).pathname;
const require = createRequire(
  join(ROOT, "../../../../island-toolchain/package.json")
);
const { parse, compileScript } = require("@vue/compiler-sfc");
const ts = require("typescript");

const SKIP = new Set(["node_modules", "__pycache__"]);
// the host page's globals (Desk's), as the repository's .eslintrc names them
const GLOBALS = `
declare function __(s: string, a?: any[], c?: string): string;
declare const frappe: any;
`;
const UNDEFINED = new Set([2304, 2552]); // Cannot find name 'x' (… Did you mean 'y'?)

function* components(dir) {
  for (const name of readdirSync(dir)) {
    if (SKIP.has(name)) continue;
    const path = join(dir, name);
    if (statSync(path).isDirectory()) yield* components(path);
    else if (name.endsWith(".vue")) yield path;
  }
}

/** Each component's script as Vite builds it, by a name TypeScript reads as plain JavaScript. */
function compiled(paths) {
  const files = new Map();
  for (const path of paths) {
    const { descriptor } = parse(readFileSync(path, "utf8"), {
      filename: path,
    });
    if (!descriptor.script && !descriptor.scriptSetup) continue;
    const out = compileScript(descriptor, {
      id: relative(ROOT, path),
      inlineTemplate: true,
    });
    files.set(`/c/${relative(ROOT, path)}.js`, out.content);
  }
  files.set("/c/globals.d.ts", GLOBALS);
  return files;
}

function undefined_names(files) {
  const options = {
    allowJs: true,
    checkJs: true,
    noEmit: true,
    noResolve: true,
    target: ts.ScriptTarget.ES2022,
    module: ts.ModuleKind.ESNext,
    lib: ["lib.es2022.d.ts", "lib.dom.d.ts"],
    types: [],
  };
  const host = ts.createCompilerHost(options);
  const read = host.getSourceFile.bind(host);
  host.getSourceFile = (name, version) =>
    files.has(name)
      ? ts.createSourceFile(name, files.get(name), version, true)
      : read(name, version);
  host.fileExists = (name) => files.has(name) || ts.sys.fileExists(name);
  host.readFile = (name) => files.get(name) ?? ts.sys.readFile(name);
  const program = ts.createProgram([...files.keys()], options, host);
  return [...files.keys()].flatMap((name) =>
    program
      .getSemanticDiagnostics(program.getSourceFile(name))
      .filter((d) => UNDEFINED.has(d.code))
      .map((d) => {
        const { line } = d.file.getLineAndCharacterOfPosition(d.start);
        const text = ts.flattenDiagnosticMessageText(d.messageText, " ");
        return `${name.slice(3, -3)} (compiled line ${line + 1}): ${text}`;
      })
  );
}

test("every name a component's script uses is defined", () => {
  const files = compiled([...components(ROOT)]);
  assert.ok(files.size > 50, `read ${files.size} components`);
  assert.deepEqual(undefined_names(files), []);
});

test("the check names a name that is not defined", () => {
  const source = `<script setup>
import { computed } from "vue";
const notes = computed(() => []);
const text = computed(() => (missed.has("(interval)") ? "" : "by week"));
</script>
<template><p>{{ text }}</p></template>`;
  const { descriptor } = parse(source, { filename: "probe.vue" });
  const files = new Map([
    [
      "/c/probe.vue.js",
      compileScript(descriptor, { id: "probe", inlineTemplate: true }).content,
    ],
    ["/c/globals.d.ts", GLOBALS],
  ]);
  const found = undefined_names(files);
  assert.equal(found.length, 1);
  assert.match(found[0], /Cannot find name 'missed'/);
});
