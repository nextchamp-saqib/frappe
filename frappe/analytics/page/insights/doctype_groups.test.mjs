import { test } from "node:test";
import assert from "node:assert/strict";

import { doctype_groups } from "./doctype_groups.js";

test("the DocTypes a person uses come first, the framework's own do not", () => {
  const groups = doctype_groups([
    { name: "Metric", module: "Analytics", visits: 40 },
    { name: "Sales Invoice", module: "Accounts", visits: 9 },
    { name: "Address", module: "Contacts", visits: 0 },
    { name: "Customer", module: "Selling", visits: 0 },
  ]);
  assert.deepEqual(
    groups.map((g) => [g.label, g.items.map((i) => i.key)]),
    [
      ["Often used DocTypes", ["Sales Invoice"]],
      ["Every DocType", ["Address", "Customer", "Metric"]],
    ]
  );
});
