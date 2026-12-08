import { test } from "node:test";
import assert from "node:assert/strict";

import { amount_unit } from "./amount_unit.js";

const F = [
  { fieldname: "grand_total", label: "Grand Total", fieldtype: "Currency" },
  {
    fieldname: "base_grand_total",
    label: "Grand Total (Company Currency)",
    fieldtype: "Currency",
  },
  // a base_ twin labelled as its own (critic 4 F-24)
  { fieldname: "change_amount", label: "Change Amount", fieldtype: "Currency" },
  {
    fieldname: "base_change_amount",
    label: "Base Change Amount",
    fieldtype: "Currency",
  },
  {
    fieldname: "write_off_amount",
    label: "Write Off Amount",
    fieldtype: "Currency",
  },
  { fieldname: "total_qty", label: "Total Quantity", fieldtype: "Float" },
];

// critic 7 #17: "Sum of Grand Total · amount" for the company-currency field
test("an amount with a twin says its currency, as the value picker says it", () => {
  const company = { text: "Company Currency", short: "Company", more: 0 };
  const invoice = { text: "Invoice Currency", short: "Invoice", more: 0 };
  assert.deepEqual(
    amount_unit(F, "Sales Invoice", "base_grand_total"),
    company
  );
  assert.deepEqual(amount_unit(F, "Sales Invoice", "grand_total"), invoice);
  assert.deepEqual(
    amount_unit(F, "Sales Invoice", "base_change_amount"),
    company
  );
  assert.deepEqual(amount_unit(F, "Sales Invoice", "change_amount"), invoice);
});

test("an amount with no twin says amount; anything else nothing", () => {
  assert.equal(amount_unit(F, "Sales Invoice", "write_off_amount"), "amount");
  assert.equal(amount_unit(F, "Sales Invoice", "total_qty"), "");
  assert.equal(amount_unit(F, "Sales Invoice", "nothing"), "");
  assert.equal(amount_unit([], "Sales Invoice", "grand_total"), "");
});
