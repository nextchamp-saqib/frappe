// node --test frappe/analytics/page/insights/dashboard/filter_pick.test.mjs
import assert from "node:assert/strict";
import test from "node:test";

import {
  ANY,
  NOT,
  address_values,
  applies_after_save,
  filter_reaches,
  is_own_address,
  picked,
  record_groups,
  rows_only_words,
  same_value,
  set_address_values,
  tree_rows,
  value_of,
  value_words,
  values_of,
} from "./filter_pick.js";
import { BETWEEN } from "./periods.js";

test("a reader's pick is the bar's value, and Any clears it (ticket 111, fault 1)", () => {
  assert.deepEqual(picked({ item: { key: "Jaipur Timber Works" }, path: [] }), {
    value: "Jaipur Timber Works",
  });
  assert.deepEqual(picked({ item: { key: ANY }, path: [] }), { value: null });
});

test("two days picked are one value; the Between row alone sets nothing", () => {
  assert.deepEqual(
    picked({ item: null, value: { between: ["2026-01-01", "2026-03-31"] } }),
    { value: "2026-01-01..2026-03-31" }
  );
  assert.equal(picked({ item: { key: BETWEEN } }), null);
  assert.equal(picked({}), null);
});

test("in Edit, the Value step sets the value too", () => {
  const path = [{ key: "value" }];
  assert.deepEqual(picked({ item: { key: "North India" }, path }), {
    value: "North India",
  });
});

test("Where it applies: a card's field, or Not filtered", () => {
  const path = [{ key: "where" }, { key: "chart-1" }, {}];
  assert.deepEqual(
    picked({
      item: {
        key: "Sales Invoice|customer",
        doctype: "Sales Invoice",
        field: "customer",
      },
      path,
    }),
    { where: "chart-1", on: true, field: ["Sales Invoice", "customer"] }
  );
  assert.deepEqual(picked({ item: { key: "__field" }, path }), {
    where: "chart-1",
    on: true,
    field: null,
  });
  assert.deepEqual(picked({ item: { key: NOT }, path }), {
    where: "chart-1",
    on: false,
    field: null,
  });
});

test("a checklist's Apply: one value reads as one, several as a list, none as Any (ticket 117)", () => {
  assert.deepEqual(
    picked({ item: undefined, value: ["North India"], path: [] }),
    {
      value: "North India",
    }
  );
  assert.deepEqual(
    picked({
      item: { key: "value" },
      value: ["North India", "West India"],
      path: [{ key: "value" }],
    }),
    { value: ["North India", "West India"] }
  );
  assert.deepEqual(picked({ value: [], path: [] }), { value: null });
});

test("a value as a list and back", () => {
  assert.deepEqual(values_of(null), []);
  assert.deepEqual(values_of(""), []);
  assert.deepEqual(values_of("North India"), ["North India"]);
  assert.deepEqual(values_of(["a", "b"]), ["a", "b"]);
  assert.equal(value_of([]), null);
  assert.equal(value_of(["a", "a"]), "a");
  assert.deepEqual(value_of(["a", "", "b"]), ["a", "b"]);
});

test("several values in words: the first two, then +N", () => {
  assert.equal(value_words("North India"), "North India");
  assert.equal(
    value_words(["North India", "West India"]),
    "North India, West India"
  );
  assert.equal(value_words(["a", "b", "c", "d"]), "a, b +2");
  assert.equal(value_words(null), "");
});

test("the address holds several values and reopens them; a default of several too", () => {
  const filters = [
    { fieldname: "territory", default: ["North India", "South India"] },
    { fieldname: "company", default: "Kaveri Traders" },
    { fieldname: "customer" },
  ];
  const values = {
    territory: ["North India", "West India"],
    customer: "Jaipur Timber Works",
  };
  const params = set_address_values(new URLSearchParams(), filters, values);
  assert.equal(
    params.toString(),
    "territory=North+India&territory=West+India&company=&customer=Jaipur+Timber+Works"
  );
  assert.deepEqual(address_values(params, filters), values);
  // nothing in the address: the saved defaults, several as several
  assert.deepEqual(address_values(new URLSearchParams(), filters), {
    territory: ["North India", "South India"],
    company: "Kaveri Traders",
  });
  // an address of one value made before reads as it did
  assert.deepEqual(
    address_values(
      new URLSearchParams("customer=Jaipur+Timber+Works"),
      filters
    ),
    {
      territory: ["North India", "South India"],
      company: "Kaveri Traders",
      customer: "Jaipur Timber Works",
    }
  );
});

test("a value is the same as itself whether it was set or saved", () => {
  assert.ok(same_value(["a", "b"], ["a", "b"]));
  assert.ok(same_value("a", ["a"]));
  assert.ok(same_value(null, ""));
  assert.ok(!same_value(["a", "b"], ["b", "a"]));
  assert.ok(!same_value("a", ["a", "b"]));
});

test("Where it applies before the first Save: a card not saved yet is named by its key", () => {
  assert.ok(filter_reaches({}, "new-1", true));
  // unticked while on screen: it stays out
  const f = { applies_to: ["Net Sales"], _seen: ["new-1"] };
  assert.ok(filter_reaches(f, "Net Sales"));
  assert.ok(!filter_reaches(f, "new-1", true));
  // added after the cards were named: it joins, as Save adds it
  assert.ok(filter_reaches(f, "new-2", true));
  // a saved chart not named stays out
  assert.ok(!filter_reaches(f, "Payments Received"));
});

test("Save names in a filter each card added in Edit that it reaches, a saved chart too (ticket 122)", () => {
  const charts = new Set(["Net Sales", "Orders", "Payments", "new-a1"]);
  const f = { applies_to: ["Net Sales"], _seen: ["Payments"] };
  // a saved chart added in Edit (Orders) joins; one unticked before Save (Payments) stays out;
  // a new card's key becomes the chart Save made of it
  assert.deepEqual(
    applies_after_save(f, {
      fresh: ["Orders", "Payments", "new-1"],
      parts_of: { "new-1": ["new-a1"] },
      charts,
    }),
    ["Net Sales", "Orders", "new-a1"]
  );
  // a chart renamed by Save keeps its place; a chart gone from the dashboard is dropped
  assert.deepEqual(
    applies_after_save(
      { applies_to: ["Old", "Gone"] },
      { renamed: { Old: "Orders" }, charts }
    ),
    ["Orders"]
  );
});

test("a dashboard writes its filters only on its own address (ticket 122, item 7)", () => {
  assert.ok(
    is_own_address(
      "/desk/insights/dashboards/Sales%20Overview",
      "Sales Overview"
    )
  );
  assert.ok(
    is_own_address(
      "/desk/insights/dashboards/Sales Overview/",
      "Sales Overview"
    )
  );
  // Back with Discard: the browser is on the list already
  assert.ok(!is_own_address("/desk/insights/dashboards", "Sales Overview"));
  assert.ok(
    !is_own_address(
      "/desk/insights/dashboards/Sales%20Overview%202",
      "Sales Overview"
    )
  );
  assert.ok(
    !is_own_address("/desk/insights/dashboards/%E0%A4%A", "Sales Overview")
  );
});

test("a tree's values read as the tree: groups above their children, A to Z, indented", () => {
  const nodes = [
    { name: "United States", parent: "All Territories" },
    { name: "West India", parent: "India" },
    { name: "South India", parent: "India" },
    { name: "North India", parent: "India" },
    { name: "Rest Of The World", parent: "All Territories" },
    { name: "India", parent: "All Territories", is_group: 1 },
    { name: "All Territories", parent: "", is_group: 1 },
  ];
  const rows = tree_rows(nodes);
  assert.deepEqual(
    rows.map((r) => [r.label, r.depth]),
    [
      ["All Territories", 0],
      ["India", 1],
      ["North India", 2],
      ["South India", 2],
      ["West India", 2],
      ["Rest Of The World", 1],
      ["United States", 1],
    ]
  );
  // picking a group takes in what is under it, and the row says so
  assert.equal(rows[1].hint, "and all under it");
  assert.equal(rows[2].hint, undefined);
});

test("+ Filter: most cards first, then A to Z; setup records only by a search (critic 5 #16)", () => {
  const records = [
    { doctype: "Letter Head", charts: 3, setup: true },
    { doctype: "Territory", charts: 3 },
    { doctype: "Auto Repeat", charts: 3, setup: true },
    { doctype: "Warehouse", charts: 1 },
    { doctype: "Cost Center", charts: 3 },
    { doctype: "Customer Group", charts: 2 },
  ];
  const row = (r) => r.doctype;
  const out = record_groups(records, 3, row);
  assert.deepEqual(out.groups, [
    { label: "Records on every card", items: ["Cost Center", "Territory"] },
    { label: "Records on some cards", items: ["Customer Group", "Warehouse"] },
  ]);
  assert.deepEqual(out.search_only, ["Auto Repeat", "Letter Head"]);
  // one kind only: one heading
  assert.deepEqual(record_groups(records.slice(0, 3), 3, row).groups, [
    { label: "Records", items: ["Territory"] },
  ]);
  // nothing but setup: no empty heading
  assert.deepEqual(record_groups([records[0]], 3, row).groups, []);
});

test("critic 6 #26: + Filter's options Desk keeps for itself (Series, Is Opening Entry) only by a search", () => {
  const records = [{ doctype: "Territory", charts: 2 }];
  const options = [
    { fieldname: "naming_series", label: "Series", setup: true },
    { fieldname: "order_type", label: "Order Type" },
    { fieldname: "is_opening", label: "Is Opening Entry", setup: true },
  ];
  const out = record_groups(
    records,
    2,
    (r) => r.doctype,
    undefined,
    options,
    (f) => ({
      key: f.fieldname,
    })
  );
  assert.deepEqual(out.groups, [
    { label: "Records", items: ["Territory"] },
    { label: "Options", items: [{ key: "order_type" }] },
  ]);
  assert.deepEqual(out.search_only, [
    { key: "naming_series", group: "Other fields" },
    { key: "is_opening", group: "Other fields" },
  ]);
  // a Dataset's columns under its name (ticket 219)
  const fmt = (t, a = []) => t.replace(/\{(\d)\}/g, (_, k) => a[k]);
  const of_ws = record_groups(
    [],
    1,
    (r) => r,
    fmt,
    [
      { fieldname: "first_paid", dataset: true, datasets: ["Workspaces"] },
      ...options,
    ],
    (f) => f.fieldname
  );
  assert.deepEqual(of_ws.groups, [
    { label: "Columns of Workspaces", items: ["first_paid"] },
    { label: "Options", items: ["order_type"] },
  ]);
  // none of the cards' own: no Options heading
  assert.deepEqual(record_groups(records, 2, (r) => r.doctype).groups, [
    { label: "Records", items: ["Territory"] },
  ]);
});

// critic 7 #20: "item" said 'No field named "item"'; Item is on the rows of an invoice
test("a record only the cards' rows link to says where it is and what to filter instead", () => {
  const rows = [
    { record: "Item", table: "Sales Invoice Item", parent: "Sales Invoice" },
    {
      record: "Warehouse",
      table: "Sales Invoice Item",
      parent: "Sales Invoice",
    },
    {
      record: "Item Group",
      table: "Sales Invoice Item",
      parent: "Sales Invoice",
    },
  ];
  const item =
    "Item is on the rows of Sales Invoice: filter a card on Sales Invoice Item";
  assert.equal(rows_only_words("item", rows), item);
  assert.equal(rows_only_words(" Item ", rows), item);
  assert.equal(
    rows_only_words("group", rows),
    "Item Group is on the rows of Sales Invoice: filter a card on Sales Invoice Item"
  );
  assert.equal(rows_only_words("ware", rows).split(" ")[0], "Warehouse");
  assert.equal(rows_only_words("customer", rows), null);
  assert.equal(rows_only_words("", rows), null);
  assert.equal(rows_only_words("item", []), null);
});
