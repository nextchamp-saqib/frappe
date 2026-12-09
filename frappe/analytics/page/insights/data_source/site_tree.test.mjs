import { test } from "node:test";
import assert from "node:assert/strict";

import {
  along_of,
  broken_words,
  cannot_connect_words,
  change_words,
  made_keys,
  make_label,
  opened_by,
  page_state,
  picks_of,
  rows_by_dataset,
  tick_state,
  toggle,
  tree_nodes,
} from "./site_tree.js";

const DOCTYPES = [
  {
    name: "Customer",
    module: "Selling",
    app: "erpnext",
    rows: 86,
    links: ["Customer Group", "Territory", "User"],
    children: [{ name: "Sales Team", rows: 0 }],
  },
  {
    name: "Customer Group",
    module: "Setup",
    app: "erpnext",
    rows: 5,
    links: [],
    children: [],
  },
  {
    name: "Territory",
    module: "Setup",
    app: "erpnext",
    rows: 9,
    links: [],
    children: [],
  },
  {
    name: "Sales Invoice",
    module: "Accounts",
    app: "erpnext",
    rows: 1688,
    links: ["Customer", "Currency", "User"],
    children: [
      { name: "Sales Invoice Item", rows: 4000 },
      { name: "Sales Taxes and Charges", rows: 900 },
    ],
  },
  {
    name: "Currency",
    module: "Geo",
    app: "frappe",
    rows: 180,
    links: [],
    children: [],
  },
  {
    name: "User",
    module: "Core",
    app: "frappe",
    rows: 12,
    links: [],
    children: [],
  },
  // a module name two apps share
  {
    name: "Web Page",
    module: "Website",
    app: "frappe",
    rows: 3,
    links: [],
    children: [],
  },
  {
    name: "Item Page",
    module: "Website",
    app: "erpnext",
    rows: 1,
    links: [],
    children: [],
  },
];

test("the page's state follows the source", () => {
  assert.equal(page_state(null, { is_new: true }), "new");
  assert.equal(
    page_state({ frappe_site: true, last_error: "refused" }),
    "failed"
  );
  assert.equal(
    page_state({ frappe_site: true, datasets: ["A"] }, { editing: true }),
    "failed"
  );
  assert.equal(page_state({ frappe_site: true, datasets: [] }), "pick");
  assert.equal(
    page_state({ frappe_site: true, datasets: ["A"], sync_changes: {} }),
    "made"
  );
  assert.equal(
    page_state({
      frappe_site: true,
      datasets: ["A"],
      sync_changes: { A: { gone: ["X"] } },
    }),
    "changed"
  );
  assert.equal(
    page_state({ frappe_site: true, datasets: ["A"], broken: [{}] }),
    "changed"
  );
  assert.equal(page_state({ frappe_site: false, datasets: ["A"] }), "saved");
});

test("modules A to Z, their DocTypes A to Z, child tables under their DocType", () => {
  const nodes = tree_nodes(DOCTYPES);
  assert.deepEqual(
    nodes.map((m) => m.label),
    ["Accounts", "Core", "Geo", "Selling", "Setup", "Website", "Website"]
  );
  // a module two apps share says its app
  assert.deepEqual(
    nodes.filter((m) => m.label === "Website").map((m) => m.app),
    ["erpnext", "frappe"]
  );
  assert.equal(nodes[0].app, "");
  const invoice = nodes[0].children[0];
  assert.deepEqual(
    invoice.children.map((c) => c.key),
    [
      "c:Sales Invoice:Sales Invoice Item",
      "c:Sales Invoice:Sales Taxes and Charges",
    ]
  );
});

test("a search keeps what holds it, and opens a DocType for its child table", () => {
  const nodes = tree_nodes(DOCTYPES, { search: "item" });
  assert.deepEqual(
    nodes.flatMap((m) => m.children.map((d) => d.name)),
    ["Sales Invoice", "Item Page"]
  );
  assert.deepEqual(opened_by(nodes, "item"), ["d:Sales Invoice"]);
  // a module's name keeps it whole
  assert.deepEqual(
    tree_nodes(DOCTYPES, { search: "setup" }).flatMap((m) =>
      m.children.map((d) => d.name)
    ),
    ["Customer Group", "Territory"]
  );
  assert.deepEqual(tree_nodes(DOCTYPES, { search: "nothing like it" }), []);
});

test("a module's tick takes its DocTypes and their child tables; what is made stays", () => {
  const made = made_keys([{ ...DOCTYPES[3], dataset: "Sales Invoice (ERP)" }]);
  const accounts = tree_nodes(DOCTYPES)[0];
  let picked = toggle(new Set(), accounts, made);
  assert.deepEqual([...picked].sort(), [
    "c:Sales Invoice:Sales Invoice Item",
    "c:Sales Invoice:Sales Taxes and Charges",
  ]);
  assert.equal(tick_state(accounts, new Set([...picked, ...made])), "all");
  picked = toggle(picked, accounts, made);
  assert.deepEqual([...picked], []);

  const selling = tree_nodes(DOCTYPES).find((m) => m.label === "Selling");
  picked = toggle(new Set(), selling);
  assert.deepEqual([...picked].sort(), ["c:Customer:Sales Team", "d:Customer"]);
  // a DocType ticked off takes its child tables
  picked = toggle(picked, selling.children[0]);
  assert.deepEqual([...picked], []);
  // a child table ticked on takes its parent
  picked = toggle(new Set(), selling.children[0].children[0]);
  assert.deepEqual([...picked].sort(), ["c:Customer:Sales Team", "d:Customer"]);
  assert.equal(tick_state(selling, new Set(["d:Customer"])), "some");
});

test("linked DocTypes come along, without the framework's setup ones", () => {
  const along = along_of(DOCTYPES, new Set(["d:Sales Invoice", "d:Customer"]));
  assert.deepEqual(along, ["Currency", "Customer Group", "Territory"]);
  // one made already does not come again
  const made = DOCTYPES.map((d) =>
    d.name === "Territory" ? { ...d, dataset: "Territory (ERP)" } : d
  );
  assert.deepEqual(along_of(made, new Set(["d:Customer"])), ["Customer Group"]);
  // where the site says which Links its list filters by, only those come along
  const filtered = DOCTYPES.map((d) =>
    d.name === "Sales Invoice" ? { ...d, filter_links: ["Customer"] } : d
  );
  assert.deepEqual(along_of(filtered, new Set(["d:Sales Invoice"])), [
    "Customer",
  ]);
});

test("Make sends the picked, their child tables under their parent, and what comes along", () => {
  const picked = new Set([
    "d:Sales Invoice",
    "c:Sales Invoice:Sales Invoice Item",
  ]);
  assert.deepEqual(picks_of(DOCTYPES, picked, ["Customer"]), [
    { doctype: "Sales Invoice" },
    { doctype: "Sales Invoice Item", parent: "Sales Invoice" },
    { doctype: "Customer" },
  ]);
  assert.equal(make_label(0), "Make Datasets");
  assert.equal(make_label(1), "Make Dataset");
  assert.equal(make_label(3), "Make 3 Datasets");
});

test("what a sync changed and what it broke, in words", () => {
  assert.equal(
    change_words({
      gone: ["Customer Type"],
      added: ["Tier"],
      renamed: [["Posting Date", "Invoice Date"]],
    }),
    "Customer Type gone · Tier new · Posting Date → Invoice Date"
  );
  assert.equal(change_words(undefined), "");
  assert.equal(
    broken_words([
      { chart: "a", title: "Customers by Type", field: "Customer Type" },
    ]),
    "Customer Type is gone; Customers by Type reads it."
  );
  assert.equal(
    broken_words([
      { chart: "a", title: "Customers by Type", field: "Customer Type" },
      { chart: "b", title: "Mix", field: "Customer Type" },
    ]),
    "Customer Type is gone; Customers by Type and 1 more read it."
  );
  const rows = rows_by_dataset([
    {
      ...DOCTYPES[3],
      dataset: "Sales Invoice (ERP)",
      children: [
        { name: "Sales Invoice Item", rows: 4000, dataset: "Items (ERP)" },
      ],
    },
  ]);
  assert.equal(rows.get("Sales Invoice (ERP)"), 1688);
  assert.equal(rows.get("Items (ERP)"), 4000);
});

test("a failed connection says since when, and keeps the database's words for a hover", () => {
  const error =
    'it refused the login of reader (the database said: (1045, "Access denied for user"))';
  assert.deepEqual(
    cannot_connect_words("2026-12-09 15:42:10", error, "2026-12-09"),
    {
      title: "Since 15:42 it refused the login of reader",
      detail: 'the database said: (1045, "Access denied for user")',
    }
  );
  assert.equal(
    cannot_connect_words("2026-12-08 09:05:00", "no route", "2026-12-09").title,
    "Since 2026-12-08 09:05 no route"
  );
  // a refused password says so, as the form marks the field
  assert.equal(
    cannot_connect_words(
      "2026-12-09 15:42:10",
      error,
      "2026-12-09",
      undefined,
      "password"
    ).title,
    "Since 15:42 the site refuses the password"
  );
});
