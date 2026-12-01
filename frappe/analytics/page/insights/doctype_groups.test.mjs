import { test } from "node:test";
import assert from "node:assert/strict";

import {
  doctype_words,
  find_doctypes,
  often_doctypes,
} from "./doctype_groups.js";

test("one rule for every list of DocTypes: home's, in its order, when it is given", () => {
  const doctypes = [
    { name: "Metric", module: "Analytics", visits: 40 },
    { name: "Sales Invoice", module: "Accounts", visits: 9 },
    { name: "Quotation", module: "Selling", visits: 0 },
    { name: "Customer", module: "Selling", visits: 0 },
  ];
  assert.deepEqual(
    often_doctypes(doctypes, ["Quotation", "Sales Invoice", "Gone"]).map(
      (d) => d.name
    ),
    ["Quotation", "Sales Invoice"]
  );
  // without it, the most visited that are not the framework's own
  assert.deepEqual(
    often_doctypes(doctypes).map((d) => d.name),
    ["Sales Invoice"]
  );
});

test("a DocType is found by its English name and its reports' names", () => {
  assert.deepEqual(
    doctype_words({ name: "GL Entry", reports: ["General Ledger"] }),
    {
      terms: "GL Entry",
      aliases: ["General Ledger"],
    }
  );
  assert.deepEqual(doctype_words({ name: "ToDo" }), {
    terms: "ToDo",
    aliases: [],
  });
});

test("home finds a DocType by another form of its name: quote, Quotation (critic 6 #43)", () => {
  const sources = {
    doctypes: [
      {
        name: "Terms and Conditions",
        description: "Terms to quote on a sales document",
      },
      { name: "Quotation" },
      { name: "Sales Order" },
    ],
    often: ["Sales Order"],
  };
  const names = (q) => find_doctypes(sources, q).map((d) => d.name);
  assert.deepEqual(names("quote"), ["Quotation", "Terms and Conditions"]);
  assert.deepEqual(names("quot"), ["Quotation", "Terms and Conditions"]);
  const states = {
    doctypes: [{ name: "Status Log" }, { name: "Bank Statement Import" }],
  };
  assert.deepEqual(
    find_doctypes(states, "state").map((d) => d.name),
    ["Bank Statement Import"]
  );
});
