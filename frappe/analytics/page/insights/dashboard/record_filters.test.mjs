// node --test frappe/analytics/page/insights/dashboard/record_filters.test.mjs
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

import { clean_filter } from "./card_filters.js";
import { opening_interval, stored_interval } from "./periods.js";

import {
  candidates,
  card_datasets,
  card_doctypes,
  dataset_has,
  field_said,
  fields_to_store,
  resolve,
} from "./record_filters.js";

const link = (fieldname, options, label) => ({
  fieldname,
  fieldtype: "Link",
  options,
  label,
});
const METAS = {
  "Sales Invoice": {
    fields: [
      link("customer", "Customer", "Customer"),
      link("company", "Company", "Company"),
      link("represents_company", "Company", "Represents Company"),
      link("territory", "Territory", "Territory"),
    ],
  },
  "Payment Entry": {
    fields: [
      link("company", "Company", "Company"),
      {
        fieldname: "party_type",
        fieldtype: "Link",
        options: "DocType",
        label: "Party Type",
      },
      {
        fieldname: "party",
        fieldtype: "Dynamic Link",
        options: "party_type",
        label: "Party",
      },
    ],
  },
  "Purchase Invoice": { fields: [link("supplier", "Supplier", "Supplier")] },
  Customer: { fields: [link("territory", "Territory", "Territory")] },
};

test("a card reads the DocTypes of its metrics, its saved metrics and its list", () => {
  const spec = {
    metrics: [
      { key: "a", doctype: "Sales Invoice" },
      { key: "b", metric: "Received" },
      { key: "e", metric: "Collected share" },
      { key: "c", formula: "{a}", parts: [{ doctype: "Payment Entry" }] },
      { key: "d", step: "s", aggregate: "count" },
    ],
    // a metric on a step reads the step's rows: the step's own DocTypes, as the server reads them
    steps: {
      s: {
        metrics: [{ key: "n", doctype: "Customer" }],
        group_by: ["territory"],
      },
    },
  };
  // a formula metric reads each DocType of its parts
  const metric_doctypes = {
    Received: ["Payment Entry"],
    "Collected share": ["Payment Entry", "Journal Entry"],
  };
  assert.deepEqual(card_doctypes(spec, metric_doctypes).sort(), [
    "Customer",
    "Journal Entry",
    "Payment Entry",
    "Sales Invoice",
  ]);
  assert.deepEqual(
    card_doctypes({ source: { doctype: "ToDo" }, columns: [] }),
    ["ToDo"]
  );
  // a list of a step's rows
  assert.deepEqual(
    card_doctypes(
      {
        source: { step: "s" },
        steps: { s: { metrics: [{ key: "n", metric: "Received" }] } },
      },
      metric_doctypes
    ),
    ["Payment Entry"]
  );
  assert.deepEqual(card_doctypes(null), []);
});

test("a DocType's one Link is taken, as the server takes it", () => {
  const r = resolve("Sales Invoice", METAS["Sales Invoice"], "Customer");
  assert.equal(r.field, "customer");
  assert.equal(r.how, "one");
  assert.equal(field_said(r), "Customer");
  assert.equal(resolve("Customer", METAS.Customer, "Customer").field, "name");
});

test("a Dynamic Link waits for the person's pick, and keeps it once made", () => {
  const meta = METAS["Payment Entry"];
  const r = resolve("Payment Entry", meta, "Customer");
  assert.equal(r.field, null);
  assert.equal(r.how, "pick");
  assert.deepEqual(
    r.candidates.map((c) => c.label),
    ["Party, when Party Type is Customer"]
  );
  const picked = resolve("Payment Entry", meta, "Customer", {
    field: "party",
    type_field: "party_type",
  });
  assert.equal(picked.how, "stored");
  assert.equal(field_said(picked), "Party, when Party Type is Customer");
  // a list of cards says the field alone
  assert.equal(field_said(picked, undefined, { short: true }), "Party");
});

test("of two Links, the one named as the DocType is offered first and stored", () => {
  const r = resolve("Sales Invoice", METAS["Sales Invoice"], "Company");
  assert.equal(r.field, "company");
  assert.equal(r.how, "named");
  assert.deepEqual(
    candidates("Sales Invoice", METAS["Sales Invoice"], "Company").map(
      (c) => c.key
    ),
    ["company", "represents_company"]
  );
  // a pick of the other is kept
  assert.equal(
    resolve(
      "Sales Invoice",
      METAS["Sales Invoice"],
      "Company",
      "represents_company"
    ).field,
    "represents_company"
  );
  // a stored field that no longer links is not kept
  assert.equal(
    resolve("Sales Invoice", METAS["Sales Invoice"], "Company", "gone").field,
    "company"
  );
});

test("nothing links: the card is not reached", () => {
  const r = resolve("Purchase Invoice", METAS["Purchase Invoice"], "Customer");
  assert.equal(r.how, "none");
  assert.equal(field_said(r), "");
});

test("the map stores the picks and a tie's named Link, not what the server resolves", () => {
  const stored = {
    "Payment Entry": { field: "party", type_field: "party_type" },
  };
  assert.deepEqual(
    fields_to_store(
      ["Sales Invoice", "Payment Entry"],
      METAS,
      "Customer",
      stored
    ),
    stored
  );
  assert.deepEqual(
    fields_to_store(["Sales Invoice", "Payment Entry"], METAS, "Company"),
    {
      "Sales Invoice": "company",
    }
  );
  // a DocType whose meta is not read yet keeps its pick
  assert.deepEqual(
    fields_to_store(["Payment Entry"], {}, "Customer", stored),
    stored
  );
});

// the cases' dashboards (frappe/analytics/tests/cases) as the editor keeps and shows them
const CASE = (id) =>
  JSON.parse(
    readFileSync(
      new URL(`../../../tests/cases/${id}.json`, import.meta.url),
      "utf8"
    )
  ).dashboard;

test("UR40's filter on a record is kept and shown as the case stores it", () => {
  const [entry] = CASE("UR40").filters_json;
  assert.deepEqual(clean_filter(entry), entry);
  for (const [doctype, field] of Object.entries(entry.fields))
    assert.deepEqual(
      resolve(doctype, METAS[doctype], "Customer", field).field,
      field
    );
  // a map saved before is stored back whole
  assert.deepEqual(
    fields_to_store(Object.keys(entry.fields), METAS, "Customer", entry.fields),
    entry.fields
  );
  // made anew, the editor stores the person's pick; Sales Invoice's one Link the server finds
  assert.deepEqual(
    fields_to_store(Object.keys(entry.fields), METAS, "Customer", {
      "Payment Entry": entry.fields["Payment Entry"],
    }),
    { "Payment Entry": entry.fields["Payment Entry"] }
  );
});

test("DK18's dashboard opens on its interval, and a plain filter keeps its meaning", () => {
  const board = CASE("DK18");
  assert.equal(opening_interval(null, board.time_interval), "month");
  assert.equal(
    stored_interval(opening_interval(null, board.time_interval)),
    "Month"
  );
  assert.deepEqual(clean_filter(board.filters_json[0]), board.filters_json[0]);
  assert.equal(board.filters_json[0].match, undefined);
});

test("a dashboard filter reaches a Dataset card by its own column", () => {
  const spec = {
    metrics: [
      { dataset: "Bills" },
      { formula: "{a}", parts: [{ dataset: "Accounts" }] },
    ],
  };
  assert.deepEqual(card_datasets(spec).sort(), ["Accounts", "Bills"]);
  assert.deepEqual(card_datasets({ source: { dataset: "Bills" } }), ["Bills"]);
  const f = { fieldname: "account", columns: { Accounts: "name" } };
  assert.equal(dataset_has(f, "Accounts", [{ fieldname: "name" }]), true);
  assert.equal(dataset_has(f, "Bills", [{ fieldname: "account" }]), true);
  assert.equal(dataset_has(f, "Partners", [{ fieldname: "tier" }]), false);
  // one link away: a card reaches Account › Country through its account (ticket 220, C3)
  const country = {
    fieldname: "account_country",
    columns: { Bills: "account.country" },
  };
  assert.equal(dataset_has(country, "Bills", [{ fieldname: "account" }]), true);
  assert.equal(
    dataset_has(country, "Partners", [{ fieldname: "tier" }]),
    false
  );
  assert.deepEqual(
    clean_filter({
      ...country,
      values_of: "Accounts",
      values_column: "country",
      x: 1,
    }),
    { ...country, values_of: "Accounts", values_column: "country" }
  );
});
