import { test } from "node:test";
import assert from "node:assert/strict";

import { field_words } from "./field_words.js";

test("a field without its label reads as words, never as its fieldname", () => {
  assert.equal(field_words("transaction_date"), "Transaction Date");
  assert.equal(field_words("docstatus"), "Document Status");
  assert.equal(field_words("customer.territory"), "Customer Territory");
  assert.equal(field_words(""), "");
});
