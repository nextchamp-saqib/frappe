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

test("a Table read across exports each row's currency, and every value across past the cap", async () => {
  const { export_lines } = await import("./csv.js");
  const columns = [
    { name: "customer", label: "Customer", kind: "group" },
    { name: "period", label: "Posting Date", kind: "time", interval: "month" },
    { name: "currency", label: "Currency", kind: "group" },
    {
      name: "net",
      label: "Net",
      kind: "metric",
      fieldtype: "Currency",
      aggregate: "sum",
      currency_field: "currency",
    },
  ];
  const lines = export_lines(
    "Table",
    { across: "period" },
    columns,
    [
      ["A", "2026-10-01", "INR", 100],
      ["A", "2026-11-01", "INR", 50],
      ["A", "2026-10-01", "USD", 5],
    ],
    { locale: "en-US" }
  );
  assert.deepEqual(lines, [
    "Customer,Currency,Oct 2026,Nov 2026",
    "A,INR,100,50",
    "A,USD,5,",
  ]);
  const many = Array.from({ length: 30 }, (_, i) => ["A", `S${i}`, 1]);
  const wide = export_lines(
    "Table",
    { across: "status" },
    [
      { name: "customer", label: "Customer", kind: "group" },
      { name: "status", label: "Status", kind: "group" },
      {
        name: "n",
        label: "N",
        kind: "metric",
        aggregate: "count",
        fieldtype: "Int",
      },
    ],
    many
  );
  assert.equal(wide[0].split(",").length, 31);
});

test("an export says in its heading a value a filter did not reach (ticket 239)", async () => {
  const { export_lines } = await import("./csv.js");
  const columns = [
    { name: "g", label: "Customer Group", kind: "group" },
    { name: "tickets", label: "Tickets", kind: "metric" },
    { name: "sales", label: "Net Sales", kind: "metric" },
  ];
  const lines = export_lines("Bar", {}, columns, [["Retail", 3, 980]], {
    not_filtered: [
      {
        metric: "sales",
        label: "Net Sales",
        filters: ["Status"],
        of: "Tickets",
      },
    ],
  });
  assert.deepEqual(lines, [
    "Customer Group,Tickets,Net Sales (every status)",
    "Retail,3,980",
  ]);
});
