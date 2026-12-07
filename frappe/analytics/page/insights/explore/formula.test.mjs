import test from "node:test";
import assert from "node:assert/strict";
import {
  evaluate,
  parse_text,
  read_typed,
  spec_text,
  said_names,
  shown_times,
  unit_of,
  unknown_name,
} from "./formula.js";

// values by key: an amount, a count, a plain number and a percent
const FORMATS = {
  net: "currency",
  tax: "currency",
  count: "number",
  qty: "number",
  rate: "percent",
};
const unit = (text) =>
  unit_of(
    parse_text(text, (key) => (FORMATS[key] ? { v: key } : null)),
    (t) => FORMATS[t.v]
  );

test("a formula's unit follows what it divides and multiplies (U5)", () => {
  // an amount ÷ a count is an average: an amount
  assert.equal(unit("{net} / {count}"), "currency");
  assert.equal(unit("{net} / {qty}"), "currency");
  // an amount × or ÷ a plain number is an amount
  assert.equal(unit("{net} * 0.18"), "currency");
  assert.equal(unit("{net} / 12"), "currency");
  assert.equal(unit("2 * {net}"), "currency");
  // an amount ÷ an amount is a number, × 100 or not: Percent is the person's pick (ticket 215)
  assert.equal(unit("{tax} / {net}"), "number");
  assert.equal(unit("({net} - {tax}) / {net} * 100"), "number");
  // a count ÷ a count is a number
  assert.equal(unit("{count} / {qty}"), "number");
  assert.equal(unit("{count} * 100 / {qty}"), "number");
  // + and − keep the unit of their parts
  assert.equal(unit("{net} - {tax}"), "currency");
  assert.equal(unit("{net} + 100"), "currency");
  assert.equal(unit("{count} + {qty}"), "number");
  assert.equal(unit("{rate} - 5"), "percent");
  // parts in two units added are a plain number
  assert.equal(unit("{net} + {count}"), "number");
  assert.equal(unit("{net} / {count} - {tax} / {count}"), "currency");
  // a plain number alone is a number
  assert.equal(unit("100"), "number");
});

test("critic 5 C-29: words that name nothing the box can take are said, a number is not", () => {
  const labels = ["Billed net", "Payments Received"];
  assert.equal(
    unknown_name("zzz", labels, "value"),
    'No value named "zzz": pick one, or take the words out.'
  );
  assert.equal(unknown_name("bill", labels, "value"), "");
  assert.equal(unknown_name("12.5", labels, "value"), "");
  assert.equal(unknown_name("  ", labels, "value"), "");
});

// The formula box's grammar (critic 6 #8): what is typed or pasted, against the parts it gives and
// what stays typed. Both boxes read through it: a Formula value's and a new column's.
const CHOICES = [
  { label: "Count", token: { v: "count" } },
  { label: "Count of Customers", token: { v: "customers" } },
  { label: "Advance Paid", token: { v: "advance_paid" } },
  {
    label: "Grand Total",
    hint: "company currency",
    token: { v: "base_grand_total" },
  },
  {
    label: "Grand Total",
    hint: "invoice currency",
    token: { v: "grand_total" },
  },
  { label: "Total (Company Currency)", token: { v: "base_total" } },
  { label: "2026 Target", token: { v: "target" } },
];
const C = { v: "count" };
const AP = { v: "advance_paid" };
const PLUS = { op: "+" };
const one = { n: "1" };

for (const [typed, tokens, rest, final = true] of [
  // a name, a sign and a number, with or without spaces, in any case
  ["Count + 1", [C, PLUS, one], ""],
  ["Count+1", [C, PLUS, one], ""],
  ["count + 1", [C, PLUS, one], ""],
  ["Count + 1.5", [C, PLUS, { n: "1.5" }], ""],
  ["Count * .5", [C, { op: "*" }, { n: ".5" }], ""],
  // a name with spaces, a name that starts another, a name with brackets, a name that starts with a digit
  ["Advance Paid + 1", [AP, PLUS, one], ""],
  ["Count of Customers - Count", [{ v: "customers" }, { op: "-" }, C], ""],
  [
    "Total (Company Currency) / 100",
    [{ v: "base_total" }, { op: "/" }, { n: "100" }],
    "",
  ],
  ["2026 Target * 2", [{ v: "target" }, { op: "*" }, { n: "2" }], ""],
  // twins by their hint; the name alone names two, so it stays typed for the person to pick
  [
    "Grand Total (invoice currency) × 2",
    [{ v: "grand_total" }, { op: "*" }, { n: "2" }],
    "",
  ],
  ["Grand Total + 1", [], "Grand Total + 1"],
  // brackets and the signs as the buttons write them
  [
    "(Count + 1) * 2",
    [{ p: "(" }, C, PLUS, one, { p: ")" }, { op: "*" }, { n: "2" }],
    "",
  ],
  ["2 ÷ Count − 1", [{ n: "2" }, { op: "/" }, C, { op: "-" }, one], ""],
  // a word that names nothing stays typed, with all after it, at the start, the middle and the end
  ["Foo + Count", [], "Foo + Count"],
  ["Count + Foo + 1", [C, PLUS], "Foo + 1"],
  ["Count + Foo", [C, PLUS], "Foo"],
  // while typing, the last word may still grow into a longer name, and a number into a longer one
  ["Count", [], "Count", false],
  ["Count + 1", [C, PLUS], "1", false],
  ["Count of", [], "Count of", false],
]) {
  test(`the box reads ${JSON.stringify(typed)}${
    final ? "" : " while typing"
  }`, () => {
    const read = read_typed(typed, CHOICES, { final });
    assert.deepEqual(read.tokens, tokens);
    assert.equal(read.rest, rest);
  });
}

test("critic 6 #8: the word a box cannot read is named alone, not with the signs after it", () => {
  const labels = said_names(CHOICES);
  assert.equal(read_typed("Count + Foo + 1", CHOICES).word, "Foo");
  assert.equal(read_typed("Grand Total + 1", CHOICES).word, "Grand Total");
  assert.equal(
    read_typed("Grand Total (inv", CHOICES, { final: false }).word,
    "Grand Total (inv"
  );
  assert.equal(
    unknown_name("Foo + 1", labels, "value"),
    'No value named "Foo": pick one, or take the words out.'
  );
  assert.equal(
    unknown_name("Grand Total + 1", labels, "value"),
    '"Grand Total" names more than one value: pick one from the list.'
  );
  assert.equal(unknown_name("Grand Total (inv", labels, "value"), "");
});

test("^ raises to a power as the engine reads it: -a^2 is −(a²), 2^3^2 is 2^9", () => {
  const n = (x) => ({ n: String(x) });
  const v = { v: "a" };
  const of = () => 3;
  assert.equal(evaluate([{ op: "-" }, v, { op: "^" }, n(2)], of), -9);
  assert.equal(evaluate([n(2), { op: "^" }, n(3), { op: "^" }, n(2)], of), 512);
  assert.equal(evaluate([n(2), { op: "^" }, { op: "-" }, n(1)], of), 0.5);
  assert.equal(evaluate([v, { op: "*" }, n(2), { op: "^" }, n(2)], of), 12);
});

test("a formula with ^ reads back from the spec, so its chart opens editable", () => {
  const tokens = parse_text("({now} / {then}) ^ (1 / 3) - 1", (k) => ({
    v: k,
  }));
  assert.ok(tokens);
  assert.equal(
    spec_text(tokens, (t) => t.v),
    "({now} / {then}) ^ (1 / 3) - 1"
  );
  assert.equal(
    unit_of(tokens, () => "currency"),
    "number"
  );
  const typed = read_typed("2^2", [], { final: true });
  assert.deepEqual(typed.tokens, [{ n: "2" }, { op: "^" }, { n: "2" }]);
});

test("a fraction shown as Percent reads as a percent; values in points keep them (ticket 215)", () => {
  const of = (t) => FORMATS[t.v] || "number";
  const tokens = (text) =>
    parse_text(text, (key) => (FORMATS[key] ? { v: key } : null));
  assert.equal(shown_times(tokens("{count} / {qty}"), "percent", of), 100);
  assert.equal(shown_times(tokens("{count} / {qty}"), "number", of), 1);
  assert.equal(shown_times(tokens("{rate} - 5"), "percent", of), 1);
});
