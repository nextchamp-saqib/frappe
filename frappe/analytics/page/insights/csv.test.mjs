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
