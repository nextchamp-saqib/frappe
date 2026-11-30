// node --test frappe/analytics/page/insights/builder_shell/item_summary.test.mjs

import assert from "node:assert/strict";
import { describe, test } from "node:test";

import {
  filter_summary,
  group_summary,
  parse_number,
  spoken,
  value_summary,
} from "./item_summary.js";

const inr = (v) => new Intl.NumberFormat("en-IN").format(v);

describe("a filter's value", () => {
  test("one or two names are listed", () => {
    assert.deepEqual(filter_summary(["Unpaid"]), { text: "Unpaid", more: 0 });
    assert.deepEqual(filter_summary(["Unpaid", "Overdue"]), {
      text: "Unpaid, Overdue",
      more: 0,
    });
  });

  test("more than two read the first two and a count kept apart", () => {
    assert.deepEqual(
      filter_summary([
        "Agra Builders",
        "Konark Facility Services",
        "Sunrise Cables",
      ]),
      {
        text: "Agra Builders, Konark Facility Services",
        more: 1,
      }
    );
  });

  test("a list left out reads not", () => {
    assert.deepEqual(filter_summary({ not: true, values: ["Cancelled"] }), {
      text: "not Cancelled",
      more: 0,
    });
  });

  test("a number reads its operator in words and the number with separators", () => {
    assert.deepEqual(
      filter_summary({ op: ">", value: 300000 }, { kind: "number", fmt: inr }),
      {
        text: "more than 3,00,000",
        more: 0,
        short: "over 3,00,000",
      }
    );
    // in fewer words, never in signs (critic 4 F-19); "at least" is short already
    const short = (op) =>
      filter_summary({ op, value: 5 }, { kind: "number" }).short;
    assert.deepEqual(["=", "!=", ">", "<", ">=", "<="].map(short), [
      "5",
      "not 5",
      "over 5",
      "under 5",
      null,
      null,
    ]);
    assert.deepEqual(
      filter_summary(
        { op: "between", value: 10, to: 20 },
        { kind: "number", fmt: inr }
      ),
      {
        text: "10 to 20",
        more: 0,
        short: "10–20",
      }
    );
  });

  test("a period reads as itself; nothing chosen reads nothing", () => {
    assert.deepEqual(filter_summary("This year", { kind: "date" }), {
      text: "This year",
      more: 0,
    });
    assert.deepEqual(filter_summary([]), { text: "", more: 0 });
    assert.deepEqual(filter_summary(null), { text: "", more: 0 });
  });

  test("the words go through translation", () => {
    const __ = (s, a = []) =>
      "«" + s.replace(/\{(\d)\}/g, (_, k) => a[k]) + "»";
    assert.equal(
      filter_summary({ op: ">=", value: 5 }, { kind: "number", __ }).text,
      "«at least» 5"
    );
  });
});

describe("a group's and a value's", () => {
  test("a group says its grain, or my order", () => {
    assert.equal(group_summary({ grain: "Month" }).text, "Month");
    assert.equal(group_summary({ order: "manual" }).text, "my order");
    assert.equal(group_summary({}).text, "");
  });

  test("a value says its unit", () => {
    assert.equal(
      value_summary({ unit: "company currency" }).text,
      "company currency"
    );
  });
});

describe("read aloud", () => {
  test("names the field, the value and the count", () => {
    assert.equal(
      spoken("Status", { text: "Unpaid", more: 0 }),
      "Status: Unpaid"
    );
    assert.equal(
      spoken("Customer", { text: "Agra, Konark", more: 2 }),
      "Customer: Agra, Konark and 2 more"
    );
    assert.equal(spoken("Status", { text: "", more: 0 }), "Status");
  });
});

describe("a number typed or pasted", () => {
  test("separators of any locale and a currency sign are read", () => {
    assert.equal(parse_number("3,00,000"), 300000);
    assert.equal(parse_number("1 250.5"), 1250.5);
    assert.equal(parse_number("₹ 42"), 42);
    assert.equal(parse_number("-7"), -7);
    assert.equal(parse_number(12), 12);
  });

  test("what is not a number is none", () => {
    assert.equal(parse_number(""), null);
    assert.equal(parse_number("abc"), null);
    assert.equal(parse_number("1.2.3"), null);
    assert.equal(parse_number(NaN), null);
  });
});
