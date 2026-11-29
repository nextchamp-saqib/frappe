// node --test frappe/analytics/page/insights/mockups/round3/row_formula.test.mjs
// A row's formula is kept only as the new-column kinds of spec part 1, and read back as it was.

import assert from "node:assert/strict";
import { describe, test } from "node:test";

import { parse, store, summary, tokens_of, value_of } from "./row_formula.js";

const F = (fieldtype, label, extra = {}) => ({ fieldtype, label, ...extra });
const fields = {
  transaction_date: F("Date", "Date"),
  delivery_date: F("Date", "Delivery Date"),
  sales_partner: F("Link", "Sales Partner"),
  customer: F("Link", "Customer"),
  "customer.territory.parent_territory": F(
    "Link",
    "Customer › Territory › Parent Territory"
  ),
  base_grand_total: F("Currency", "Grand Total (Company Currency)", {
    currency: "company",
  }),
  base_net_total: F("Currency", "Net Total (Company Currency)", {
    currency: "company",
  }),
  grand_total: F("Currency", "Grand Total", { currency: "document" }),
};
const ctx = (extra = {}) => ({
  key: "x",
  label: "X",
  fields,
  columns: [],
  nest: true,
  ...extra,
});
const kept = (tokens, extra) => store(parse(tokens).tree, ctx(extra));
const call = (fn, ...parts) => [
  { fn },
  { p: "(" },
  ...parts.flatMap((p, k) => (k ? [{ p: "," }, ...p] : p)),
  { p: ")" },
];
const f = (path) => [{ f: path }];
const s = (v) => [{ s: v }];

describe("the cases' formulas are kept as one column of their kind", () => {
  test("UR18: first set of Sales Partner, else Direct", () => {
    const r = kept(call("first_set", f("sales_partner"), s("Direct")));
    assert.equal(r.error, "");
    assert.deepEqual(r.columns, [
      {
        key: "x",
        label: "X",
        first_set: ["sales_partner"],
        else: "Direct",
        type: "text",
      },
    ]);
  });
  test("UR16: days between the order's date and its delivery", () => {
    const r = kept(
      call("days_between", f("transaction_date"), f("delivery_date"))
    );
    assert.deepEqual(r.column.days_between, [
      "transaction_date",
      "delivery_date",
    ]);
  });
  test("UR25: an if over a linked record's field", () => {
    const cond = [
      ...f("customer.territory.parent_territory"),
      { cmp: "=" },
      ...s("India"),
    ];
    const r = kept(call("if", cond, s("Domestic"), s("Export")));
    assert.deepEqual(r.column.if, [
      {
        when: [["customer.territory.parent_territory", "=", "India"]],
        then: "Domestic",
      },
    ]);
    assert.equal(r.column.else, "Export");
  });
  test("UR17: an arithmetic of two amounts in one currency", () => {
    const r = kept([
      ...f("base_grand_total"),
      { op: "-" },
      ...f("base_net_total"),
    ]);
    assert.equal(r.column.arithmetic, "{base_grand_total} - {base_net_total}");
  });
  test("UR19: lower of the first word is one text column", () => {
    const r = kept(call("lower", call("first_word", f("customer"))));
    assert.deepEqual(
      { text: r.column.text, take: r.column.take, case: r.column.case },
      { text: "customer", take: "first_word", case: "lower" }
    );
    assert.equal(r.columns.length, 1);
  });
  test("an or between conditions is an any", () => {
    const a = [...f("sales_partner"), { cmp: "=" }, ...s("Coastal Agencies")];
    const b = [...f("customer"), { cmp: "=" }, ...s("Agra Builders")];
    const r = kept(call("if", [...a, { lg: "or" }, ...b], s("Watch"), s("")));
    assert.deepEqual(r.column.if[0].when, [
      {
        any: [
          ["sales_partner", "=", "Coastal Agencies"],
          ["customer", "=", "Agra Builders"],
        ],
      },
    ]);
  });
});

describe("a function inside a function", () => {
  const late = call(
    "if",
    [
      ...call("days_between", f("transaction_date"), f("delivery_date")),
      { cmp: ">" },
      { n: "14" },
    ],
    s("Late"),
    s("On time")
  );
  test("with nest, it is two columns, the first feeding the second", () => {
    const r = kept(late);
    assert.equal(r.columns.length, 2);
    assert.equal(r.columns[0].part_of, "x");
    assert.deepEqual(r.columns[1].if[0].when, [[r.columns[0].key, ">", 14]]);
  });
  test("without nest, the refusal says to make the inner part a column first", () => {
    const r = kept(late, { nest: false });
    assert.match(
      r.error,
      /make days between \(Date, Delivery Date\) a column of its own first/
    );
  });
  test("reopened, the parts are put back in place", () => {
    const r = kept(late);
    const again = tokens_of(r.column, r.columns);
    assert.deepEqual(store(parse(again).tree, ctx()).columns, r.columns);
  });
});

describe("what cannot be kept is refused in words", () => {
  test("two currencies", () => {
    const r = kept([
      ...f("grand_total"),
      { op: "-" },
      ...f("base_grand_total"),
    ]);
    assert.match(
      r.error,
      /two currencies: Grand Total is in the order's currency/
    );
  });
  test("a ratio of two currencies is a plain number, so it is kept", () => {
    const r = kept([
      ...f("grand_total"),
      { op: "/" },
      ...f("base_grand_total"),
    ]);
    assert.equal(r.error, "");
  });
  test("days between a text and a date", () => {
    assert.match(
      kept(call("days_between", f("customer"), f("transaction_date"))).error,
      /Customer is not a date/
    );
  });
  test("an if that gives a field", () => {
    const cond = [...f("customer"), { cmp: "=" }, ...s("Agra Builders")];
    assert.match(
      kept(call("if", cond, f("sales_partner"), s("Direct"))).error,
      /cannot give a field's value/
    );
  });
  test("a condition between two fields", () => {
    const cond = [
      ...f("delivery_date"),
      { cmp: ">" },
      ...f("transaction_date"),
    ];
    assert.match(
      kept(call("if", cond, s("a"), s("b"))).error,
      /compares two fields/
    );
  });
  test("a bare field, and an unclosed bracket", () => {
    assert.match(kept(f("customer")).error, /Customer itself/);
    assert.match(
      parse([{ fn: "first_set" }, { p: "(" }, ...f("customer")]).error,
      /Close the brackets/
    );
  });
});

describe("kept columns read back", () => {
  const rows = [
    {
      sales_partner: "",
      transaction_date: "2026-11-03",
      delivery_date: "2026-11-12",
      customer: "Agra Builders",
    },
    {
      sales_partner: "Coastal Agencies",
      transaction_date: "2026-11-07",
      delivery_date: "2026-11-14",
      customer: "Sunrise Cables",
    },
  ];
  test("on a row, as the engine would", () => {
    const a = kept(call("first_set", f("sales_partner"), s("Direct"))).columns;
    assert.deepEqual(
      rows.map((r) => value_of("x", r, a, fields)),
      ["Direct", "Coastal Agencies"]
    );
    const d = kept(
      call("days_between", f("transaction_date"), f("delivery_date"))
    ).columns;
    assert.deepEqual(
      rows.map((r) => value_of("x", r, d, fields)),
      [9, 7]
    );
    const w = kept(call("lower", call("first_word", f("customer")))).columns;
    assert.deepEqual(
      rows.map((r) => value_of("x", r, w, fields)),
      ["agra", "sunrise"]
    );
  });
  test("as an item's grey value", () => {
    const c = kept(call("first_set", f("sales_partner"), s("Direct"))).column;
    assert.equal(summary(c, ctx()), "Sales Partner, else Direct");
  });
});
