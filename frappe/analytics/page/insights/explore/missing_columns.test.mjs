import { test } from "node:test";
import assert from "node:assert/strict";

import { column_words, missing_columns } from "./missing_columns.js";

test("a later step's column the result before no longer gives is named", () => {
  const fields = [
    { fieldname: "posting_date" },
    { fieldname: "sum_of_grand_total" },
  ];
  const step = {
    group: [{ field: "company_default_currency" }],
    filters: [
      ["sum_of_grand_total", ">", 100],
      ["docstatus", "=", 1],
    ],
    numbers: [{ aggregate: "Count" }],
    sort: { by: "count", order: "desc" },
  };
  const values = ["Count", "count"];
  assert.deepEqual(missing_columns(step, fields, values), [
    "company_default_currency",
  ]);
  assert.deepEqual(missing_columns({ ...step, group: [] }, fields, values), []);
  assert.equal(
    column_words("company_default_currency"),
    "Company Default Currency"
  );
});

test("a sort on a column that is gone is named, though the step has values", () => {
  const fields = [{ fieldname: "customer" }];
  const step = {
    group: [{ field: "customer" }],
    numbers: [{ aggregate: "Count" }],
    sort: { by: "company_default_currency", order: "desc" },
  };
  assert.deepEqual(missing_columns(step, fields, ["Count", "count"]), [
    "company_default_currency",
  ]);
  // a sort on one of the step's own values is not a column of its source
  assert.deepEqual(
    missing_columns({ ...step, sort: { by: "count" } }, fields, [
      "Count",
      "count",
    ]),
    []
  );
});
