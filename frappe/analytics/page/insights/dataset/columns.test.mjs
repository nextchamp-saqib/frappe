import { test } from "node:test";
import assert from "node:assert/strict";

import {
  column_problem,
  doctype_level,
  merge_columns,
  limiting_doctypes,
  readers_line,
  stored_columns,
  type_level,
  type_tag,
  type_words,
} from "./columns.js";
import { refusal } from "./refusals.js";

test("a run keeps what was said of a column it still gives, and types a new one as guessed", () => {
  const declared = [
    {
      fieldname: "owner",
      label: "Changed By",
      fieldtype: "Link",
      options: "User",
    },
    { fieldname: "gone", label: "Gone", fieldtype: "Int", options: null },
  ];
  const found = [
    { fieldname: "owner", label: "Owner", fieldtype: "Data", names_of: "User" },
    { fieldname: "total", label: "Total", fieldtype: "Float" },
  ];
  const out = merge_columns(declared, found);
  assert.deepEqual(
    out.map((c) => [c.fieldname, c.label, c.fieldtype, c.options]),
    [
      ["owner", "Changed By", "Link", "User"],
      ["total", "Total", "Float", null],
    ]
  );
  // the hint rides along, and is never stored
  assert.equal(out[0].names_of, "User");
  assert.equal("names_of" in stored_columns(out)[0], false);
});

test("the type picker offers the guessed Link first, and only where the type differs", () => {
  const lists = {
    doctypes: () => ({}),
    currencies: () => ({}),
    label_editor: () => ({}),
  };
  const c = {
    fieldname: "owner",
    label: "Owner",
    fieldtype: "Data",
    names_of: "User",
  };
  const groups = type_level(c, [c], lists).groups;
  assert.equal(groups[1].items[0].label, "Link to User");
  const linked = { ...c, fieldtype: "Link", options: "User" };
  assert.equal(
    type_level(linked, [linked], lists).groups.some((g) =>
      g.items[0].key.startsWith("Suggest")
    ),
    false
  );
});

test("a Link names a DocType and a Currency its currency before a save", () => {
  const amount = { fieldname: "amount", fieldtype: "Currency", options: null };
  const code = { fieldname: "currency", fieldtype: "Data" };
  assert.match(
    column_problem({ fieldname: "x", fieldtype: "Link" }, []),
    /DocType/
  );
  assert.match(column_problem(amount, [amount, code]), /currency/);
  assert.equal(
    column_problem({ ...amount, options: "currency" }, [amount, code]),
    ""
  );
  assert.equal(column_problem({ ...amount, options: "USD" }, [amount]), "");
});

test("the readers' line names the DocTypes whose User Permissions do not apply, always", () => {
  assert.equal(
    readers_line({
      roles: ["Sales User"],
      reads: ["Version", "User"],
    }),
    "Each reader sees every row: User Permissions on Version and User do not apply here."
  );
  assert.match(
    readers_line({ roles: [], reads: ["ToDo"] }),
    /^Only System Managers read it\..*ToDo/
  );
  assert.match(
    readers_line({ roles: ["A"], reads: [] }),
    /User Permissions do not apply here/
  );
});

test("the readers' line says the Link columns' User Permissions limit the rows", () => {
  assert.equal(
    readers_line({
      roles: ["Sales User"],
      reads: ["Sales Invoice"],
      limits: ["Company"],
    }),
    "Each reader sees the rows their User Permissions on Company allow."
  );
  assert.match(
    readers_line({ roles: [], reads: [], limits: ["Company", "Customer"] }),
    /^Only System Managers read it\..*on Company and Customer allow\.$/
  );
  assert.equal(
    readers_line({ roles: ["A"], reads: [], limits: ["Company"] }),
    "Each reader sees the rows their User Permissions on Company allow."
  );
});

test("a Link column that ignores User Permissions limits no one, and is saved so", () => {
  const columns = [
    { fieldname: "company", fieldtype: "Link", options: "Company" },
    {
      fieldname: "customer",
      fieldtype: "Link",
      options: "Customer",
      ignore_user_permissions: 1,
    },
    { fieldname: "note", fieldtype: "Data" },
    { fieldname: "seller", fieldtype: "Link", options: "Company" },
  ];
  assert.deepEqual(limiting_doctypes(columns), ["Company"]);
  assert.deepEqual(
    stored_columns(columns).map((c) => c.ignore_user_permissions),
    [0, 1, 0, 0]
  );
  // a column no longer a Link has no User Permissions to ignore
  assert.equal(
    stored_columns([{ ...columns[1], fieldtype: "Data" }])[0]
      .ignore_user_permissions,
    0
  );
});

test("each refusal is said in the page's words", () => {
  const said = (text, q = "select 1") => refusal(text, q).kind;
  assert.equal(
    said(
      "Read-Only queries are allowed",
      "with t as (select 1) select * from t into outfile '/tmp/x'"
    ),
    "write"
  );
  assert.equal(
    said("Read-Only queries are allowed", "update x set y = 1"),
    "write"
  );
  assert.equal(
    said("The query: its query writes, and a Dataset only reads"),
    "write"
  );
  assert.equal(
    said("The query ran longer than 15 seconds: group or filter in its query"),
    "timeout"
  );
  assert.equal(said("The query gives more than 100000 rows: group"), "row_cap");
  assert.equal(
    said("The query: its query has a comment that is not closed"),
    "comment"
  );
  assert.equal(
    said("Dataset <b>X</b>: its query gives no column <b>total</b>"),
    "missing"
  );
  const db = refusal(
    "The query: the database refused its query: (1054, 'Unknown column')",
    ""
  );
  assert.deepEqual(
    [db.kind, db.detail],
    ["database", "(1054, 'Unknown column')"]
  );
});

test("a column the tables do not have is named, on each database", () => {
  for (const said of [
    `The query: the database refused its query: (1054, "Unknown column 'nosuch' in 'WHERE'")`,
    'The query: the database refused its query: column "nosuch" does not exist',
    "The query: the database refused its query: no such column: nosuch",
  ]) {
    const r = refusal(said, "");
    assert.equal(r.kind, "unknown_column");
    assert.match(r.message, /^No column nosuch here/);
  }
  assert.equal(
    refusal(
      `x: the database refused its query: (1054, "Unknown column 'a.b' in 'WHERE'")`,
      ""
    ).message,
    "No column a.b here, in WHERE"
  );
});

test("a Link to a Dataset says so, needs its Dataset, and limits no reader", () => {
  const partner = {
    fieldname: "partner",
    fieldtype: "Link",
    link_to: "Dataset",
    options: "Partners",
  };
  assert.equal(type_words(partner), "Link to Dataset Partners");
  assert.equal(
    type_words({ fieldname: "name", fieldtype: "Data" }, "name"),
    "Text · key"
  );
  // the column a Link to a row shows in place of its key (ticket 220, C3)
  assert.equal(
    type_words(
      { fieldname: "partner_name", fieldtype: "Data" },
      "name",
      undefined,
      "partner_name"
    ),
    "Text · title"
  );
  assert.equal(
    column_problem({ ...partner, options: null }, []),
    "Pick the Dataset it links to"
  );
  assert.deepEqual(
    limiting_doctypes([{ ...partner, ignore_user_permissions: 0 }]),
    []
  );
  assert.deepEqual(
    stored_columns([{ ...partner, ignore_user_permissions: 1 }])[0],
    {
      fieldname: "partner",
      label: "partner",
      fieldtype: "Link",
      link_to: "Dataset",
      options: "Partners",
      ignore_user_permissions: 0,
    }
  );
});

test("Link to offers the Datasets with a key column first, then the DocTypes", () => {
  const level = doctype_level([{ name: "User" }], undefined, [
    { name: "Partners", key_column: "name" },
  ]);
  assert.deepEqual(
    level.groups.map((g) => g.items.map((i) => i.set)),
    [
      [{ fieldtype: "Link", link_to: "Dataset", options: "Partners" }],
      [{ fieldtype: "Link", link_to: "DocType", options: "User" }],
    ]
  );
  // a site with no such Dataset shows only its DocTypes, as before
  assert.equal(doctype_level([{ name: "User" }]).groups.length, 1);
});

test("the type picker makes a column the key, or no longer", () => {
  const c = { fieldname: "name", fieldtype: "Data" };
  const lists = { doctypes: [], currencies: [], label_editor: () => null };
  const key = (k) =>
    type_level(c, [c], { ...lists, key_column: k }).groups[0].items.find(
      (i) => i.key === "Key"
    );
  assert.equal(key(null).key_column, "name");
  assert.equal(key("name").key_column, null);
});

test("a Query Dataset's refusals say what to do, never to ask for access (ticket 210)", () => {
  const outside = refusal(
    "The query: its query reads <strong>partners</strong>, which is none of its inputs: bills, accounts",
    ""
  );
  assert.deepEqual(
    [outside.kind, outside.message, outside.detail],
    [
      "input",
      "partners is not one of its inputs",
      "Add it with + Dataset, or read one of: bills, accounts",
    ]
  );
  const duck = refusal(
    'The query: DuckDB refused its query: Parser Error: syntax error at or near "selec"',
    ""
  );
  assert.deepEqual(
    [duck.kind, duck.message, duck.detail],
    ["database", "DuckDB refused this query", 'syntax error at or near "selec"']
  );
  assert.ok(refusal("Something else went wrong", "").detail);
});

test("the Dataset page says a column as the Save as Dataset dialog does (ticket 227)", async () => {
  const { column_meaning } = await import("../explore/result_dataset.js");
  const columns = [
    { fieldname: "period", label: "Month", fieldtype: "Date", grain: "month" },
    {
      fieldname: "net",
      label: "Net",
      fieldtype: "Currency",
      options: "USD",
      metric: "Net Revenue",
      level_date: "period",
    },
    { fieldname: "status", fieldtype: "Data" },
  ];
  for (const c of columns)
    assert.equal(
      type_words(c, null, undefined, null, columns),
      column_meaning(c, undefined, columns)
    );
  assert.equal(type_words(columns[0]), "Date, by month");
  assert.equal(
    type_words(columns[1], null, undefined, null, columns),
    "Amount in USD · Metric Net Revenue, a level for each Month"
  );
  assert.equal(type_words(columns[2]), "Text");
});

test("a column's item says its kind short, and what it is in full on hover (ticket 231)", () => {
  const columns = [
    { fieldname: "name", fieldtype: "Data" },
    {
      fieldname: "account",
      fieldtype: "Link",
      link_to: "Dataset",
      options: "Billing Accounts",
    },
    { fieldname: "amount", fieldtype: "Currency", options: "currency" },
    { fieldname: "currency", fieldtype: "Data", label: "Currency" },
    { fieldname: "month", fieldtype: "Date", grain: "month" },
    {
      fieldname: "mrr",
      fieldtype: "Currency",
      options: "USD",
      metric: "Recurring Revenue",
    },
  ];
  assert.deepEqual(
    columns.map((c) => type_tag(c, "name")),
    ["Text · key", "Link", "Amount", "Text", "Date", "Amount"]
  );
  assert.equal(type_words(columns[1]), "Link to Dataset Billing Accounts");
  assert.equal(
    type_words(columns[2], null, undefined, null, columns),
    "Amount, in each row's Currency"
  );
  assert.equal(
    type_words(columns[5]),
    "Amount in USD · Metric Recurring Revenue"
  );
});
