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
    ["posting_date", "customer", "status", "base_grand_total", "grand_total"]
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

import { search_groups } from "./option_list.js";
import { company_first, currency_pairs } from "./field_groups.js";

test("critic 6 #17: the company-currency amount comes before its twin, listed and searched (U1)", () => {
  // Sales Invoice lists grand_total in its list view; Sales Invoice Item has rate before base_rate
  const fields = [
    ...F,
    { fieldname: "rate", label: "Rate", fieldtype: "Currency" },
    {
      fieldname: "base_rate",
      label: "Rate (Company Currency)",
      fieldtype: "Currency",
    },
  ];
  const g = field_groups(fields, { meta: META, self_label: "Sales Invoice" });
  const keys = g.flatMap((x) => x.items.map((i) => i.key));
  assert.ok(
    keys.indexOf("base_grand_total") < keys.indexOf("grand_total"),
    keys.join()
  );
  assert.ok(keys.indexOf("base_rate") < keys.indexOf("rate"), keys.join());
  for (const q of ["grand total", "Grand Total", "grand", "total", "rate"]) {
    const found = search_groups({ groups: g }, q).flatMap((x) =>
      x.items.map((i) => i.key)
    );
    const [own, company] =
      q === "rate"
        ? ["rate", "base_rate"]
        : ["grand_total", "base_grand_total"];
    assert.ok(found.indexOf(company) >= 0, q);
    assert.ok(
      found.indexOf(company) < found.indexOf(own),
      `${q}: ${found.join()}`
    );
  }
});

test("critic 6 #17: company_first moves a twin only past its own pair, and keeps the rest", () => {
  const pairs = currency_pairs([
    { fieldname: "items.amount", label: "Amount", fieldtype: "Currency" },
    {
      fieldname: "items.base_amount",
      label: "Amount (Company Currency)",
      fieldtype: "Currency",
    },
    { fieldname: "in_words", label: "In Words", fieldtype: "Data" },
    {
      fieldname: "base_in_words",
      label: "In Words (Company Currency)",
      fieldtype: "Data",
    },
  ]);
  assert.deepEqual(Object.fromEntries(pairs), {
    "items.amount": "items.base_amount",
    in_words: "base_in_words",
  });
  const order = [
    "a",
    "items.amount",
    "b",
    "items.base_amount",
    "in_words",
    "base_in_words",
  ];
  assert.deepEqual(
    company_first(
      order.map((fieldname) => ({ fieldname })),
      pairs
    ).map((f) => f.fieldname),
    ["a", "items.base_amount", "items.amount", "b", "base_in_words", "in_words"]
  );
});

import { twin_aliases } from "./field_groups.js";

test("critic 6 #17: 'Sum of Grand Total' in the company's currency is found first, as the value picker lists it", () => {
  // values_level's search rows: the fields in number_fields' order, each with its twin's aliases
  const aliases = twin_aliases(currency_pairs(F));
  const rows = number_fields(F).map((f) => ({
    key: `Sum:${f.fieldname}`,
    label: `Sum of ${f.label.replace(" (Company Currency)", "")}`,
    field: f,
    ...(aliases.has(f.fieldname) ? { aliases: aliases.get(f.fieldname) } : {}),
  }));
  for (const q of ["grand total", "Grand Total", "grand"]) {
    const found = search_groups({ groups: [], search_only: rows }, q).flatMap(
      (g) => g.items.map((i) => i.key)
    );
    assert.deepEqual(
      found.slice(0, 2),
      ["Sum:base_grand_total", "Sum:grand_total"],
      q
    );
  }
});

test("critic 6 #17: a base_ amount labelled as its twin, as the engine describes it, is summed first", () => {
  const fields = [
    { fieldname: "grand_total", label: "Grand Total", fieldtype: "Currency" },
    {
      fieldname: "base_grand_total",
      label: "Grand Total",
      fieldtype: "Currency",
    },
    { fieldname: "total_qty", label: "Total Quantity", fieldtype: "Float" },
  ];
  assert.deepEqual(
    number_fields(fields).map((f) => f.fieldname),
    ["base_grand_total", "grand_total", "total_qty"]
  );
});
