import { test } from "node:test";
import assert from "node:assert/strict";
import { column_meaning } from "./result_dataset.js";

const columns = [
  { fieldname: "period", label: "Month", fieldtype: "Date" },
  { fieldname: "currency", label: "Currency", fieldtype: "Data" },
];

test("a Link says its target, a DocType or a Dataset", () => {
  assert.equal(
    column_meaning({ fieldtype: "Link", options: "Customer" }),
    "Link to Customer"
  );
  assert.equal(
    column_meaning({
      fieldtype: "Link",
      options: "Billing Accounts",
      link_to: "Dataset",
    }),
    "Link to Dataset Billing Accounts"
  );
});

test("an amount says its currency, a code or the column that holds each row's", () => {
  assert.equal(
    column_meaning({ fieldtype: "Currency", options: "USD" }),
    "Amount in USD"
  );
  assert.equal(
    column_meaning(
      { fieldtype: "Currency", options: "currency" },
      undefined,
      columns
    ),
    "Amount, in each row's Currency"
  );
});

test("a Metric's value names it, and a level its period", () => {
  assert.equal(
    column_meaning(
      {
        fieldtype: "Currency",
        options: "USD",
        metric: "Recurring Revenue",
        level_date: "period",
      },
      undefined,
      columns
    ),
    "Amount in USD · Metric Recurring Revenue, a level for each Month"
  );
  assert.equal(
    column_meaning({ fieldtype: "Int", metric: "Signups" }),
    "Whole number · Metric Signups"
  );
});

test("a Check reads Yes or No", () => {
  assert.equal(column_meaning({ fieldtype: "Check" }), "Yes or No");
});
