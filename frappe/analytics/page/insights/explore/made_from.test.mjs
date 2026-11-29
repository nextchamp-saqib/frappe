import { test } from "node:test";
import assert from "node:assert/strict";

import { why_fixed } from "./made_from.js";

const COUNT = { aggregate: "count", doctype: "Sales Invoice" };

test("a chart Explore cannot change says why, in a person's words", () => {
  assert.equal(
    why_fixed({ metrics: [COUNT], calculated: [{ name: "x" }] }),
    "it has a new column"
  );
  assert.equal(
    why_fixed({
      metrics: [COUNT],
      filters: [{ any: [["status", "=", "Paid"]] }],
    }),
    "a filter matches any of several conditions"
  );
  assert.equal(
    why_fixed({
      metrics: [COUNT, { aggregate: "count", doctype: "Sales Order" }],
    }),
    "it reads more than one DocType"
  );
  assert.equal(
    why_fixed({ metrics: [{ formula: "a / b", parts: [COUNT, COUNT] }] }),
    "it combines its numbers in a formula"
  );
});
