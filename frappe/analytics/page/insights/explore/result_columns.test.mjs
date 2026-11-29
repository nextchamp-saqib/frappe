import { test } from "node:test";
import assert from "node:assert/strict";

import { format_period } from "../chart/chart_config.js";
import { list_columns, list_rows } from "./result_columns.js";

const COLUMNS = [
  { name: "posting_date", label: "Month", kind: "time", interval: "month" },
  {
    name: "assigned_to",
    label: "Assigned To",
    kind: "group",
    empty_label: "Not assigned",
  },
  { name: "currency", label: "Currency", kind: "group" },
  {
    name: "sum_total",
    label: "Total",
    kind: "metric",
    fieldtype: "Currency",
    currency_field: "currency",
  },
  {
    name: "count",
    label: "Count",
    kind: "metric",
    fieldtype: "Int",
    format: "Number",
  },
];

test("each column says how the list writes it", () => {
  const cols = list_columns(COLUMNS);
  assert.deepEqual(
    cols.map((c) => c.type),
    ["text", "text", "text", "currency", "count"]
  );
  assert.equal(cols[3].currency_key, "currency");
  assert.equal(cols[1].blank, "Not assigned");
  assert.equal(cols[2].blank, "Not Set");
});

test("a period reads as the axis reads it, an hour with its hour", () => {
  const rows = list_rows(COLUMNS, [["2026-11-01", null, "INR", 10, 2]], {
    locale: "en-GB",
  });
  assert.equal(rows[0].posting_date, "Nov 2026");
  assert.equal(rows[0].assigned_to, null);
  assert.equal(rows[0].sum_total, 10);
  const hourly = [
    { name: "creation", label: "Hour", kind: "time", interval: "hour" },
  ];
  assert.match(
    list_rows(hourly, [["2026-11-29 14:00:00"]], { locale: "en-GB" })[0]
      .creation,
    /14:00/
  );
});

test("a record's status and a Check read in words", () => {
  const cols = [
    { name: "docstatus", label: "Status", fieldtype: "Int" },
    { name: "is_return", label: "Is Return", fieldtype: "Check" },
  ];
  assert.deepEqual(
    list_rows(cols, [{ name: "X", docstatus: 1, is_return: 0 }])[0],
    {
      name: "X",
      docstatus: "Submitted",
      is_return: "No",
    }
  );
});

test("the latest of a date reads as a day, not a number", () => {
  const columns = [
    {
      name: "max_posting_date",
      label: "Latest Posting Date",
      kind: "metric",
      fieldtype: "Date",
    },
  ];
  assert.equal(list_columns(columns)[0].type, "date");
  const [row] = list_rows(columns, [["2026-11-03"]], {
    day: (v) => `day ${v}`,
  });
  assert.equal(row.max_posting_date, "day 2026-11-03");
});

test("a later step's period reads by the grain the step before grouped by, not by its values", () => {
  // two weeks a month apart, as a filter can leave them: still weeks
  const weeks = list_rows(
    [{ name: "period", label: "Week", fieldtype: "Date", interval: "week" }],
    [{ period: "2026-06-01" }, { period: "2026-07-06" }],
    { locale: "en-GB" }
  );
  assert.deepEqual(
    weeks.map((r) => r.period),
    ["2026-06-01", "2026-07-06"].map((v) =>
      format_period(v, "week", { locale: "en-GB" })
    )
  );
  // a grain no one gave is not guessed: the bucket's first day
  const unknown = list_rows(
    [{ name: "period", label: "Period", fieldtype: "Date" }],
    [{ period: "2026-06-01" }, { period: "2026-07-01" }],
    { locale: "en-GB" }
  );
  assert.equal(
    unknown[0].period,
    format_period("2026-06-01", "day", { locale: "en-GB" })
  );
});

test("a later step's month reads as a month", () => {
  const columns = [
    { name: "period", label: "Month", fieldtype: "Date", interval: "month" },
  ];
  const rows = list_rows(
    columns,
    [{ period: "2026-06-01" }, { period: "2026-07-01" }],
    {
      locale: "en-GB",
    }
  );
  assert.match(rows[0].period, /Jun 2026/);
  const dates = [
    { name: "posting_date", label: "Posting Date", fieldtype: "Date" },
  ];
  const days = list_rows(dates, [{ posting_date: "2026-06-01" }], {
    day: (v) => `day ${v}`,
  });
  assert.equal(days[0].posting_date, "day 2026-06-01");
});

test("two currency columns say whose currency each is", () => {
  const cur = (name) => ({
    name,
    label: "Currency",
    kind: "group",
    currency_group: true,
  });
  const amount = (name, label, field) => ({
    name,
    label,
    kind: "metric",
    format: "Currency",
    currency_field: field,
  });
  const columns = [
    { name: "customer", label: "Customer", kind: "group" },
    cur("company.default_currency"),
    cur("party_account_currency"),
    amount("net_sales", "Net Sales", "company.default_currency"),
    amount("outstanding", "Outstanding Amount", "party_account_currency"),
  ];
  assert.deepEqual(
    list_columns(columns).map((c) => c.label),
    [
      "Customer",
      "Currency of Net Sales",
      "Currency of Outstanding Amount",
      "Net Sales",
      "Outstanding Amount",
    ]
  );
  // one keeps its plain name
  assert.equal(list_columns(columns.slice(0, 2))[1].label, "Currency");
});

test("an amount in each company's currency writes each row in its company's", () => {
  const columns = [
    { name: "company", label: "Company", kind: "group", currency_group: true },
    {
      name: "net_sales",
      label: "Net Sales",
      kind: "metric",
      format: "Currency",
      currency_by: {
        field: "company",
        currencies: { "Kaveri Traders": "INR", "Harbor Supply": "USD" },
      },
    },
  ];
  const [, amount] = list_columns(columns);
  assert.equal(amount.type, "currency");
  const rows = list_rows(columns, [
    ["Harbor Supply", 10],
    ["Kaveri Traders", 20],
  ]);
  assert.deepEqual(
    rows.map((r) => r[amount.currency_key]),
    ["USD", "INR"]
  );
});
