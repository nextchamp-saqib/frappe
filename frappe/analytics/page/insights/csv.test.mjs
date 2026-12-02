import { test } from "node:test";
import assert from "node:assert/strict";

import { csv_lines } from "./csv.js";

test("a CSV says a status and a Check in words and a currency grouping by its one name (critic 7 #9, #10)", () => {
  const columns = [
    {
      name: "docstatus",
      label: "Document Status",
      kind: "group",
      fieldtype: "Data",
    },
    {
      name: "is_return",
      label: "Is Return",
      kind: "group",
      fieldtype: "Check",
    },
    {
      name: "currency",
      label: "Currency",
      kind: "group",
      currency_group: true,
    },
    {
      name: "net",
      label: "Net Sales",
      kind: "metric",
      fieldtype: "Currency",
      currency_field: "currency",
    },
  ];
  assert.deepEqual(
    csv_lines(columns, [
      [1, 0, "INR", 1000.5],
      [2, 1, "USD", 3],
    ]),
    [
      "Document Status,Is Return,Currency of Net Sales,Net Sales",
      "Submitted,No,INR,1000.5",
      "Cancelled,Yes,USD,3",
    ]
  );
  assert.deepEqual(
    csv_lines([{ name: "c", label: 'A "b", c' }], [{ c: "x,y" }]),
    ['"A ""b"", c"', '"x,y"']
  );
});

test("a Table read across exports as it is drawn: a column for each value across", async () => {
  const { export_lines } = await import("./csv.js");
  const columns = [
    { name: "customer", label: "Customer", kind: "group" },
    { name: "status", label: "Status", kind: "group" },
    {
      name: "n",
      label: "Invoices",
      kind: "metric",
      fieldtype: "Int",
      aggregate: "count",
    },
  ];
  const rows = [
    ["Agra, Ltd", "Paid", 3],
    ["Agra, Ltd", "Overdue", 1],
    ["Bina", "Paid", 2],
  ];
  assert.deepEqual(
    export_lines(
      "Table",
      { across: "status", total_column: true },
      columns,
      rows
    ),
    ["Customer,Paid,Overdue,Total", '"Agra, Ltd",3,1,4', "Bina,2,,2"]
  );
  assert.equal(export_lines("Table", {}, columns, rows).length, 4);
  assert.equal(
    export_lines("Bar", { across: "status" }, columns, rows)[0],
    "Customer,Status,Invoices"
  );
});
