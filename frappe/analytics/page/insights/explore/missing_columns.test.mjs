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
  assert.deepEqual(missing_columns(step, fields), ["company_default_currency"]);
  assert.deepEqual(missing_columns({ ...step, group: [] }, fields), []);
  assert.equal(
    column_words("company_default_currency"),
    "Company Default Currency"
  );
});
