import { test } from "node:test";
import assert from "node:assert/strict";
import { column_meaning, type_tag, type_words } from "./result_dataset.js";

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

test("Save as Dataset tags a column with its kind, as the Dataset page does; the rest on hover", () => {
  const columns = [
    { fieldname: "customer", fieldtype: "Link", options: "Customer" },
    {
      fieldname: "net",
      fieldtype: "Currency",
      options: "USD",
      metric: "Net Sales",
    },
    { fieldname: "month", fieldtype: "Date", grain: "month" },
  ];
  assert.deepEqual(
    columns.map((c) => type_tag(c, "customer")),
    ["Link · key", "Amount", "Date"]
  );
  assert.deepEqual(
    columns.map((c) => type_words(c, "customer", undefined, null, columns)),
    [
      "Link to Customer · key",
      "Amount in USD · Metric Net Sales",
      "Date, by month",
    ]
  );
});
