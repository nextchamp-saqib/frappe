// node --test frappe/analytics/page/insights/mockups/round9/run9.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";

import {
  datasets_of,
  group_state,
  linked_of,
  rows_of,
  tick_group,
  with_linked,
} from "./run9.js";
import { ERP, TOPICS } from "./sample9.js";

test("by module: each module, then its DocTypes, and a picked one's child tables", () => {
  const rows = rows_of(ERP, { picked: new Set(["Quotation"]) });
  const selling = rows.slice(0, 4).map((r) => [r.kind, r.name]);
  assert.deepEqual(selling, [
    ["group", "Selling"],
    ["doctype", "Customer"],
    ["doctype", "Quotation"],
    ["child", "Quotation Item"],
  ]);
});

test("child tables on demand wait for their parent's + n; never listed, they come with it", () => {
  const waiting = rows_of(ERP, { children: "demand" });
  assert.equal(waiting.find((r) => r.name === "Sales Order").more, 2);
  assert.ok(!waiting.some((r) => r.kind === "child"));
  const open = rows_of(ERP, {
    children: "demand",
    opened: new Set(["Sales Order"]),
  });
  assert.deepEqual(
    open.filter((r) => r.kind === "child").map((r) => r.name),
    ["Sales Order Item", "Payment Schedule"]
  );
  const picked = new Set(["Sales Order"]);
  assert.deepEqual(datasets_of(ERP, picked, { children: "never" }), [
    "Sales Order (ERP)",
    "Sales Order Item (ERP)",
    "Payment Schedule (ERP)",
  ]);
  assert.deepEqual(datasets_of(ERP, picked), ["Sales Order (ERP)"]);
});

test("a module's tick takes its DocTypes, and with items their child tables", () => {
  const rows = rows_of(ERP);
  assert.ok(!rows.some((r) => r.kind === "child"));
  const own = tick_group(rows, "Stock", new Set(), true);
  assert.equal(group_state(rows, "Stock", own), "all");
  assert.equal(datasets_of(ERP, own).length, 4);
  const items = tick_group(rows, "Stock", new Set(), true, {
    items: true,
    doctypes: ERP,
  });
  assert.deepEqual(datasets_of(ERP, items), [
    "Item (ERP)",
    "Item Barcode (ERP)",
    "Item Group (ERP)",
    "Warehouse (ERP)",
    "Delivery Note (ERP)",
    "Delivery Note Item (ERP)",
  ]);
  assert.equal(group_state(rows, "Stock", new Set(["Item"])), "some");
});

test("by topic: one DocType can sit under two topics, and a search keeps what matches, its child tables too", () => {
  const rows = rows_of(ERP, { by: "topic", topics: TOPICS });
  assert.equal(rows.filter((r) => r.id === "Sales Invoice").length, 2);
  const found = rows_of(ERP, { by: "topic", topics: TOPICS, search: "item" });
  assert.deepEqual(
    found.filter((r) => r.kind === "group").map((r) => r.name),
    ["Sales", "Money in", "Stock"]
  );
});

test("the records a pick links to, and taking them along", () => {
  const picked = new Set(["Sales Invoice"]);
  assert.deepEqual(linked_of(ERP, picked), [
    "Company",
    "Cost Center",
    "Customer",
  ]);
  assert.deepEqual([...with_linked(ERP, picked)].sort(), [
    "Company",
    "Cost Center",
    "Customer",
    "Sales Invoice",
  ]);
});
