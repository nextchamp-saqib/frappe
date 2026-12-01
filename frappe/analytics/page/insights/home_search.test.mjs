import { test } from "node:test";
import assert from "node:assert/strict";

import { find_doctypes } from "./doctype_groups.js";
import { home_options, home_placeholder, home_start } from "./home_search.js";

const groups = () => [
  {
    label: "Metrics",
    shown: 6,
    items: [
      {
        key: "metric:aiv",
        label: "Average Invoice Value",
        hint: "Metric of Sales Invoice",
        terms: "Net Sales divided by the number of invoices",
      },
      { key: "metric:ns", label: "Net Sales", hint: "Metric of Sales Invoice" },
      {
        key: "metric:mns",
        label: "Monthly Net Sales",
        hint: "Metric of Sales Invoice",
      },
    ],
  },
  {
    label: "Charts",
    shown: 6,
    items: [
      {
        key: "chart:ns",
        label: "Net Sales by Month",
        hint: "Bar",
        hint_searched: false,
      },
    ],
  },
];

test("the name as typed comes first, a name that only mentions it in its description last", () => {
  const keys = home_options(groups(), "Net Sales").map((o) => o.key);
  assert.deepEqual(keys, ["metric:ns", "metric:mns", "metric:aiv", "chart:ns"]);
});

test("the group of the name as typed leads; the highlight starts on it (critic 7 dashboards #18)", () => {
  const g = groups();
  g[1].items.push({ key: "chart:exact", label: "Sales", hint_searched: false });
  g[0].items = g[0].items.filter((it) => it.key !== "metric:ns");
  const options = home_options(g, "sales");
  assert.deepEqual(
    [...new Set(options.map((o) => o.group))],
    ["Charts", "Metrics"]
  );
  assert.equal(options[home_start(options, "sales")].key, "chart:exact");
  // a name that holds the words, wherever its group sits
  assert.equal(options[home_start(options, "net")].key, "chart:ns");
});

test("home finds a DocType as Explore's lists do: the ones worked with first (critic 5 B-4, C-9)", () => {
  const sources = {
    doctypes: [
      { name: "Invoice Discounting", module: "Accounts" },
      { name: "POS Invoice", module: "Accounts" },
      {
        name: "Purchase Invoice",
        module: "Accounts",
        description: "A bill from a supplier for what you bought",
      },
      {
        name: "Sales Invoice",
        module: "Accounts",
        reports: ["Sales Payment Summary"],
        description: "A bill to a customer for what you sold",
      },
      { name: "Sales Order", module: "Selling" },
      {
        name: "Payment Entry",
        module: "Accounts",
        description: "Money you received or paid, matched against invoices",
      },
      { name: "GL Entry", module: "Accounts", reports: ["General Ledger"] },
    ],
    often: ["Sales Invoice", "Sales Order"],
    used: ["Sales Invoice", "Sales Order", "Purchase Invoice"],
  };
  const names = (q) => find_doctypes(sources, q).map((d) => d.name);
  // a name that holds the word before a description that does, the ones worked with first
  assert.deepEqual(names("invoice"), [
    "Sales Invoice",
    "Purchase Invoice",
    "Invoice Discounting",
    "POS Invoice",
    "Payment Entry",
  ]);
  assert.deepEqual(names("orders"), ["Sales Order"]);
  assert.deepEqual(names("payments"), ["Payment Entry"]);
  assert.deepEqual(names("general ledger"), ["GL Entry"]);
  assert.deepEqual(names("bill"), ["Sales Invoice", "Purchase Invoice"]);
  // the name as typed first, whoever uses what
  assert.deepEqual(names("pos invoice")[0], "POS Invoice");
});

test("each group keeps its count after ranking, so the best rows are the ones kept", () => {
  const g = [
    {
      label: "Charts",
      shown: 1,
      items: [
        { key: "a", label: "Gross and Net Sales" },
        { key: "b", label: "Net Sales" },
      ],
    },
  ];
  assert.deepEqual(
    home_options(g, "net sales").map((o) => o.key),
    ["b"]
  );
});

test("home's box names its four groups where they fit, and a short whole form on a phone (critic 6 #21)", () => {
  const wide = home_placeholder(false);
  for (const word of ["DocType", "dashboard", "metric", "chart"])
    assert.ok(wide.includes(word), word);
  const phone = home_placeholder(true);
  // the box at 360 holds 236px of 16px Inter, about 30 letters; the four groups take 42
  assert.ok(phone.length <= 30, phone);
  assert.ok(!phone.endsWith("…"), "a whole phrase, not one that reads as cut");
  // it names what it lists first, in the order it lists them (critic 7 #28)
  assert.ok(
    phone.indexOf("DocType") >= 0 &&
      phone.indexOf("DocType") < phone.indexOf("metric"),
    phone
  );
});
