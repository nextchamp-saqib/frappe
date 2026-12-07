import { test } from "node:test";
import assert from "node:assert/strict";
import { input_alias, input_label, wider_words } from "./inputs.js";

const __ = (t, a = []) => t.replace(/\{(\d+)\}/g, (_, i) => a[i]);

test("an input is named from its Dataset, as a query can read it", () => {
  assert.equal(input_alias("Bills"), "bills");
  assert.equal(input_alias("Accounts and Bills"), "accounts_and_bills");
  assert.equal(input_alias("2026 Rates"), "d_2026_rates");
  assert.equal(input_alias("Bills", ["bills"]), "bills_2");
  assert.equal(input_alias("—"), "input");
});

test("its label always says the name its SQL reads it by (ticket 212)", () => {
  assert.equal(
    input_label({ dataset: "Bills", alias: "bills" }),
    "Bills as bills"
  );
  assert.equal(input_label({ dataset: "Bills", alias: "b" }), "Bills as b");
});

test("the roles that cannot read an input are said, one line per input", () => {
  assert.deepEqual(
    wider_words(
      [{ dataset: "Bills", roles: ["Sales User", "Stock User"] }],
      __
    ),
    [
      "Sales User, Stock User cannot read Bills: they read this Dataset's rows, not those of Bills.",
    ]
  );
  assert.deepEqual(wider_words(undefined, __), []);
});
