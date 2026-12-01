import { test } from "node:test";
import assert from "node:assert/strict";

import {
  currency_noun,
  currency_twins,
  field_groups,
  number_fields,
} from "./field_groups.js";

const F = [
  { fieldname: "name", label: "ID", fieldtype: "Data" },
  { fieldname: "customer", label: "Customer", fieldtype: "Link" },
  { fieldname: "posting_date", label: "Posting Date", fieldtype: "Date" },
  { fieldname: "status", label: "Status", fieldtype: "Select" },
  { fieldname: "conversion_rate", label: "Exchange Rate", fieldtype: "Float" },
  { fieldname: "grand_total", label: "Grand Total", fieldtype: "Currency" },
  {
    fieldname: "base_grand_total",
    label: "Grand Total (Company Currency)",
    fieldtype: "Currency",
  },
  { fieldname: "total_qty", label: "Total Quantity", fieldtype: "Float" },
  { fieldname: "lft", label: "Left", fieldtype: "Int" },
  { fieldname: "owner", label: "Created By", fieldtype: "Link" },
];
const META = {
  title_field: "customer",
  fields: [{ fieldname: "grand_total", in_list_view: 1 }],
};

test("the date the step reads, the title, the status and the list view's fields come first", () => {
  const g = field_groups(F, {
    meta: META,
    lead: ["posting_date"],
    self_label: "Sales Invoice",
  });
  assert.deepEqual(
    g.map((x) => x.label),
    ["Often used", "Sales Invoice", "Record"]
  );
  assert.deepEqual(
    g[0].items.map((i) => i.key),
    ["posting_date", "customer", "status", "grand_total"]
  );
  assert.deepEqual(
    g[2].items.map((i) => i.key),
    ["name", "owner"]
  );
  assert.ok(!g.flatMap((x) => x.items).some((i) => i.key === "lft"));
});

test("two amounts of one name carry their currency", () => {
  const items = field_groups(F, { self_label: "Sales Invoice" }).flatMap(
    (g) => g.items
  );
  const own = items.find((i) => i.key === "grand_total");
  const base = items.find((i) => i.key === "base_grand_total");
  assert.equal(own.label, "Grand Total");
  assert.equal(base.label, "Grand Total");
  assert.equal(own.hint, "Invoice Currency");
  assert.equal(base.hint, "Company Currency");
  assert.equal(currency_noun("Sales Order"), "Order");
});

test("a sum is offered on amounts first, rates last", () => {
  assert.deepEqual(
    number_fields(F).map((f) => f.fieldname),
    ["base_grand_total", "grand_total", "total_qty", "conversion_rate"]
  );
});

test("an amount and its base_ twin of one label are told apart, as ERPNext labels them alike", () => {
  const twins = currency_twins(
    [
      { fieldname: "grand_total", label: "Grand Total", fieldtype: "Currency" },
      {
        fieldname: "base_grand_total",
        label: "Grand Total",
        fieldtype: "Currency",
      },
      { fieldname: "total_qty", label: "Total Quantity", fieldtype: "Float" },
    ],
    "Invoice"
  );
  assert.deepEqual(Object.fromEntries(twins), {
    grand_total: { label: "Grand Total", hint: "Invoice Currency" },
    base_grand_total: { label: "Grand Total", hint: "Company Currency" },
  });
});

test("critic 4 F-24: a base_ amount named otherwise takes its twin's name, and both say their currency", () => {
  const twins = currency_twins(
    [
      {
        fieldname: "change_amount",
        label: "Change Amount",
        fieldtype: "Currency",
      },
      {
        fieldname: "base_change_amount",
        label: "Base Change Amount (Company Currency)",
        fieldtype: "Currency",
      },
    ],
    "Invoice"
  );
  assert.deepEqual(Object.fromEntries(twins), {
    change_amount: { label: "Change Amount", hint: "Invoice Currency" },
    base_change_amount: { label: "Change Amount", hint: "Company Currency" },
  });
});

import { is_rate } from "./field_groups.js";

test("critic 4 F-24: a rate or a percentage is not summed, an amount is", () => {
  const f = (label, fieldtype = "Float") => ({ label, fieldtype });
  for (const r of [
    f("Exchange Rate"),
    f("Commission Rate"),
    f("Rate", "Currency"),
    f("Base Rate (Company Currency)", "Currency"),
    f("Discount Percentage"),
    f("Total Margin", "Percent"),
  ])
    assert.equal(is_rate(r), true, r.label);
  for (const a of [
    f("Grand Total", "Currency"),
    f("Discount Amount", "Currency"),
    f("Base Change Amount (Company Currency)", "Currency"),
    f("Rate of Return Amount", "Currency"),
    f("Total Commission", "Currency"),
  ])
    assert.equal(is_rate(a), false, a.label);
});

test("critic 5 C-23: a field with a Company Currency twin says its own, and a twin's hint always shows", () => {
  const fields = [
    { fieldname: "in_words", label: "In Words", fieldtype: "Data" },
    {
      fieldname: "base_in_words",
      label: "In Words (Company Currency)",
      fieldtype: "Data",
    },
    { fieldname: "grand_total", label: "Grand Total", fieldtype: "Currency" },
    {
      fieldname: "base_grand_total",
      label: "Grand Total",
      fieldtype: "Currency",
    },
  ];
  const twins = currency_twins(fields, "Invoice");
  assert.deepEqual(twins.get("in_words"), {
    label: "In Words",
    hint: "Invoice Currency",
  });
  assert.deepEqual(twins.get("base_in_words"), {
    label: "In Words",
    hint: "Company Currency",
  });
  // a twin's hint shows even when the other is left out of the list (it is on the panel)
  const rows = field_groups(fields).flatMap((g) => g.items);
  const alone = field_groups(fields.slice(3), { all: fields }).flatMap(
    (g) => g.items
  );
  assert.deepEqual(
    [alone[0].hint, alone[0].hint_always],
    ["Company Currency", true]
  );
  const base_total = rows.find((r) => r.key === "base_grand_total");
  assert.equal(base_total.hint_always, true);
  assert.equal(rows.find((r) => r.key === "in_words").hint_always, true);
});
