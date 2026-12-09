import { test } from "node:test";
import assert from "node:assert/strict";

import {
  key_of,
  list_rows,
  module_keys,
  module_state,
  offered_links,
  picks_of,
} from "./site_doctypes.js";

const DOCTYPES = [
  {
    name: "Customer",
    module: "Selling",
    app: "erpnext",
    rows: 86,
    links: ["Customer Group", "Territory"],
    children: [],
  },
  {
    name: "Sales Invoice",
    module: "Accounts",
    app: "erpnext",
    rows: 1688,
    links: ["Customer", "Company", "User", "Currency"],
    children: [{ name: "Sales Invoice Item", label: "Items", rows: 4000 }],
  },
  {
    name: "Company",
    module: "Setup",
    app: "erpnext",
    rows: 2,
    dataset: "Company (ERP)",
    links: [],
    children: [],
  },
  {
    name: "User",
    module: "Core",
    app: "frappe",
    rows: 9,
    links: [],
    children: [],
  },
  {
    name: "Currency",
    module: "Geo",
    app: "frappe",
    rows: 3,
    links: [],
    children: [],
  },
  {
    name: "Customer Group",
    module: "Selling",
    app: "erpnext",
    rows: 4,
    links: [],
    children: [],
  },
];

test("rows: a heading per module, child tables only under a ticked or made DocType", () => {
  let rows = list_rows(DOCTYPES);
  assert.deepEqual(
    rows.map((r) => [r.kind, r.name || r.module]),
    [
      ["module", "Selling"],
      ["doctype", "Customer"],
      ["module", "Accounts"],
      ["doctype", "Sales Invoice"],
      ["module", "Setup"],
      ["doctype", "Company"],
      ["module", "Core"],
      ["doctype", "User"],
      ["module", "Geo"],
      ["doctype", "Currency"],
      ["module", "Selling"],
      ["doctype", "Customer Group"],
    ]
  );
  rows = list_rows(DOCTYPES, { picked: new Set([key_of("Sales Invoice")]) });
  const child = rows.find((r) => r.kind === "child");
  assert.equal(child.name, "Sales Invoice Item");
  assert.equal(child.parent, "Sales Invoice");
});

test("a search keeps matching DocTypes and a module named by it", () => {
  assert.deepEqual(
    list_rows(DOCTYPES, { search: "invoice" }).map((r) => r.name || r.module),
    ["Accounts", "Sales Invoice"]
  );
  assert.deepEqual(
    list_rows(DOCTYPES, { search: "setup" }).map((r) => r.name || r.module),
    ["Setup", "Company"]
  );
});

test("a module's tick picks its DocTypes that have no Dataset", () => {
  assert.deepEqual(module_keys(DOCTYPES, "Selling", "erpnext"), [
    "Customer",
    "Customer Group",
  ]);
  assert.equal(module_state(DOCTYPES, "Setup", "erpnext", new Set()), "made");
  assert.equal(
    module_state(DOCTYPES, "Selling", "erpnext", new Set(["Customer"])),
    "some"
  );
  assert.equal(
    module_state(
      DOCTYPES,
      "Selling",
      "erpnext",
      new Set(["Customer", "Customer Group"])
    ),
    "all"
  );
  // a search: the tick picks only the DocTypes it shows
  assert.deepEqual(module_keys(DOCTYPES, "Selling", "erpnext", "group"), [
    "Customer Group",
  ]);
  assert.equal(
    module_state(
      DOCTYPES,
      "Selling",
      "erpnext",
      new Set(["Customer Group"]),
      "group"
    ),
    "all"
  );
});

test("picks: a child goes with a picked or made parent; the links of the picked are offered", () => {
  const picked = new Set([
    key_of("Sales Invoice"),
    key_of("Sales Invoice Item", "Sales Invoice"),
  ]);
  assert.deepEqual(picks_of(DOCTYPES, picked), [
    { doctype: "Sales Invoice" },
    { doctype: "Sales Invoice Item", parent: "Sales Invoice" },
  ]);
  // a child left ticked under a parent unticked is not sent
  assert.deepEqual(
    picks_of(
      DOCTYPES,
      new Set([key_of("Sales Invoice Item", "Sales Invoice")])
    ),
    []
  );
  // Company has a Dataset and User is the framework's setup: not offered; Customer and Currency are
  assert.deepEqual(offered_links(DOCTYPES, picked), ["Currency", "Customer"]);
});
