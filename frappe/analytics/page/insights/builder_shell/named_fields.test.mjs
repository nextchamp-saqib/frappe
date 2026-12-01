// node --test frappe/analytics/page/insights/builder_shell/named_fields.test.mjs

import assert from "node:assert/strict";
import { describe, test } from "node:test";

import { field_state, named_source, unlisted } from "./named_fields.js";

const fields = [{ fieldname: "posting_date" }, { fieldname: "company" }];
const is_cancelled = {
  fieldname: "is_cancelled",
  label: "Is Cancelled",
  can_read: true,
};
const user_type = {
  fieldname: "user_type",
  label: "User Type",
  can_read: false,
};

describe("a saved filter on a field the pickers do not list (critic 6 #6)", () => {
  test("only names the fields do not list are asked, once the fields have loaded", () => {
    assert.deepEqual(
      unlisted(["company", "is_cancelled", "docstatus"], []),
      []
    );
    assert.deepEqual(
      unlisted(
        ["company", "is_cancelled", "docstatus", "is_cancelled"],
        fields
      ),
      ["is_cancelled"]
    );
    const known = new Map([["is_cancelled", is_cancelled]]);
    assert.deepEqual(unlisted(["is_cancelled"], fields, known), []);
  });

  test("a field Desk keeps out of reports is the field, not gone", () => {
    const named = new Map([["is_cancelled", is_cancelled]]);
    assert.deepEqual(field_state("is_cancelled", fields, named), {
      field: is_cancelled,
      refused: false,
    });
  });

  test("a field the reader may not read is named and refused, not gone", () => {
    const named = new Map([["user_type", user_type]]);
    assert.deepEqual(field_state("user_type", fields, named), {
      field: user_type,
      refused: true,
    });
  });

  test("it is not said gone while the fields load or while it is asked", () => {
    assert.deepEqual(field_state("is_cancelled", [], new Map()), {
      waiting: true,
    });
    assert.deepEqual(field_state("is_cancelled", fields, new Map()), {
      waiting: true,
    });
    assert.deepEqual(
      field_state(
        "is_cancelled",
        fields,
        new Map([["is_cancelled", undefined]])
      ),
      {
        waiting: true,
      }
    );
  });

  test("a name the server says is no field is gone; so is any where nothing is asked", () => {
    assert.deepEqual(field_state("old", fields, new Map([["old", null]])), {
      gone: true,
    });
    assert.deepEqual(field_state("old", fields, null), { gone: true });
    assert.deepEqual(field_state("company", fields, null), {
      field: fields[1],
    });
  });
});

describe("names are asked of the step's own source", () => {
  test("a child table read through one parent is not the same source as through another", () => {
    const sinv = named_source({
      type: "DocType",
      name: "Sales Taxes and Charges",
      parent_doctype: "Sales Invoice",
    });
    const sord = named_source({
      type: "DocType",
      name: "Sales Taxes and Charges",
      parent_doctype: "Sales Order",
    });
    assert.equal(sinv.parent_doctype, "Sales Invoice");
    assert.notEqual(sinv.key, sord.key);
    assert.deepEqual(named_source({ type: "DocType", name: "Item" }), {
      doctype: "Item",
      parent_doctype: null,
      key: "Item\u0000",
    });
  });

  test("a result has nothing to ask", () => {
    assert.equal(named_source({ type: "Result" }), null);
    assert.equal(named_source(null), null);
  });
});
