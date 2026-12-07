import { test } from "node:test";
import assert from "node:assert/strict";

import { field_words, value_words } from "./field_words.js";

test("a field without its label reads as words, never as its fieldname", () => {
  assert.equal(field_words("transaction_date"), "Transaction Date");
  assert.equal(field_words("docstatus"), "Document Status");
  assert.equal(field_words("customer.territory"), "Customer Territory");
  assert.equal(field_words(""), "");
});

test("one function says a status and a Check in words; any other value is the caller's (critic 7 #9)", async () => {
  const { value_words, order_said } = await import("./field_words.js");
  const status = { name: "docstatus", kind: "group", fieldtype: "Data" };
  assert.equal(value_words(status, 1), "Submitted");
  assert.equal(value_words(status, "2"), "Cancelled");
  assert.equal(value_words({ fieldname: "parent.docstatus" }, 0), "Draft");
  const check = { name: "is_return", fieldtype: "Check" };
  assert.equal(value_words(check, 0), "No");
  assert.equal(value_words(check, "1"), "Yes");
  assert.equal(value_words(check, true), "Yes");
  // a value that is not stored 0 or 1 is not guessed at, nor is a metric's number
  assert.equal(value_words(check, "Yes"), null);
  assert.equal(value_words(check, null), null);
  assert.equal(
    value_words({ name: "c", kind: "metric", fieldtype: "Check" }, 1),
    null
  );
  assert.equal(value_words({ name: "customer", fieldtype: "Link" }, "1"), null);
  // its own order, said in its words (critic 7 #32)
  assert.equal(order_said(status, "asc"), "Draft first");
  assert.equal(order_said(status, "desc"), "Cancelled first");
  assert.equal(order_said(check, "asc"), "No first");
  assert.equal(order_said({ name: "customer" }, "asc"), null);
});

test("a Link to a Dataset row reads as its title where its column gives titles", () => {
  const partner = {
    fieldtype: "Link",
    link_to: "Dataset",
    titles: { P01: "Northwind" },
  };
  assert.equal(value_words(partner, "P01"), "Northwind");
  assert.equal(value_words(partner, "P02"), null);
});
