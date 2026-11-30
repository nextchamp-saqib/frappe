import { test } from "node:test";
import assert from "node:assert/strict";

import { doctype_groups, often_doctypes } from "./doctype_groups.js";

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

test("one rule for every list of DocTypes: home's, in its order, when it is given", () => {
  const doctypes = [
    { name: "Metric", module: "Analytics", visits: 40 },
    { name: "Sales Invoice", module: "Accounts", visits: 9 },
    { name: "Quotation", module: "Selling", visits: 0 },
    { name: "Customer", module: "Selling", visits: 0 },
  ];
  const groups = doctype_groups(doctypes, {
    often: ["Quotation", "Sales Invoice", "Gone"],
  });
  assert.deepEqual(
    groups[0].items.map((i) => i.key),
    ["Quotation", "Sales Invoice"]
  );
  assert.deepEqual(
    often_doctypes(doctypes).map((d) => d.name),
    ["Sales Invoice"]
  );
});
