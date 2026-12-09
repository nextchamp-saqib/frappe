// node --test frappe/analytics/page/insights/mockups/round10/run10.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";

import { linked_of, tick_state, to_make, toggle, tree_nodes } from "./run10.js";
import { ERP } from "./sample10.js";

const find = (nodes, key) => {
  for (const n of nodes) {
    if (n.key === key) return n;
    const got = find(n.children || [], key);
    if (got) return got;
  }
  return null;
};

test("the tree is by module, its DocTypes A to Z, child tables under their DocType", () => {
  const nodes = tree_nodes(ERP);
  assert.deepEqual(
    nodes.map((n) => n.label),
    ["Accounts", "HR", "Selling", "Setup", "Stock"]
  );
  const selling = nodes.find((n) => n.label === "Selling");
  assert.deepEqual(
    selling.children.map((d) => d.label),
    ["Customer", "Customer Group", "Quotation", "Sales Order", "Territory"]
  );
  assert.deepEqual(
    find(nodes, "d:Sales Order").children.map((c) => c.label),
    ["Sales Order Item", "Payment Schedule"]
  );
  // made with their parent: never listed
  assert.equal(
    find(tree_nodes(ERP, { children: "with" }), "d:Sales Order").children
      .length,
    0
  );
});

test("a module's tick takes its DocTypes and the child tables listed under them", () => {
  const nodes = tree_nodes(ERP);
  const stock = find(nodes, "m:Stock");
  const picked = toggle(new Set(), stock);
  assert.equal(tick_state(stock, picked), "all");
  assert.deepEqual(to_make(ERP, picked), [
    "Item",
    "Item Barcode",
    "Item Group",
    "Warehouse",
    "Delivery Note",
    "Delivery Note Item",
  ]);
  // one child table off: the module is part picked
  const off = toggle(picked, find(nodes, "c:Item:Item Barcode"));
  assert.equal(tick_state(stock, off), "some");
  // ticked again, all of it
  assert.equal(tick_state(stock, toggle(off, stock)), "all");
});

test("under a search a module's tick takes only what shows", () => {
  const nodes = tree_nodes(ERP, { search: "invoice" });
  const accounts = find(nodes, "m:Accounts");
  assert.deepEqual(
    accounts.children.map((d) => d.label),
    ["Sales Invoice"]
  );
  const picked = toggle(new Set(), accounts);
  assert.ok(!picked.has("d:Payment Entry"));
});

test("a child table ticked takes its parent; a DocType ticked off takes its child tables", () => {
  const nodes = tree_nodes(ERP);
  const picked = toggle(
    new Set(),
    find(nodes, "c:Sales Invoice:Sales Invoice Item")
  );
  assert.ok(picked.has("d:Sales Invoice"));
  const off = toggle(picked, find(nodes, "d:Sales Invoice"));
  assert.equal(off.size, 0);
});

test("linked DocTypes: what the picks link to, not picked or made; they come along when asked", () => {
  const picked = new Set(["d:Sales Invoice", "d:Customer"]);
  assert.deepEqual(linked_of(ERP, picked, new Set(["Company"])), [
    "Customer Group",
    "Territory",
    "Cost Center",
  ]);
  const made = to_make(ERP, picked, {
    children: "with",
    linked: ["Customer Group"],
  });
  assert.deepEqual(made, [
    "Customer",
    "Sales Invoice",
    "Sales Invoice Item",
    "Sales Taxes and Charges",
    "Customer Group",
  ]);
});
