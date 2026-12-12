// node --test frappe/public/js/frappe/ui/island/analytics/chart_config.test.mjs

import assert from "node:assert/strict";
import { describe, test } from "node:test";

import {
  axes_of,
  chart_config,
  day_ticks,
  limited_note,
  MAX_ACROSS_CELLS,
  MAX_SERIES,
  MAX_CATEGORIES,
  goes_across,
  result_note,
  convert_note,
  convert_words,
  DEFAULT_SLICES,
  format_period,
  point_for_event,
  range_axis,
  shade_of,
  sort_rows,
  time_grain,
  series_color,
} from "./chart_config.js";

const MONTH = {
  name: "period",
  label: "Month",
  kind: "time",
  fieldtype: "Date",
};
const GROUP = {
  name: "customer_group",
  label: "Customer Group",
  kind: "group",
  fieldtype: "Link",
};
const SALES = {
  name: "Net Sales",
  label: "Net Sales",
  kind: "metric",
  fieldtype: "Currency",
  format: "Currency",
  precision: 2,
};
const COUNT = {
  name: "Invoices",
  label: "Invoices",
  kind: "metric",
  fieldtype: "Int",
  format: "Number",
};
// the fixtures' "to date" is 24 Nov 2026
const ENV = { locale: "en-US", currency: "USD", today: "2026-11-24" };

const monthly = [
  ["2026-03-01", 300, 3],
  ["2026-01-01", 100, 1],
  ["2026-02-01", 200, 2],
];

describe("axis charts", () => {
  test("a line on the second axis is drawn as every line: among bars as among lines", () => {
    const line = chart_config("Line", [MONTH, SALES, COUNT], monthly, {}, ENV);
    const lines = line.component_props.seriesConfig;
    assert.equal(lines["Invoices"].type, "line");
    assert.equal(
      Boolean(lines["Invoices"].showDataPoints),
      Boolean(lines["Net Sales"].showDataPoints)
    );
    const bar = chart_config("Bar", [MONTH, SALES, COUNT], monthly, {}, ENV);
    const among_bars = bar.component_props.seriesConfig["Invoices"];
    assert.equal(among_bars.type, "line");
    assert.equal(
      Boolean(among_bars.showDataPoints),
      Boolean(lines["Invoices"].showDataPoints)
    );
    // a line the person picks on a Bar chart is the same line
    const picked = chart_config(
      "Bar",
      [MONTH, SALES, COUNT],
      monthly,
      { series: { Invoices: { type: "line" } } },
      ENV
    );
    assert.equal(
      Boolean(picked.component_props.seriesConfig["Invoices"].showDataPoints),
      Boolean(among_bars.showDataPoints)
    );
  });

  test("ticket 220 L6: a percent beside counts ends its axis at 100% when its values fit", () => {
    const SHARE = {
      name: "share",
      label: "Active %",
      kind: "metric",
      fieldtype: "Percent",
      format: "Percent",
      precision: 2,
    };
    const rows = [
      ["2026-01-01", 102, 64.71],
      ["2026-02-01", 180, 71.19],
    ];
    const props = chart_config(
      "Bar",
      [MONTH, COUNT, SHARE],
      rows,
      {},
      ENV
    ).component_props;
    assert.deepEqual(props.y2, ["share"]);
    assert.deepEqual([props.y2Axis.min, props.y2Axis.max], [0, 100]);
    const past = chart_config(
      "Bar",
      [MONTH, COUNT, SHARE],
      [["2026-01-01", 1, 140]],
      {},
      ENV
    );
    assert.equal(past.component_props.y2Axis.max, undefined);
    // small shares keep an axis that shows them (220's review)
    const small = chart_config(
      "Bar",
      [MONTH, COUNT, SHARE],
      [
        ["2026-01-01", 10, 2.5],
        ["2026-02-01", 12, 4.1],
      ],
      {},
      ENV
    );
    assert.equal(small.component_props.y2Axis.max, undefined);
  });

  test("a time column is the x axis, read oldest first, and each metric is a series", () => {
    const config = chart_config(
      "Line",
      [MONTH, SALES, COUNT],
      monthly,
      {},
      ENV
    );
    const props = config.component_props;
    assert.equal(config.type, "line");
    assert.equal(props.x, "period");
    // a count beside an amount reads on an axis of its own
    assert.deepEqual(props.y, ["Net Sales"]);
    assert.deepEqual(props.y2, ["Invoices"]);
    assert.deepEqual(
      props.data.map((r) => r.period),
      ["2026-01-01", "2026-02-01", "2026-03-01"]
    );
    assert.equal(props.seriesConfig["Net Sales"].format(1234.5), "$1,234.50");
    assert.equal(props.seriesConfig["Invoices"].format(12), "12");
  });

  test("a split of more series than a chart tells apart draws the largest, the rest summed as Others (ticket 211)", () => {
    const BILL = {
      name: "bill",
      label: "Bill",
      kind: "group",
      fieldtype: "Data",
    };
    const COUNT_ = { name: "n", label: "N", kind: "metric", fieldtype: "Int" };
    // 60 accounts, one bill each, and a second bill of account 0 beside bill 1's account 1
    const rows = Array.from({ length: 60 }, (_, i) => [
      `B${i}`,
      `A${i}`,
      i + 1,
    ]);
    rows.push(["B1", "A0", 1]);
    const config = chart_config(
      "Bar",
      [BILL, { ...GROUP, name: "account" }, COUNT_],
      rows,
      {},
      ENV
    );
    const props = config.component_props;
    const series = new Set(props.data.map((r) => r.__series));
    assert.equal(series.size, MAX_SERIES + 1);
    assert.ok(
      series.has("__others__") && series.has("A59") && !series.has("A2")
    );
    // each bill's Others is the sum of the series cut there; none where none was
    const others = Object.fromEntries(
      props.data
        .filter((r) => r.__series === "__others__")
        .map((r) => [r.bill, r.n])
    );
    assert.deepEqual(others, {
      B0: 1,
      B1: 3,
      ...Object.fromEntries(
        [...Array(10).keys()].slice(2).map((i) => [`B${i}`, i + 1])
      ),
    });
    assert.equal(Object.keys(config.meta.split_values).length, MAX_SERIES);
    assert.match(
      config.notes.join(" "),
      /60 groups: the largest 50 are drawn, the rest as Others/
    );
    // an average of the rest is no sum of their averages: the rest are left out, and said so
    const AVG = {
      name: "avg",
      label: "Avg",
      kind: "metric",
      fieldtype: "Float",
      aggregate: "avg",
    };
    const avg = chart_config(
      "Bar",
      [BILL, { ...GROUP, name: "account" }, AVG],
      rows,
      {},
      ENV
    );
    assert.ok(
      !avg.component_props.data.some((r) => r.__series === "__others__")
    );
    assert.match(
      avg.notes.join(" "),
      /the largest 50 are drawn. The rest are in the table/
    );
    // a number the person set is theirs: frappe-ui caps it
    const own = chart_config(
      "Bar",
      [BILL, { ...GROUP, name: "account" }, COUNT_],
      rows,
      { max_series: 5 },
      ENV
    );
    assert.equal(
      new Set(own.component_props.data.map((r) => r.__series)).size,
      60
    );
    assert.equal(own.component_props.maxSeries, 6);
  });

  test("more categories than an axis shows are a table, and say so (ticket 211)", () => {
    const BILL = {
      name: "bill",
      label: "Bill",
      kind: "group",
      fieldtype: "Data",
    };
    const COUNT_ = { name: "n", label: "N", kind: "metric", fieldtype: "Int" };
    const rows = (n) => Array.from({ length: n }, (_, i) => [`B${i}`, 1]);
    assert.notEqual(
      chart_config("Bar", [BILL, COUNT_], rows(MAX_CATEGORIES), {}, ENV).type,
      "table"
    );
    const many = chart_config(
      "Bar",
      [BILL, COUNT_],
      rows(MAX_CATEGORIES + 1),
      {},
      ENV
    );
    assert.equal(many.type, "table");
    assert.match(
      many.notes[0],
      /10,001 groups are too many for a chart: they show as a table/
    );
  });

  test("time and a group: the group splits the one metric into series", () => {
    const rows = [
      ["2026-01-01", "Commercial", 10],
      ["2026-01-01", null, 5],
    ];
    const config = chart_config(
      "Bar",
      [MONTH, GROUP, SALES],
      rows,
      { stacked: true, max_series: 5 },
      ENV
    );
    const props = config.component_props;
    assert.equal(props.x, "period");
    assert.equal(props.y, "Net Sales");
    assert.equal(props.splitBy, "__series");
    assert.equal(props.palette, "categorical");
    assert.equal(props.stacked, true);
    assert.equal(props.maxSeries, 6);
    assert.deepEqual(
      props.data.map((r) => r.__series),
      ["Commercial", "Not Set"]
    );
  });

  test("no time: the group is the category axis, and Row draws it horizontally", () => {
    const config = chart_config(
      "Row",
      [GROUP, SALES],
      [
        ["Retail", 4],
        ["Commercial", 9],
      ],
      {},
      ENV
    );
    assert.equal(config.component_props.x, "customer_group");
    assert.equal(config.component_props.horizontal, true);
  });

  test("Y-Min starts the value axis; zero is a minimum, an empty value is none", () => {
    const at = (y_min) =>
      chart_config("Bar", [MONTH, COUNT], monthly, { y_min }, ENV)
        .component_props.yAxis.min;
    assert.equal(at(50), 50);
    assert.equal(at("0"), 0);
    assert.equal(at(""), undefined);
    assert.equal(at(null), undefined);
  });

  test("a click gives back the time, the group values and the metric", () => {
    const rows = [["2026-01-01", "Commercial", 10]];
    const config = chart_config("Bar", [MONTH, GROUP, SALES], rows, {}, ENV);
    const row = config.component_props.data[0];
    assert.deepEqual(
      point_for_event(config, { name: "Commercial", value: 10, row }),
      {
        metric: "Net Sales",
        time: "2026-01-01",
        group: { customer_group: "Commercial" },
        value: 10,
      }
    );

    const wide = chart_config("Line", [MONTH, SALES, COUNT], monthly, {}, ENV);
    const point = point_for_event(wide, {
      name: "Invoices",
      value: 1,
      row: wide.component_props.data[0],
    });
    assert.equal(point.metric, "Invoices");
    assert.equal(point.time, "2026-01-01");
  });

  test("a null group reads as Not Set and drills as null", () => {
    const config = chart_config("Bar", [GROUP, SALES], [[null, 4]], {}, ENV);
    const row = config.component_props.data[0];
    assert.equal(row.customer_group, "Not Set");
    assert.deepEqual(
      point_for_event(config, { name: "Net Sales", value: 4, row }).group,
      {
        customer_group: null,
      }
    );
  });
});

describe("Number", () => {
  test("with a time column: the last period, its change on the one before, and a trend", () => {
    const config = chart_config(
      "Number",
      [MONTH, SALES],
      monthly.map(([p, s]) => [p, s]),
      {},
      ENV
    );
    // the one number card's figures (number_figures.js), as every screen draws a Number
    assert.deepEqual(
      config.figures.map((f) => f.value),
      [300]
    );
    assert.equal(config.delta.value, 50);
    assert.equal(config.delta.unit, "%");
    assert.equal(config.period, "Mar 2026");
    assert.equal(config.delta.caption, "vs Feb 2026");
    assert.equal(config.meta.last_time, "2026-03-01");
  });

  test("over a group: a sum adds up and says so; a value that does not add up is refused", () => {
    const rows = [
      ["A", 1200000],
      ["B", 300000],
    ];
    const sum = { ...SALES, aggregate: "sum" };
    const config = chart_config("Number", [GROUP, sum], rows, {}, ENV);
    assert.deepEqual(
      config.figures.map((f) => f.value),
      [1500000]
    );
    assert.deepEqual(config.notes, [
      "A number adds up every group: Customer Group not shown.",
    ]);
    // an average of each group added up is no average (critic 5 C-1)
    const avg = chart_config(
      "Number",
      [GROUP, { ...SALES, aggregate: "avg" }],
      rows,
      {},
      ENV
    );
    assert.deepEqual(avg.figures, []);
    assert.equal(avg.empty, true);
    assert.equal(
      avg.empty_message,
      "A number cannot add up Net Sales over every Customer Group: show it as a table, or take Customer Group out of Group By"
    );
  });

  test("a percent metric prints as one and changes in points", () => {
    const rate = {
      name: "Rate",
      kind: "metric",
      format: "Percent",
      precision: 1,
    };
    const config = chart_config(
      "Number",
      [MONTH, rate],
      [
        ["2026-01-01", 40],
        ["2026-02-01", 42.5],
      ],
      {},
      ENV
    );
    assert.equal(config.figures[0].type, "percent");
    assert.equal(config.delta.value, 2.5);
    assert.equal(config.delta.unit, " pts");
  });

  test("a change only against a period the result read", () => {
    const sum = { ...SALES, aggregate: "sum" };
    const rows = [["2026-11-01", 300]];
    // October was read and had nothing: from nothing, in the value's unit
    assert.equal(
      chart_config("Number", [MONTH, sum], rows, {}, ENV).delta.value,
      300
    );
    // October was not read: no change
    const covers = { from: "2026-11-01", end: "2026-11-30" };
    assert.equal(
      chart_config("Number", [MONTH, sum], rows, {}, { ...ENV, covers }).delta,
      null
    );
  });

  test("no rows is empty", () => {
    assert.equal(chart_config("Number", [SALES], [], {}, ENV).empty, true);
  });
});

describe("Donut", () => {
  test("a pie over two currencies is the table: its slices would add ₹ and $", () => {
    const COMPANY = {
      name: "company",
      label: "Company",
      kind: "group",
      currency_group: true,
      currency_apart: true,
    };
    const BY = {
      ...SALES,
      currency_by: {
        field: "company",
        currencies: { "Harbor Supply": "USD", "Kaveri Traders": "INR" },
      },
      currencies: ["INR", "USD"],
    };
    const config = chart_config(
      "Donut",
      [GROUP, COMPANY, BY],
      [
        ["Commercial", "Harbor Supply", 7774768.44],
        ["Commercial", "Kaveri Traders", 278500234.8],
      ],
      {},
      ENV
    );
    assert.equal(config.type, "table");
    assert.match(config.notes[0], /₹ and \$/);
  });
  test("one slice per group, Others after the limit", () => {
    const config = chart_config(
      "Donut",
      [GROUP, SALES],
      [
        ["A", 1],
        ["B", 2],
        ["A", 3],
      ],
      { max_series: 4 },
      ENV
    );
    const props = config.component_props;
    assert.deepEqual(props.data, [
      { category: "A", value: 4 },
      { category: "B", value: 2 },
    ]);
    assert.equal(props.maxSlices, 5);
    assert.deepEqual(point_for_event(config, { name: "B", value: 2 }).group, {
      customer_group: "B",
    });
    assert.equal(point_for_event(config, { name: "__others__" }).others, true);
  });

  test("the rest the engine made one row, Other (ticket 130), is not folded again", () => {
    const rows = Array.from({ length: 12 }, (_, k) => [
      `C${k}`,
      100 - k,
    ]).concat([["Other", 5]]);
    const props = chart_config(
      "Donut",
      [{ ...GROUP, other: "Other" }, SALES],
      rows,
      { max_series: 4 },
      ENV
    ).component_props;
    assert.equal(props.data.length, 13);
    assert.ok(props.maxSlices > 13);
  });

  test("with no limit set, the default it draws is the one its Slices item names", () => {
    const rows = Array.from({ length: 66 }, (_, k) => [`C${k}`, k + 1]);
    const props = chart_config(
      "Donut",
      [GROUP, SALES],
      rows,
      {},
      ENV
    ).component_props;
    assert.equal(props.maxSlices, DEFAULT_SLICES + 1);
  });

  test("the centre reads in full below a lakh, as the table does", () => {
    const COUNT = {
      name: "count",
      label: "Count",
      kind: "metric",
      fieldtype: "Int",
    };
    const props = chart_config(
      "Donut",
      [GROUP, COUNT],
      [
        ["A", 1000],
        ["B", 688],
      ],
      {},
      ENV
    ).component_props;
    assert.equal(props.format(1688), "1,688");
  });

  test("the slices go in the result's order: the engine's Other last, as the table lists it", () => {
    const props = chart_config(
      "Donut",
      [{ ...GROUP, other: "Other" }, SALES],
      [
        ["A", 30],
        ["B", 20],
        ["Other", 900],
      ],
      {},
      ENV
    ).component_props;
    assert.equal(props.order, "rows");
    assert.deepEqual(
      props.data.map((d) => d.category),
      ["A", "B", "Other"]
    );
  });
});

describe("Table", () => {
  test("shares of one total total 100%; shares of each period's total say none", () => {
    const SHARE = {
      name: "share",
      label: "% of total",
      kind: "metric",
      fieldtype: "Percent",
      format: "Percent",
      aggregate: null,
      show_as: "share_of_total",
    };
    const whole = chart_config(
      "Table",
      [GROUP, COUNT, SHARE],
      [
        ["A", 13, 100 * (13 / 630)],
        ["B", 617, 100 * (617 / 630)],
      ],
      {},
      ENV
    );
    assert.deepEqual(whole.table.totals, { Invoices: 630, share: 100 });
    const each = chart_config(
      "Table",
      [MONTH, GROUP, SHARE],
      [
        ["2026-01-01", "A", 40],
        ["2026-01-01", "B", 60],
        ["2026-02-01", "A", 100],
      ],
      {},
      ENV
    );
    assert.equal(each.table.totals, null);
  });

  test("a period the range cuts says its days, as on a chart's axis (ticket 215)", () => {
    const partial = {
      last: { period: "2026-11-01", to: "2026-11-24" },
      first: { period: "2026-08-01", from: "2026-08-26" },
    };
    const config = chart_config(
      "Table",
      [{ ...MONTH, interval: "month" }, SALES],
      [
        ["2026-08-01", 0],
        ["2026-09-01", 2],
        ["2026-11-01", 3],
      ],
      {},
      { ...ENV, partial }
    );
    const time = config.table.columns.find((c) => c.kind === "time");
    assert.match(time.format("2026-08-01"), /from Aug 26/);
    assert.doesNotMatch(time.format("2026-09-01"), /\(/);
    assert.match(time.format("2026-11-01"), /to date/);
  });

  test("every column, metric totals, and sorting", () => {
    const config = chart_config(
      "Table",
      [GROUP, SALES, COUNT],
      [
        ["A", 1, 1],
        ["B", 3, 2],
      ],
      {},
      ENV
    );
    assert.deepEqual(config.table.totals, { "Net Sales": 4, Invoices: 3 });
    assert.deepEqual(
      sort_rows(config.table.rows, "Net Sales", "desc").map(
        (r) => r.customer_group
      ),
      ["B", "A"]
    );
    assert.equal(config.table.columns[1].align, "end");
  });

  test("an average gets no total, a count does", () => {
    const average = {
      name: "Average Days",
      kind: "metric",
      fieldtype: "Float",
      aggregate: "avg",
    };
    const count = { ...COUNT, aggregate: "count" };
    const config = chart_config(
      "Table",
      [GROUP, average, count],
      [
        ["A", 10, 1],
        ["B", 30, 2],
      ],
      {},
      ENV
    );
    assert.deepEqual(config.table.totals, { Invoices: 3 });
  });
});

describe("periods", () => {
  test("the grain comes from the spacing", () => {
    assert.equal(time_grain(["2026-01-01", "2026-02-01"]), "month");
    assert.equal(time_grain(["2026-01-01", "2026-04-01"]), "quarter");
    assert.equal(time_grain(["2025-01-01", "2026-01-01"]), "year");
    assert.equal(time_grain(["2026-01-05", "2026-01-12"]), "week");
    assert.equal(format_period("2026-10-01", "quarter"), "Q4 2026");
  });

  test("an hourly bucket keeps its hour", () => {
    assert.equal(
      time_grain(["2026-11-29 13:00:00", "2026-11-29 14:00:00"]),
      "hour"
    );
    assert.equal(
      time_grain(["2026-11-29 00:00:00", "2026-11-30 00:00:00"]),
      "day"
    );
    assert.match(
      format_period("2026-11-29 14:00:00", "hour", { locale: "en-GB" }),
      /29 Nov.*14:00/
    );
  });

  test("an empty group reads as its column names it", () => {
    const config = chart_config(
      "Bar",
      [
        {
          name: "assigned_to",
          label: "Assigned To",
          kind: "group",
          empty_label: "Not assigned",
        },
        { name: "count", label: "Count", kind: "metric", fieldtype: "Int" },
      ],
      [
        ["a@example.com", 2],
        [null, 3],
      ],
      {},
      ENV
    );
    assert.ok(JSON.stringify(config).includes("Not assigned"));
    assert.ok(!JSON.stringify(config).includes("Not Set"));
  });

  test("an unknown chart type throws", () => {
    assert.throws(() => chart_config("Pie", [], []), /Unknown chart type Pie/);
  });
});

describe("amounts of several currencies (ticket 80): one number each, never their sum", () => {
  const CURRENCY = {
    name: "company.default_currency",
    label: "Currency",
    kind: "group",
    fieldtype: "Link",
    currency_group: true,
  };
  const MONTH = {
    name: "period",
    label: "Month",
    kind: "time",
    fieldtype: "Date",
  };
  const PER = {
    ...SALES,
    currency_field: CURRENCY.name,
    currencies: ["INR", "USD"],
  };

  test("a Number reads one value per currency, each in its own", () => {
    const config = chart_config(
      "Number",
      [CURRENCY, PER],
      [
        ["USD", 120],
        ["INR", 5000],
      ],
      {},
      ENV
    );
    assert.deepEqual(
      config.figures.map((f) => [f.currency, f.value]),
      [
        ["INR", 5000],
        ["USD", 120],
      ]
    );
  });

  test("a Number over months reads the last month's, per currency", () => {
    const config = chart_config(
      "Number",
      [MONTH, CURRENCY, PER],
      [
        ["2026-10-01", "INR", 1],
        ["2026-11-01", "INR", 5000],
        ["2026-11-01", "USD", 120],
      ],
      {},
      ENV
    );
    assert.deepEqual(
      config.figures.map((f) => [f.currency, f.value]),
      [
        ["INR", 5000],
        ["USD", 120],
      ]
    );
    // two currencies have no one change
    assert.equal(config.delta, null);
  });

  test("bars by month of two currencies: a series each, each on its own axis in its currency", () => {
    const config = chart_config(
      "Bar",
      [MONTH, CURRENCY, PER],
      [
        ["2026-11-01", "INR", 5000],
        ["2026-11-01", "USD", 120],
        ["2026-10-01", "INR", 4000],
      ],
      {},
      ENV
    );
    const props = config.component_props;
    assert.equal(props.x, "period");
    assert.equal(props.splitBy, undefined);
    assert.deepEqual(props.y, ["₹"]);
    assert.deepEqual(props.y2, ["$"]);
    assert.deepEqual(props.data, [
      { period: "2026-10-01", "₹": 4000 },
      { period: "2026-11-01", "₹": 5000, $: 120 },
    ]);
    assert.equal(props.seriesConfig["₹"].format(5000), "₹5,000.00");
    assert.equal(props.seriesConfig["$"].format(120), "$120.00");
    assert.match(props.yAxis.format(5000), /₹/);
    assert.match(props.y2Axis.format(120), /\$/);
    assert.equal(props.yAxis.title, "₹");
    assert.equal(props.y2Axis.title, "$");
    // a click still names the currency of its series
    const point = point_for_event(config, {
      name: "$",
      row: props.data[1],
      value: 120,
    });
    assert.deepEqual(point.group, { "company.default_currency": "USD" });
    assert.equal(point.time, "2026-11-01");
  });

  test("a split by a group and two currencies puts each currency's series on its axis", () => {
    const TERRITORY = { ...GROUP, name: "territory", label: "Territory" };
    const config = chart_config(
      "Line",
      [MONTH, TERRITORY, CURRENCY, PER],
      [
        ["2026-11-01", "North", "INR", 5000],
        ["2026-11-01", "South", "INR", 3000],
        ["2026-11-01", "West", "USD", 120],
      ],
      {},
      ENV
    );
    const props = config.component_props;
    assert.deepEqual(props.y, ["North · ₹", "South · ₹"]);
    assert.deepEqual(props.y2, ["West · $"]);
  });

  test("a chart that cannot give each currency its own axis is drawn as the table", () => {
    // the person grouped by currency first: it is the x axis, and no series has one currency
    const PICKED = { ...CURRENCY, currency_group: undefined };
    const rows = [
      ["INR", "Retail", 5000],
      ["USD", "Retail", 120],
      ["USD", "Trade", 90],
    ];
    const on_x = chart_config("Bar", [PICKED, GROUP, PER], rows, {}, ENV);
    assert.equal(on_x.type, "table");
    assert.match(on_x.notes[0], /₹ and \$/);
    // split by currency: an axis each
    const by_group = rows.map(([currency, group, value]) => [
      group,
      currency,
      value,
    ]);
    const split = chart_config(
      "Bar",
      [GROUP, CURRENCY, PER],
      by_group,
      {},
      ENV
    );
    assert.equal(split.type, "bar");
    assert.deepEqual(split.component_props.y, ["₹"]);
    assert.deepEqual(split.component_props.y2, ["$"]);
    // a row chart has one value axis
    assert.equal(
      chart_config("Row", [GROUP, CURRENCY, PER], by_group, {}, ENV).type,
      "table"
    );
  });

  test("three currencies are drawn as the table, each row in its own", () => {
    const config = chart_config(
      "Bar",
      [MONTH, CURRENCY, PER],
      [
        ["2026-11-01", "INR", 5000],
        ["2026-11-01", "USD", 120],
        ["2026-11-01", "EUR", 90],
      ],
      {},
      ENV
    );
    assert.equal(config.type, "table");
    assert.match(config.notes[0], /€, ₹, and \$/);
    const amount = config.table.columns.find((c) => c.name === PER.name);
    assert.equal(amount.format(5000, { [CURRENCY.name]: "INR" }), "₹5,000.00");
  });

  test("stacked bars of several currencies are not stacked, and none fold into Others", () => {
    const config = chart_config(
      "Bar",
      [MONTH, CURRENCY, PER],
      [
        ["2026-11-01", "INR", 5000],
        ["2026-11-01", "USD", 120],
      ],
      { stacked: true, max_series: 1 },
      ENV
    );
    const props = config.component_props;
    assert.equal(props.stacked, undefined);
    assert.equal(props.maxSeries, undefined);
  });

  test("a group the person picked keeps the axis; the currency splits it", () => {
    const config = chart_config(
      "Bar",
      [CURRENCY, GROUP, PER],
      [
        ["INR", "Retail", 5000],
        ["USD", "Retail", 120],
      ],
      {},
      ENV
    );
    assert.equal(config.component_props.x, "customer_group");
  });

  test("a table prints each row in its currency and adds no total across them", () => {
    const config = chart_config(
      "Table",
      [CURRENCY, PER],
      [
        ["INR", 5000],
        ["USD", 120],
      ],
      {},
      ENV
    );
    const column = config.table.columns.find((c) => c.name === "Net Sales");
    assert.equal(column.format(120, config.table.rows[1]), "$120.00");
    assert.equal(column.format(5000, config.table.rows[0]), "₹5,000.00");
    assert.equal(config.table.totals?.["Net Sales"], undefined);
  });

  test("a top N over two currencies: no column says Currency twice, and each amount totals per currency", () => {
    const PARTY = {
      name: "party_account_currency",
      label: "Currency",
      kind: "group",
      fieldtype: "Link",
      currency_group: true,
    };
    const OWED = {
      ...SALES,
      name: "Outstanding",
      label: "Outstanding",
      currency_field: PARTY.name,
    };
    const config = chart_config(
      "Table",
      [GROUP, CURRENCY, PARTY, PER, COUNT, OWED],
      [
        ["Retail", "INR", "INR", 5000, 3, 100],
        ["Retail", "USD", "USD", 120, 2, 20],
        ["Gulf", "INR", "USD", 80, 1, 0],
      ],
      {},
      ENV
    );
    // each amount prints its own currency: of the columns that only say it, the one that tells
    // Retail's two rows apart is drawn (210's review), the other not
    assert.deepEqual(
      config.table.columns.map((c) => c.name),
      [
        "customer_group",
        "company.default_currency",
        "Net Sales",
        "Invoices",
        "Outstanding",
      ]
    );
    // a reader of one currency (the engine sends the amounts in it, its groups kept apart): the
    // columns that only say it are not drawn either
    const APART = (c) => ({
      ...c,
      currency_group: undefined,
      currency_apart: true,
    });
    const IN_INR = (m) => ({
      ...m,
      currency_field: undefined,
      currency: "INR",
    });
    const reader = chart_config(
      "Table",
      [GROUP, APART(CURRENCY), APART(PARTY), IN_INR(PER), COUNT, IN_INR(OWED)],
      [["Retail", "INR", "INR", 5000, 3, 100]],
      {},
      ENV
    );
    assert.deepEqual(
      reader.table.columns.map((c) => c.name),
      ["customer_group", "Net Sales", "Invoices", "Outstanding"]
    );
    const one = chart_config(
      "Table",
      [GROUP, CURRENCY, PARTY, PER, COUNT, OWED],
      [
        ["Retail", "INR", "INR", 5000, 3, 100],
        ["Gulf", "INR", "INR", 80, 1, 0],
      ],
      {},
      ENV
    );
    assert.deepEqual(
      one.table.columns.map((c) => c.name),
      ["customer_group", "Net Sales", "Invoices", "Outstanding"]
    );
    assert.equal(config.table.totals.Invoices, 6);
    assert.equal(config.table.totals["Net Sales"], undefined);
    assert.deepEqual(config.table.total_texts["Net Sales"], [
      "₹5,080.00",
      "$120.00",
    ]);
    assert.deepEqual(config.table.total_texts.Outstanding, [
      "₹100.00",
      "$20.00",
    ]);
  });

  test("a donut of several currencies is drawn as the table, which adds nothing across them", () => {
    const config = chart_config(
      "Donut",
      [CURRENCY, PER],
      [
        ["INR", 5000],
        ["USD", 120],
      ],
      {},
      ENV
    );
    assert.equal(config.type, "table");
    assert.match(config.notes[0], /₹ and \$/);
    assert.equal(config.table.totals, null);
  });

  test("a currency is a unit: two values over ₹ and $ take an axis per currency, and a count is a third", () => {
    const ORDERS = { ...PER, name: "orders", label: "Order Value" };
    const config = chart_config(
      "Bar",
      [MONTH, CURRENCY, PER, ORDERS, COUNT],
      [
        ["2026-10-01", "INR", 5000, 6000, 4],
        ["2026-10-01", "USD", 120, 130, 2],
      ],
      {},
      ENV
    );
    const props = config.component_props;
    assert.equal(config.type, "bar");
    assert.deepEqual(props.y, ["Net Sales · ₹", "Order Value · ₹"]);
    assert.deepEqual(props.y2, ["Net Sales · $", "Order Value · $"]);
    assert.equal(props.yAxis.title, "₹");
    assert.equal(props.y2Axis.title, "$");
    assert.deepEqual(props.data, [
      {
        period: "2026-10-01",
        "Net Sales · ₹": 5000,
        "Order Value · ₹": 6000,
        "Net Sales · $": 120,
        "Order Value · $": 130,
      },
    ]);
    assert.match(props.seriesConfig["Order Value · $"].format(130), /\$130/);
    assert.match(props.seriesConfig["Order Value · ₹"].format(6000), /₹/);
    assert.deepEqual(config.notes, [
      "Invoices is not drawn: a chart shows two units. It is in the table.",
    ]);
    // a click on a series is its value and its group
    const point = point_for_event(config, {
      name: "Order Value · $",
      row: props.data[0],
    });
    assert.equal(point.metric, "orders");
    assert.deepEqual(point.group, { "company.default_currency": "USD" });
    // two values of one name are told apart by their keys
    const twin = chart_config(
      "Bar",
      [MONTH, CURRENCY, PER, { ...ORDERS, label: PER.label }],
      [["2026-10-01", "INR", 5000, 6000]],
      {},
      ENV
    ).component_props;
    assert.equal(new Set(twin.y).size, 2);
  });

  test("a month per currency in a table says each row's currency (210's review)", () => {
    const AMOUNT = {
      ...SALES,
      label: "Amount",
      currency_field: "currency",
      currencies: ["EUR", "GBP", "INR"],
    };
    const CUR = {
      name: "currency",
      label: "Currency",
      kind: "group",
      fieldtype: "Data",
      currency_group: true,
      currency_apart: true,
    };
    const config = chart_config(
      "Bar",
      [MONTH, CUR, AMOUNT],
      [
        ["2026-01-01", "EUR", 10],
        ["2026-01-01", "GBP", 20],
        ["2026-01-01", "INR", 30],
      ],
      {},
      ENV
    );
    assert.equal(config.type, "table");
    assert.deepEqual(
      config.table.columns.map((c) => c.name),
      ["period", "currency", SALES.name]
    );
    // one row a month: the amounts print their currency, and no column repeats it
    const one = chart_config(
      "Table",
      [MONTH, CUR, AMOUNT],
      [
        ["2026-01-01", "EUR", 10],
        ["2026-02-01", "GBP", 20],
      ],
      {},
      ENV
    );
    assert.deepEqual(
      one.table.columns.map((c) => c.name),
      ["period", SALES.name]
    );
  });

  test("each company's amounts are in its own currency, on an axis of its own", () => {
    const COMPANY = {
      name: "company",
      label: "Company",
      kind: "group",
      fieldtype: "Link",
      currency_group: true,
    };
    const BY = {
      ...SALES,
      currency_by: {
        field: "company",
        currencies: { "Harbor Supply": "USD", "Kaveri Traders": "INR" },
      },
      currencies: ["INR", "USD"],
    };
    const rows = [
      ["2026-10-01", "Harbor Supply", 120],
      ["2026-10-01", "Kaveri Traders", 5000],
      ["2026-11-01", "Harbor Supply", 130],
      ["2026-11-01", "Kaveri Traders", 6000],
    ];
    const props = chart_config(
      "Line",
      [MONTH, COMPANY, BY],
      rows,
      {},
      ENV
    ).component_props;
    assert.deepEqual(props.y, ["Kaveri Traders"]);
    assert.deepEqual(props.y2, ["Harbor Supply"]);
    assert.match(props.yAxis.format(6000), /₹/);
    assert.match(props.y2Axis.format(130), /\$/);
    const table = chart_config(
      "Table",
      [MONTH, COMPANY, BY],
      rows,
      {},
      ENV
    ).table;
    assert.equal(
      table.columns[2].format(120, { company: "Harbor Supply" }),
      "$120.00"
    );
    assert.deepEqual(table.total_texts[BY.name], ["₹11,000.00", "$250.00"]);
    // the engine's totals, one per currency, are taken over the browser's
    const given = chart_config(
      "Table",
      [MONTH, COMPANY, BY],
      rows,
      {},
      {
        ...ENV,
        totals: {
          [BY.name]: [
            { currency: "INR", value: 1 },
            { currency: "USD", value: 2 },
          ],
        },
      }
    ).table;
    assert.deepEqual(given.total_texts[BY.name], ["₹1.00", "$2.00"]);
    // a Number per company is one figure per currency, and says no group was not shown
    const number = chart_config("Number", [MONTH, COMPANY, BY], rows, {}, ENV);
    assert.deepEqual(
      number.figures.map((f) => [f.label, f.currency, f.value]),
      [
        ["Kaveri Traders", "INR", 6000],
        ["Harbor Supply", "USD", 130],
      ]
    );
    assert.deepEqual(number.notes, []);
  });

  test("a group that keeps currencies apart and holds one value names nothing", () => {
    const COMPANY = {
      name: "company",
      label: "Company",
      kind: "group",
      fieldtype: "Link",
      currency_apart: true,
    };
    const ONE = { ...SALES, currency: "INR" };
    const rows = [
      ["Commercial", "Kaveri Traders", 5000],
      ["Government", "Kaveri Traders", 300],
    ];
    const donut = chart_config("Donut", [GROUP, COMPANY, ONE], rows, {}, ENV);
    assert.deepEqual(
      donut.component_props.data.map((d) => d.category),
      ["Commercial", "Government"]
    );
    // a table's column is not a name: it stays, as every row's company
    const table = chart_config(
      "Table",
      [GROUP, COMPANY, ONE],
      rows,
      {},
      ENV
    ).table;
    assert.deepEqual(
      table.columns.map((c) => c.name),
      ["customer_group", "company", "Net Sales"]
    );
  });

  test("a group that keeps currencies apart and is all the chart is grouped by stays", () => {
    const COMPANY = {
      name: "company",
      label: "Company",
      kind: "group",
      fieldtype: "Link",
      currency_apart: true,
    };
    const ONE = { ...SALES, currency: "INR" };
    const bar = chart_config(
      "Bar",
      [COMPANY, ONE],
      [["Kaveri Traders", 5000]],
      {},
      ENV
    );
    assert.equal(bar.component_props.x, "company");
    assert.deepEqual(
      bar.component_props.data.map((d) => d.company),
      ["Kaveri Traders"]
    );
  });

  test("a table with nothing to add has no Total row", () => {
    const config = chart_config(
      "Table",
      [CURRENCY, PER],
      [
        ["INR", 5000],
        ["USD", 120],
      ],
      {},
      ENV
    );
    assert.equal(config.table.totals, null);
  });

  test("one currency keeps its symbol", () => {
    const config = chart_config(
      "Number",
      [{ ...SALES, currency: "USD" }],
      [[1234.5]],
      {},
      ENV
    );
    assert.deepEqual(config.figures[0], {
      value: 1234.5,
      currency: "USD",
      type: "currency",
      precision: 2,
    });
  });
});

describe("describe_range", () => {
  test("calendar periods, rolling windows and dates read as a reader says them", async () => {
    const { describe_range } = await import("./chart_config.js");
    assert.equal(describe_range(null), "All time");
    assert.equal(
      describe_range({ calendar: "current", unit: "year" }),
      "This year"
    );
    assert.equal(
      describe_range({ calendar: "previous", unit: "month" }),
      "Last month"
    );
    assert.equal(describe_range({ calendar: "current", unit: "day" }), "Today");
    assert.equal(describe_range({ last: 1, unit: "year" }), "Past 12 months");
    assert.equal(describe_range({ last: 30, unit: "day" }), "Past 30 days");
    assert.equal(
      describe_range(
        { from: "2026-01-01", to: "2026-06-30" },
        { locale: "en-GB" }
      ),
      "1 Jan 2026 – 30 Jun 2026"
    );
  });
});

describe("numbers a reader must not misread", () => {
  const MONTHLY = {
    name: "period",
    label: "Month",
    kind: "time",
    fieldtype: "Date",
  };

  test("a month to date is compared with the same days of the month before", () => {
    const partial = {
      last: {
        period: "2026-11-01",
        from: "2026-11-01",
        to: "2026-11-24",
        previous: {
          from: "2026-10-01",
          to: "2026-10-24",
          values: { [SALES.name]: 50 },
        },
      },
    };
    const rows = [
      ["2026-10-01", 80],
      ["2026-11-01", 100],
    ];
    const config = chart_config(
      "Number",
      [MONTHLY, SALES],
      rows,
      {},
      { ...ENV, partial }
    );
    assert.equal(config.delta.value, 100);
    assert.equal(config.delta.caption, "vs 1–24 Oct");
    // the period alone: no "(to date)" words in a card (quiet screens, rule 4)
    assert.equal(config.period, "Nov 2026");
    // no direction on the metric: the change is not coloured
    assert.equal(config.delta.tone, "neutral");
    const lower = chart_config(
      "Number",
      [MONTHLY, { ...SALES, good_direction: "lower" }],
      rows,
      {},
      ENV
    );
    assert.equal(lower.delta.tone, "bad");
  });

  test("partial buckets are named on a time axis", () => {
    const partial = {
      last: { period: "2026-11-01" },
      first: { period: "2026-08-01", from: "2026-08-26" },
    };
    const rows = [
      ["2026-08-01", 1],
      ["2026-09-01", 2],
      ["2026-11-01", 3],
    ];
    const config = chart_config(
      "Line",
      [MONTHLY, SALES],
      rows,
      {},
      { ...ENV, partial }
    );
    const format = config.component_props.xAxis.format;
    assert.match(format("2026-11-01"), /to date/);
    assert.match(format("2026-08-01"), /from Aug 26/);
    assert.doesNotMatch(format("2026-09-01"), /\(/);
  });

  test("only the hour in progress is to date", () => {
    const partial = { last: { period: "2026-11-29 14:00:00" } };
    const HOURLY = { ...MONTHLY, interval: "hour" };
    const rows = [
      ["2026-11-29 12:00:00", 1],
      ["2026-11-29 13:00:00", 2],
      ["2026-11-29 14:00:00", 3],
    ];
    const config = chart_config(
      "Line",
      [HOURLY, SALES],
      rows,
      {},
      { ...ENV, partial }
    );
    const format = config.component_props.xAxis.format;
    assert.match(format("2026-11-29 14:00:00"), /to date/);
    assert.doesNotMatch(format("2026-11-29 13:00:00"), /to date/);
  });
});

describe("an added percent column", () => {
  const COUNT = {
    name: "count",
    label: "Count",
    kind: "metric",
    fieldtype: "Int",
  };
  const CHANGE = {
    name: "count_pct",
    label: "Count: % change",
    kind: "metric",
    fieldtype: "Percent",
    format: "Percent",
    show_as: "percent_change",
  };
  const rows = [
    ["2025-10-01", 46, null],
    ["2025-11-01", 1, -97.8],
  ];

  test("reads on a second axis, as a line, beside its counts", () => {
    const c = chart_config("Bar", [MONTH, COUNT, CHANGE], rows);
    assert.deepEqual(c.component_props.y, ["count"]);
    assert.deepEqual(c.component_props.y2, ["count_pct"]);
    assert.equal(c.component_props.seriesConfig.count_pct.type, "line");
    assert.equal(c.component_props.y2Axis.format(-97.8), "-97.8%");
  });

  test("first in the result, it still leaves the counts' axis printing counts", () => {
    const c = chart_config(
      "Bar",
      [MONTH, CHANGE, COUNT],
      rows.map(([p, a, b]) => [p, b, a])
    );
    assert.deepEqual(c.component_props.y, ["count"]);
    assert.equal(c.component_props.yAxis.format(46), "46");
    assert.equal(c.component_props.y2Axis.format(-97.8), "-97.8%");
  });

  test("alone, it is the chart's one axis", () => {
    const c = chart_config(
      "Bar",
      [MONTH, CHANGE],
      rows.map(([p, , v]) => [p, v])
    );
    assert.deepEqual(c.component_props.y, ["count_pct"]);
    assert.equal(c.component_props.y2, undefined);
  });
});

test("a bucket reads as the unit the engine says, not as its date's look", () => {
  const quarter = {
    name: "period",
    label: "Quarter",
    kind: "time",
    fieldtype: "Date",
    interval: "quarter",
  };
  const config = chart_config(
    "Number",
    [quarter, SALES],
    [["2026-10-01", 5]],
    {},
    ENV
  );
  assert.equal(config.period, "Q4 2026");
});

describe("a weekly axis (ticket 90)", () => {
  test("names each week by its first day, not echarts' day numbers", () => {
    const WEEK = { ...MONTH, interval: "week" };
    const config = chart_config(
      "Bar",
      [WEEK, COUNT],
      [
        ["2026-08-23", 1],
        ["2026-08-30", 2],
        ["2026-09-06", 3],
      ],
      {},
      ENV
    );
    const x = config.component_props.xAxis;
    assert.equal(x.type, "category");
    assert.equal(x.format("2026-09-06"), "Sep 6");
    // frappe-ui thins them to the room it has, and never turns them
    assert.equal(x.echartOptions.axisLabel.rotate, 0);
    assert.equal(x.echartOptions.axisLabel.interval, undefined);
  });

  test("a week the range cut reads from its first day in the range, whole", () => {
    const WEEK = { ...MONTH, interval: "week" };
    const partial = {
      first: { period: "2026-03-29", from: "2026-04-01" },
      last: { period: "2026-11-29" },
    };
    const config = chart_config(
      "Bar",
      [WEEK, COUNT],
      [
        ["2026-03-29", 1],
        ["2026-04-05", 2],
        ["2026-11-29", 3],
      ],
      {},
      { ...ENV, today: "2026-11-30", partial }
    );
    const format = config.component_props.xAxis.format;
    assert.equal(format("2026-03-29"), "from Apr 1");
    // a week to date reads as its days, short enough for its tick
    assert.equal(format("2026-11-29").replace(/\s/g, " "), "Nov 29 – 30");
  });

  test("a last week a past range cut reads as its days, not to date", () => {
    const WEEK = { ...MONTH, interval: "week" };
    const partial = {
      last: { period: "2025-09-28", from: "2025-09-28", to: "2025-09-30" },
    };
    const config = chart_config(
      "Bar",
      [WEEK, COUNT],
      [
        ["2025-09-21", 1],
        ["2025-09-28", 2],
      ],
      {},
      { ...ENV, partial }
    );
    const format = config.component_props.xAxis.format;
    assert.equal(format("2025-09-28").replace(/\s/g, " "), "Sep 28 – 30");
  });
});

describe("a time axis (ticket 106)", () => {
  test("is told its grain, so its ticks are never finer than its buckets", () => {
    const config = chart_config(
      "Bar",
      [MONTH, COUNT],
      [
        ["2026-09-01", 1],
        ["2026-10-01", 2],
      ],
      {},
      ENV
    );
    const x = config.component_props.xAxis;
    assert.equal(x.type, "time");
    assert.equal(x.timeGrain, "month");
  });

  test("one bucket is named as that bucket, not drawn on a timeline of days", () => {
    const config = chart_config(
      "Bar",
      [MONTH, COUNT],
      [["2026-10-01", 4]],
      {},
      ENV
    );
    const x = config.component_props.xAxis;
    assert.equal(x.type, "category");
    assert.equal(x.format("2026-10-01"), "Oct 2026");
  });
});

describe("the Chart tab's options (spec part 11)", () => {
  const STATUS = {
    name: "status",
    label: "Status",
    kind: "group",
    fieldtype: "Select",
  };
  const by_status = [
    ["Paid", 6],
    ["Unpaid", 3],
    ["Overdue", 1],
  ];

  test("a series is drawn as the person picked, on the axis they picked (RP-C4)", () => {
    const props = chart_config(
      "Bar",
      [MONTH, SALES, COUNT],
      monthly,
      { series: { Invoices: { type: "line", axis: "y2" } } },
      ENV
    ).component_props;
    assert.deepEqual(props.y, ["Net Sales"]);
    assert.deepEqual(props.y2, ["Invoices"]);
    assert.equal(props.seriesConfig.Invoices.type, "line");
    assert.equal(props.seriesConfig["Net Sales"].type, undefined);
    // a picked mark on the first axis, and a Line's areas
    const area = chart_config(
      "Line",
      [MONTH, SALES, COUNT],
      monthly,
      { area: true },
      ENV
    );
    assert.equal(area.component_props.seriesConfig["Net Sales"].type, "area");
    assert.deepEqual(area.component_props.y2, ["Invoices"]);
  });

  test("a reader limited by User Permissions is told what the numbers show", () => {
    const limited_by = [{ doctype: "Company", values: ["Kaveri Traders"] }];
    for (const type of ["Bar", "Number", "Table"]) {
      const { notes } = chart_config(
        type,
        [MONTH, SALES],
        monthly,
        {},
        { limited_by }
      );
      assert.equal(
        notes.at(-1),
        "Shows only what you can read: Kaveri Traders"
      );
    }
    assert.equal(
      limited_note([
        { doctype: "Company", values: ["A", "B"] },
        { doctype: "Territory", values: ["North", "South"] },
      ]),
      "Shows only what you can read: A, B, North and 1 more"
    );
    // a result names the first ten and counts them all
    assert.equal(
      limited_note([
        { doctype: "Customer", values: ["A", "B", "C", "D"], count: 240 },
      ]),
      "Shows only what you can read: A, B, C and 237 more"
    );
    assert.equal(limited_note([]), "");
    // critic 4 F-41: a rule of the DocType names no record; critic 5 A-6: one sentence for both
    assert.equal(
      limited_note([{ doctype: "User", rule: true }]),
      "Shows only what you can read"
    );
    assert.equal(
      limited_note([
        { doctype: "Company", values: ["A"], count: 1 },
        { doctype: "ToDo", rule: true },
      ]),
      "Shows only what you can read: A"
    );
    assert.deepEqual(chart_config("Bar", [MONTH, SALES], monthly).notes, []);
  });

  test("a series takes the colour the person picked; a split's take the palette's (DK19)", () => {
    const one = chart_config("Bar", [MONTH, SALES], monthly, {
      series: { "Net Sales": { color: "green" } },
    }).component_props;
    assert.equal(
      one.seriesConfig["Net Sales"].color,
      "var(--chart-categorical-2)"
    );
    const two = chart_config(
      "Line",
      [MONTH, SALES, COUNT],
      monthly,
      { series: { Invoices: { color: "red" } } },
      ENV
    ).component_props;
    assert.equal(two.seriesConfig.Invoices.color, "var(--chart-categorical-5)");
    assert.equal(
      two.seriesConfig["Net Sales"].color,
      "var(--chart-categorical-1)"
    );
    assert.equal(series_color("teal"), null);
    // a Row's too: it draws its series as bars, each its colour
    const row = chart_config("Row", [MONTH, SALES], monthly, {
      series: { "Net Sales": { color: "red" } },
    }).component_props;
    assert.equal(
      row.seriesConfig["Net Sales"].color,
      "var(--chart-categorical-5)"
    );
  });

  test("a Row's value axis takes three even splits, so no label is dropped (critic 7 #29)", () => {
    const row = chart_config(
      "Row",
      [MONTH, SALES],
      monthly,
      {}
    ).component_props;
    assert.equal(row.yAxis.echartOptions.splitNumber, 3);
    const bar = chart_config(
      "Bar",
      [MONTH, SALES],
      monthly,
      {}
    ).component_props;
    assert.equal(bar.yAxis.echartOptions, undefined);
  });

  test("a formula in another unit than its values reads on the right axis (UR22)", () => {
    const BILLED = {
      name: "billed",
      label: "Billed",
      kind: "metric",
      fieldtype: "Currency",
      format: "Currency",
    };
    const RATE = {
      name: "rate",
      label: "Collection rate",
      kind: "metric",
      format: "Percent",
      formula: "({billed} - {owed}) / {billed} * 100",
    };
    const SAME = { ...RATE, name: "net", format: "Currency" };
    const rows = [["2026-01-01", 100, 90, 80]];
    const props = chart_config(
      "Bar",
      [MONTH, BILLED, RATE, SAME],
      rows,
      {},
      ENV
    ).component_props;
    assert.deepEqual(props.y, ["billed", "net"]);
    assert.deepEqual(props.y2, ["rate"]);
    // the person's pick moves the percent's unit to the left, and the amounts to the right: a
    // value is never drawn on an axis of another unit
    const picked = chart_config(
      "Bar",
      [MONTH, BILLED, RATE, SAME],
      rows,
      { series: { rate: { axis: "y" } } },
      ENV
    ).component_props;
    assert.deepEqual(picked.y, ["rate"]);
    assert.deepEqual(picked.y2, ["billed", "net"]);
  });

  test("a chart shows two units: a value in a third is not drawn, and said to be", () => {
    const AVERAGE = {
      name: "average",
      label: "Average Invoice",
      kind: "metric",
      fieldtype: "Currency",
      format: "Currency",
      formula: "{net_sales} / {invoices}",
    };
    const CHANGE = {
      name: "change",
      label: "Net Sales: % change",
      kind: "metric",
      format: "Percent",
      show_as: "percent_change",
    };
    const config = chart_config(
      "Bar",
      [MONTH, COUNT, SALES, CHANGE, AVERAGE],
      [["2026-01-01", 4, 100, 5, 25]],
      {},
      ENV
    );
    const props = config.component_props;
    // the first value's unit on the left, the next unit on the right
    assert.deepEqual(props.y, ["Invoices"]);
    assert.deepEqual(props.y2, ["Net Sales", "average"]);
    assert.match(props.yAxis.format(4), /^4$/);
    assert.match(props.y2Axis.format(100), /\$/);
    assert.deepEqual(config.notes, [
      "Net Sales: % change is not drawn: a chart shows two units. It is in the table.",
    ]);
    assert.equal(props.seriesConfig.change, undefined);
    // values that mean different things take a hue each, which stays when a value changes axis
    assert.equal(props.palette, "categorical");
    const hue = (p, key) => p.seriesConfig[key].color;
    assert.equal(hue(props, "Invoices"), "var(--chart-categorical-1)");
    assert.equal(hue(props, "average"), "var(--chart-categorical-4)");
    const moved = chart_config(
      "Bar",
      [MONTH, COUNT, SALES, CHANGE, AVERAGE],
      [["2026-01-01", 4, 100, 5, 25]],
      { series: { Invoices: { axis: "y2" } } },
      ENV
    ).component_props;
    assert.deepEqual(moved.y2, ["Invoices"]);
    assert.equal(hue(moved, "Invoices"), "var(--chart-categorical-1)");
    // two amounts of one unit stay where each is put
    const one = axes_of([SALES, AVERAGE], {
      series: { average: { axis: "y2" } },
    });
    assert.deepEqual([...one.values()], ["y", "y2"]);
  });

  test("a stack to 100% is frappe-ui's normalized stack, on a Line's areas too (RP-E3)", () => {
    const rows = [
      ["2026-01-01", "A", 1],
      ["2026-01-01", "B", 3],
      ["2026-02-01", "A", 2],
      ["2026-02-01", "B", 2],
    ];
    for (const [type, options] of [
      ["Bar", { stacked: "percent" }],
      ["Line", { stacked: "percent", area: true }],
    ]) {
      const config = chart_config(
        type,
        [MONTH, GROUP, COUNT],
        rows,
        options,
        ENV
      );
      assert.equal(config.component_props.stacked, "normalized", type);
      assert.deepEqual(config.notes, []);
    }
    assert.equal(
      chart_config("Bar", [MONTH, GROUP, COUNT], rows, { stacked: true }, ENV)
        .component_props.stacked,
      true
    );
  });

  test("a stack with nothing to stack says so and draws unstacked", () => {
    const one = chart_config(
      "Bar",
      [MONTH, SALES],
      monthly.map((r) => r.slice(0, 2)),
      { stacked: "percent" },
      ENV
    );
    assert.equal(one.component_props.stacked, undefined);
    assert.match(one.notes[0], /one series/);
    const lines = chart_config(
      "Line",
      [MONTH, SALES, { ...SALES, name: "Returns", label: "Returns" }],
      monthly,
      { stacked: true },
      ENV
    );
    assert.equal(lines.component_props.stacked, undefined);
    assert.match(lines.notes[0], /lines do not stack/);
  });

  test("a count and an amount do not stack, and values split by a group say which one is drawn", () => {
    const mixed = chart_config(
      "Bar",
      [MONTH, SALES, COUNT],
      monthly,
      { stacked: "percent", series: { Invoices: { axis: "y" } } },
      ENV
    );
    assert.equal(mixed.component_props.stacked, undefined);
    assert.match(mixed.notes[0], /Net Sales, Invoices are in different units/);
    const split = chart_config(
      "Bar",
      [MONTH, GROUP, SALES, COUNT],
      [["2026-01-01", "A", 10, 1]],
      {},
      ENV
    );
    assert.equal(
      split.notes[0],
      "Invoices is not drawn: split by Customer Group, a chart draws one value, Net Sales. It is in the table."
    );
    const row = chart_config(
      "Row",
      [GROUP, SALES, COUNT],
      [["A", 10, 1]],
      {},
      ENV
    );
    // a row chart has one value axis, so one unit: the count is not drawn on the amounts' axis
    assert.deepEqual(row.component_props.y, ["Net Sales"]);
    assert.match(
      row.notes[0],
      /Invoices is not drawn: this chart has one axis, so it shows one unit/
    );
    const number = chart_config(
      "Number",
      [GROUP, SALES, COUNT],
      [["A", 10, 1]],
      {},
      ENV
    );
    // neither value says it is a sum or a count, so neither adds up over the group: refused, never a sum of each group's
    assert.match(
      number.empty_message,
      /cannot add up Net Sales, Invoices over every Customer Group/
    );
  });

  test("one group and no time, stacked: the groups are one bar (DK16)", () => {
    const config = chart_config(
      "Row",
      [STATUS, COUNT],
      by_status,
      { stacked: "percent" },
      ENV
    );
    const props = config.component_props;
    assert.deepEqual(props.y, ["Paid", "Unpaid", "Overdue"]);
    assert.equal(props.data.length, 1);
    assert.equal(props.data[0].Paid, 6);
    assert.equal(props.stacked, "normalized");
    assert.equal(props.horizontal, true);
    // a click on a part is that status
    const point = point_for_event(config, {
      name: "Unpaid",
      row: props.data[0],
      value: 3,
    });
    assert.deepEqual(point.group, { status: "Unpaid" });
  });

  test("a reference line sits at its value, and is not drawn on a stack to 100% (UR36)", () => {
    const options = { reference_lines: [{ value: 250, label: "Target" }] };
    const drawn = chart_config(
      "Bar",
      [MONTH, SALES],
      monthly.map((r) => r.slice(0, 2)),
      options,
      ENV
    );
    assert.deepEqual(drawn.component_props.referenceLines, [
      { value: 250, label: "Target $ 250" },
    ]);
    const rows = [
      ["2026-01-01", "A", 1],
      ["2026-01-01", "B", 3],
    ];
    const hidden = chart_config(
      "Bar",
      [MONTH, GROUP, COUNT],
      rows,
      { ...options, stacked: "percent" },
      ENV
    );
    assert.equal(hidden.component_props.referenceLines, undefined);
    assert.match(hidden.notes[0], /Not drawn at 100%: Target 250/);
  });

  test("the time axis runs to the range's end, its later periods empty", () => {
    const config = chart_config(
      "Bar",
      [MONTH, SALES],
      monthly.map((r) => r.slice(0, 2)),
      { axis_to_range_end: true },
      { ...ENV, range_end: "2026-06-30" }
    );
    const xs = config.component_props.data.map((r) => r.period);
    assert.deepEqual(xs, [
      "2026-01-01",
      "2026-02-01",
      "2026-03-01",
      "2026-04-01",
      "2026-05-01",
      "2026-06-01",
    ]);
    assert.equal(config.component_props.data[5]["Net Sales"], undefined);
    // without the range's end nothing is added
    assert.equal(
      chart_config(
        "Bar",
        [MONTH, SALES],
        monthly.map((r) => r.slice(0, 2)),
        { axis_to_range_end: true },
        ENV
      ).component_props.data.length,
      3
    );
  });

  test("the axis is padded from its last period, whatever the rows' order or a Not set", () => {
    const rows = monthly.map((r) => r.slice(0, 2));
    for (const data of [[...rows].reverse(), [...rows, [null, 4]]])
      assert.deepEqual(
        chart_config(
          "Bar",
          [MONTH, SALES],
          data,
          { axis_to_range_end: true },
          { ...ENV, range_end: "2026-06-30" }
        )
          .component_props.data.map((r) => r.period)
          .slice(-3),
        ["2026-04-01", "2026-05-01", "2026-06-01"]
      );
  });

  test("values with no group draw their reference lines, and say they do not stack", () => {
    const config = chart_config(
      "Bar",
      [SALES, COUNT],
      [[250, 4]],
      { stacked: true, reference_lines: [{ value: 100, label: "Target" }] },
      ENV
    );
    assert.equal(config.component_props.referenceLines.length, 1);
    assert.equal(config.component_props.stacked, undefined);
    assert.match(config.notes[0], /each value is a bar of its own/);
  });

  test("amounts in two currencies are not stacked into one bar, and the chart says why", () => {
    const CURRENCY = {
      name: "currency",
      label: "Currency",
      kind: "group",
      fieldtype: "Link",
      currency_group: true,
    };
    const PER = {
      ...SALES,
      currency_field: "currency",
      currencies: ["INR", "USD"],
    };
    const config = chart_config(
      "Row",
      [CURRENCY, PER],
      [
        ["INR", 5000],
        ["USD", 120],
      ],
      { stacked: "percent" },
      ENV
    );
    assert.notEqual(config.component_props.x, "__all");
    assert.equal(config.component_props.stacked, undefined);
    assert.match(config.notes[0], /amounts are in ₹ and \$/);
  });

  test("a pie is a whole ring or a half one, and says which values it leaves out (DK16, RV06)", () => {
    const half = chart_config(
      "Donut",
      [STATUS, COUNT],
      by_status,
      { shape: "half" },
      ENV
    );
    assert.equal(half.component_props.variant, "half");
    assert.equal(
      chart_config("Donut", [STATUS, COUNT], by_status, {}, ENV).component_props
        .variant,
      undefined
    );
    const two = chart_config(
      "Donut",
      [STATUS, COUNT, SALES],
      by_status.map((r) => [...r, 10]),
      {},
      ENV
    );
    assert.match(
      two.notes[0],
      /A pie shows one value, Invoices: Net Sales left out/
    );
  });

  test("a table's total row: off when asked, and the engine's total of an average (UR11)", () => {
    const AVG = {
      name: "avg",
      label: "Average",
      kind: "metric",
      aggregate: "avg",
      fieldtype: "Currency",
      format: "Currency",
    };
    const rows = [
      ["A", 2, 10],
      ["B", 2, 30],
    ];
    const plain = chart_config(
      "Table",
      [GROUP, COUNT, AVG],
      rows,
      {},
      ENV
    ).table;
    assert.deepEqual(plain.totals, { Invoices: 4 });
    const given = chart_config(
      "Table",
      [GROUP, COUNT, AVG],
      rows,
      { totals: true },
      { ...ENV, totals: { avg: 17.5 } }
    ).table;
    assert.deepEqual(given.totals, { Invoices: 4, avg: 17.5 });
    assert.equal(
      chart_config("Table", [GROUP, COUNT, AVG], rows, { totals: false }, ENV)
        .table.totals,
      null
    );
  });

  test("a table's colour scale tints each cell by its place in the column (UR38)", () => {
    const config = chart_config(
      "Table",
      [STATUS, COUNT],
      by_status,
      { color_scale: { Invoices: "sequential" } },
      ENV
    );
    const scale = config.table.shade.Invoices;
    assert.deepEqual(scale, { lo: 1, hi: 6 });
    assert.equal(shade_of(scale, 6), 1);
    assert.equal(shade_of(scale, 1), 0);
    assert.equal(shade_of(undefined, 3), null);
    assert.deepEqual(
      chart_config("Table", [STATUS, COUNT], by_status, {}, ENV).table.shade,
      {}
    );
  });
});

test("a first N over groups that keep currencies apart says it is in each currency", async () => {
  const { ranked_note } = await import("./chart_config.js");
  const columns = [
    { name: "customer", kind: "group" },
    { name: "company.default_currency", kind: "group", currency_group: true },
    { name: "net_sales", kind: "metric" },
  ];
  const rows = [
    ["A", "INR", 3],
    ["B", "INR", 2],
    ["C", "USD", 1],
  ];
  assert.equal(
    ranked_note(columns, rows, { limit: 2 }),
    "The first 2 in each currency: amounts in different currencies are not ranked together."
  );
  // N or fewer groups, one currency, or no first N: nothing to say
  assert.equal(ranked_note(columns, rows, { limit: 3 }), "");
  assert.equal(ranked_note(columns, rows.slice(0, 2), { limit: 1 }), "");
  assert.equal(ranked_note(columns, rows, {}), "");
});

test("a day axis names each tick's month, and leaves the pad past its days blank (critic 4 #13)", () => {
  const { echartOptions } = day_ticks({ locale: "en-US" }, [
    "2026-08-30",
    "2026-11-30",
  ]);
  const f = echartOptions.axisLabel.formatter;
  assert.equal(f(new Date(2026, 8, 17).getTime(), 0, { level: 0 }), "Sep 17");
  assert.equal(
    f(new Date(2026, 9, 1).getTime(), 0, { level: 1 }),
    "{primary|Oct}"
  );
  assert.equal(f(new Date(2026, 11, 3).getTime(), 0, { level: 0 }), "");
});

test("a result says the rows a number leaves out, beside what a permission narrows (critic 5 C-6)", () => {
  const left_out = [
    { metric: "net", label: "Net", doctype: "Sales Invoice", rows: 3 },
  ];
  assert.equal(
    result_note({ left_out }),
    "Net leaves out 3 rows: their two currencies differ"
  );
  assert.equal(
    result_note({
      left_out: [{ ...left_out[0], rows: 1 }],
      limited_by: [{ doctype: "Company", values: ["Kaveri"] }],
    }),
    "Shows only what you can read: Kaveri · Net leaves out 1 row: its two currencies differ"
  );
  assert.equal(result_note({}), "");
  // an amount that says no currency is its own reason, never "differ"
  assert.equal(
    result_note({ left_out: [{ ...left_out[0], rows: 1495, unset: 1495 }] }),
    "Net leaves out 1,495 rows: an amount on each says no currency"
  );
  assert.equal(
    result_note({ left_out: [{ ...left_out[0], unset: 1 }] }),
    "Net leaves out 3 rows: their two currencies differ, or an amount says none"
  );
  assert.equal(
    result_note({ left_out: [{ ...left_out[0], rows: 1, unset: 1 }] }),
    "Net leaves out 1 row: an amount on it says no currency"
  );
  // every row left out: the empty result says it in its place, the line not again (critic 7 #8)
  assert.equal(
    result_note({ left_out, empty: { cause: "left_out", left_out } }),
    ""
  );
  // the amount and the field that would say its currency are named (critic 6 #2)
  assert.equal(
    result_note({
      left_out: [
        {
          ...left_out[0],
          unset: 3,
          unset_by: [
            { field: "Advance Paid", currency_field: "Party Account Currency" },
          ],
        },
      ],
    }),
    "Net leaves out 3 rows: an amount on each says no currency. Advance Paid has no Party Account Currency: fill it in, or filter those rows out."
  );
  // the amount the column is said in, first: the other order is a way too
  assert.equal(
    result_note({
      left_out: [
        {
          ...left_out[0],
          unset: 3,
          unset_by: [
            {
              field: "Advance Paid",
              currency_field: "Party Account Currency",
              first: true,
            },
          ],
        },
      ],
    }),
    "Net leaves out 3 rows: an amount on each says no currency. Advance Paid has no Party Account Currency, and the column is in the first amount's currency: put another amount first, fill Party Account Currency in, or filter those rows out."
  );
});

test("an hour's bucket reads on the 24-hour clock, never AM or PM (critic 6 #29)", () => {
  const label = format_period("2026-11-24 14:00:00", "hour", { locale: "en" });
  assert.match(label, /14:00/);
  assert.doesNotMatch(label, /AM|PM/);
});

test("a document's status and a Check are said in words on the chart, as in its table (critic 6 #40)", () => {
  const columns = [
    {
      name: "docstatus",
      label: "Document Status",
      kind: "group",
      fieldtype: "Data",
    },
    { name: "c", label: "Count", kind: "metric", fieldtype: "Int" },
  ];
  for (const type of ["Bar", "Donut"]) {
    const config = chart_config(type, columns, [
      [1, 95],
      [2, 1],
    ]);
    const said = JSON.stringify(config.component_props.data);
    assert.ok(
      said.includes("Submitted") && said.includes("Cancelled"),
      `${type}: ${said}`
    );
    assert.ok(
      !said.includes('"1"') && !said.includes('"2"'),
      `${type}: ${said}`
    );
  }
  const check = [
    {
      name: "is_return",
      label: "Is Return",
      kind: "group",
      fieldtype: "Check",
    },
    { name: "d", label: "Day", kind: "group", fieldtype: "Data" },
    { name: "c", label: "Count", kind: "metric", fieldtype: "Int" },
  ];
  const split = chart_config("Bar", check, [
    [0, "a", 3],
    [1, "a", 2],
  ]);
  const said = JSON.stringify(split.component_props.data);
  assert.ok(said.includes("No") && said.includes("Yes"), said);
});

test("the Table chart type says a status and a Check in words, as the Bar and its table do (critic 7 #9)", () => {
  const status = [
    {
      name: "docstatus",
      label: "Document Status",
      kind: "group",
      fieldtype: "Data",
    },
    {
      name: "c",
      label: "Count",
      kind: "metric",
      fieldtype: "Int",
      aggregate: "count",
    },
  ];
  const config = chart_config("Table", status, [
    [1, 51],
    [2, 1],
  ]);
  const col = config.table.columns[0];
  assert.deepEqual(
    config.table.rows.map((r) => col.format(r.docstatus, r)),
    ["Submitted", "Cancelled"]
  );
  const check = [
    {
      name: "is_return",
      label: "Is Return",
      kind: "group",
      fieldtype: "Check",
    },
    {
      name: "c",
      label: "Count",
      kind: "metric",
      fieldtype: "Int",
      aggregate: "count",
    },
  ];
  const t = chart_config("Table", check, [
    [0, 1655],
    [1, 33],
  ]);
  assert.deepEqual(
    t.table.rows.map((r) => t.table.columns[0].format(r.is_return, r)),
    ["No", "Yes"]
  );
});

test("a Table of values kept apart by currency, grouped by nothing else, draws the currency groupings by their one name and labels its Total (critic 7 #10)", () => {
  const OWN = {
    name: "company.default_currency",
    label: "Default Currency",
    kind: "group",
    fieldtype: "Link",
    currency_group: true,
  };
  const PARTY = {
    name: "party_account_currency",
    label: "Party Account Currency",
    kind: "group",
    fieldtype: "Link",
    currency_group: true,
  };
  const amount = (name, by) => ({
    name,
    label: name,
    kind: "metric",
    fieldtype: "Currency",
    format: "Currency",
    aggregate: "sum",
    currency_field: by,
  });
  const columns = [
    OWN,
    PARTY,
    amount("Net Sales", OWN.name),
    {
      name: "Customers Billed",
      label: "Customers Billed",
      kind: "metric",
      fieldtype: "Int",
      aggregate: "count_distinct",
    },
    amount("Outstanding Amount", PARTY.name),
  ];
  const rows = [
    ["INR", "INR", 36673573740, 65, 37257078],
    ["INR", "USD", 83000, 1, 0],
    ["USD", "USD", 10835712.45, 17, 534802.79],
  ];
  const { table } = chart_config("Table", columns, rows);
  assert.deepEqual(
    table.columns.slice(0, 2).map((c) => c.label),
    ["Currency of Net Sales", "Currency of Outstanding Amount"]
  );
  assert.deepEqual(
    table.rows.map((r) => table.columns[0].format(r[OWN.name], r)),
    ["INR", "INR", "USD"]
  );
  // the Total row's first column says what it is
  assert.equal(table.columns[0].kind, "group");
  assert.equal(table.total_label, "Total");
  assert.ok(table.totals || table.total_texts);
});

describe("critic 7 #21: a grouping in ranges is named on its axis in the short form", () => {
  const fmt = { compact: (n) => (n >= 1e5 ? `${n / 1e5} L` : String(n)) };
  test("each number of a range label is shortened; the label's words stay", () => {
    const { format } = range_axis(
      ["Up to 0", "0–1,00,000", "2,00,000–3,00,000", "5,00,000 and more"],
      fmt
    );
    assert.equal(format("2,00,000–3,00,000"), "2 L–3 L");
    assert.equal(format("5,00,000 and more"), "5 L and more");
  });
  test("names are left alone", () => {
    assert.deepEqual(
      range_axis(["Jaipur Timber Works", "Shop 12,000"], fmt),
      {}
    );
    assert.deepEqual(range_axis([], fmt), {});
  });
});

describe("ticket 169: amounts split by company, one period, quarters", () => {
  const COMPANY = {
    name: "company",
    label: "Company",
    kind: "group",
    currency_group: true,
    currency_apart: true,
  };
  const BOTH = {
    field: "company",
    currencies: { "Harbor Supply": "USD", "Kaveri Traders": "INR" },
  };
  const PURCHASES = {
    ...SALES,
    name: "purchases",
    label: "Purchases",
    currency_by: BOTH,
    currencies: ["INR", "USD"],
  };

  test("an amount in one currency beside one in two is drawn on its currency's axis (critic 8 FH2)", () => {
    // Net Sales of one customer of Kaveri Traders: the engine says it in ₹ alone
    const NET = {
      ...SALES,
      name: "net_sales",
      currency: "INR",
      currency_by: {
        field: "company",
        currencies: { "Kaveri Traders": "INR" },
      },
    };
    const c = chart_config(
      "Bar",
      [MONTH, COMPANY, PURCHASES, NET],
      [
        ["2026-01-01", "Harbor Supply", 45328984.62, 0],
        ["2026-01-01", "Kaveri Traders", 23537750, 4796313.2],
        ["2026-02-01", "Harbor Supply", 40000000, 0],
        ["2026-02-01", "Kaveri Traders", 20000000, 3000000],
      ],
      {},
      ENV
    );
    assert.deepEqual(c.notes, []);
    assert.deepEqual(c.component_props.y, [
      "Purchases · Kaveri Traders",
      "Net Sales · Kaveri Traders",
    ]);
    assert.deepEqual(c.component_props.y2, ["Purchases · Harbor Supply"]);
  });

  test("a line of one period shows its point (critic 8 FH4)", () => {
    const one = chart_config(
      "Line",
      [MONTH, SALES],
      [["2026-12-01", 478376.5]],
      {},
      ENV
    );
    assert.equal(
      one.component_props.seriesConfig["Net Sales"].showDataPoints,
      true
    );
    const many = chart_config(
      "Line",
      [MONTH, SALES],
      monthly.map(([p, v]) => [p, v]),
      {},
      ENV
    );
    assert.ok(!many.component_props.seriesConfig["Net Sales"].showDataPoints);
  });

  test("a bar of one number per company draws each on its currency's axis (critic 8 FH5)", () => {
    const BY = { ...SALES, currency_by: BOTH, currencies: ["INR", "USD"] };
    const c = chart_config(
      "Bar",
      [COMPANY, BY],
      [
        ["Harbor Supply", 8861599.95],
        ["Kaveri Traders", 299711488.6],
      ],
      {},
      ENV
    );
    assert.equal(c.type, "bar");
    assert.deepEqual(c.notes, []);
    assert.deepEqual(c.component_props.y, ["Kaveri Traders"]);
    assert.deepEqual(c.component_props.y2, ["Harbor Supply"]);
    assert.deepEqual(c.component_props.data, [
      {
        [c.component_props.x]: "Net Sales",
        "Kaveri Traders": 299711488.6,
        "Harbor Supply": 8861599.95,
      },
    ]);
    // a click reads the company, not the one category
    const point = point_for_event(c, {
      row: c.component_props.data[0],
      name: "Harbor Supply",
    });
    assert.deepEqual(point.group, { company: "Harbor Supply" });
  });

  test("a quarter axis names its quarters, not months (critic 8 FH2)", () => {
    const QUARTER = { ...MONTH, label: "Quarter", interval: "quarter" };
    const c = chart_config(
      "Line",
      [QUARTER, COUNT],
      [
        ["2026-01-01", 1],
        ["2026-04-01", 2],
        ["2026-07-01", 3],
      ],
      {},
      ENV
    );
    const x = c.component_props.xAxis;
    assert.equal(x.type, "category");
    assert.equal(x.format("2026-04-01"), "Q2 2026");
  });
});

// ---------------------------------------------------------------------------
// a Table read across (choice 20 B, ticket 174)

const CUSTOMER = {
  name: "customer",
  label: "Customer",
  kind: "group",
  fieldtype: "Link",
};
const STATE = {
  name: "status",
  label: "Status",
  kind: "group",
  fieldtype: "Select",
};
const INVOICES = {
  name: "n",
  label: "Invoices",
  kind: "metric",
  fieldtype: "Int",
  aggregate: "count",
};
const DAYS = {
  name: "d",
  label: "Days",
  kind: "metric",
  fieldtype: "Float",
  aggregate: "avg",
};
const BY_TWO = [
  ["Agra", "Paid", 3],
  ["Agra", "Overdue", 1],
  ["Bina", "Paid", 2],
];

test("a Table across a grouping: a column for each of its values, from the result's own rows", () => {
  const { table, notes } = chart_config(
    "Table",
    [CUSTOMER, STATE, INVOICES],
    BY_TWO,
    {
      across: "status",
      total_column: true,
    }
  );
  assert.deepEqual(
    table.columns.map((c) => c.label),
    ["Customer", "Paid", "Overdue", "Total"]
  );
  assert.deepEqual(
    table.rows.map((r) => [r.customer, r["n@0"], r["n@1"], r["n@total"]]),
    [
      ["Agra", 3, 1, 4],
      ["Bina", 2, undefined, 2],
    ]
  );
  // an empty cell is empty, never a 0 the result did not say
  assert.equal(
    table.columns[2].format(table.rows[1]["n@1"], table.rows[1]),
    ""
  );
  assert.deepEqual(table.totals, { "n@0": 5, "n@1": 1, "n@total": 6 });
  assert.deepEqual(notes, []);
});

test("a cell drills into both groupings; a row's total into its own", () => {
  const config = chart_config("Table", [CUSTOMER, STATE, INVOICES], BY_TWO, {
    across: "status",
    total_column: true,
  });
  const cell = config.table.columns.find((c) => c.name === "n@1");
  const point = point_for_event(config, {
    row: {
      ...config.table.rows[0],
      [cell.across.name]: cell.across.value,
      n: 1,
    },
    metric: "n",
  });
  assert.deepEqual(point.group, { customer: "Agra", status: "Overdue" });
  assert.equal(point.value, 1);
  const total = point_for_event(config, {
    row: { ...config.table.rows[0], n: 4 },
    metric: "n",
  });
  assert.deepEqual(total.group, { customer: "Agra" });
});

test("across a date with two values: a column for each period and value; an average has no total", () => {
  const month = {
    name: "period",
    label: "Posting Date",
    kind: "time",
    interval: "month",
  };
  const { table } = chart_config(
    "Table",
    [month, CUSTOMER, INVOICES, DAYS],
    [
      ["2026-10-01", "Agra", 2, 10],
      ["2026-11-01", "Agra", 4, 20],
      ["2026-11-01", "Bina", 1, 5],
    ],
    { across: "period", total_column: true },
    { locale: "en-US" }
  );
  assert.deepEqual(
    table.columns.map((c) => c.label),
    [
      "Customer",
      "Oct 2026 · Invoices",
      "Oct 2026 · Days",
      "Nov 2026 · Invoices",
      "Nov 2026 · Days",
      "Total · Invoices",
    ]
  );
  assert.deepEqual(table.totals, { "n@0": 2, "n@1": 5, "n@total": 7 });
});

test("too many values across: the first shown, the rest said not shown", () => {
  const rows = Array.from({ length: 30 }, (_, i) => [
    "Agra",
    `S${String(i).padStart(2, "0")}`,
    i,
  ]);
  const { table, notes } = chart_config(
    "Table",
    [CUSTOMER, STATE, INVOICES],
    rows,
    {
      across: "status",
    }
  );
  assert.equal(table.columns.length, 1 + MAX_ACROSS_CELLS);
  assert.deepEqual(notes, [
    `S${MAX_ACROSS_CELLS} and ${29 - MAX_ACROSS_CELLS} more not shown.`,
  ]);
});

test("a grouping across the result no longer has, or one grouping alone: the plain table", () => {
  const gone = chart_config("Table", [CUSTOMER, INVOICES], [["Agra", 4]], {
    across: "status",
  });
  assert.equal(gone.table.across, undefined);
  assert.deepEqual(
    gone.table.columns.map((c) => c.name),
    ["customer", "n"]
  );
  const alone = chart_config("Table", [STATE, INVOICES], [["Paid", 4]], {
    across: "status",
  });
  assert.equal(alone.table.across, undefined);
});

test("amounts across in two currencies: a row per currency, a total per currency, never one sum (U1)", () => {
  const net = {
    name: "net",
    label: "Net",
    kind: "metric",
    fieldtype: "Currency",
    aggregate: "sum",
    currency_field: "currency",
  };
  const cur = {
    name: "currency",
    label: "Currency",
    kind: "group",
    currency_group: true,
  };
  const { table } = chart_config(
    "Table",
    [CUSTOMER, STATE, cur, net],
    [
      ["Agra", "Paid", "INR", 100],
      ["Agra", "Overdue", "INR", 50],
      ["Bina", "Paid", "USD", 7],
      ["Cora", "Paid", "USD", 3],
    ],
    { across: "status", total_column: true },
    { locale: "en-US" }
  );
  assert.deepEqual(
    table.rows.map((r) => [r.customer, r.currency, r["net@total"]]),
    [
      ["Agra", "INR", 150],
      ["Bina", "USD", 7],
      ["Cora", "USD", 3],
    ]
  );
  assert.equal(table.totals?.["net@0"], undefined);
  assert.equal(table.total_texts["net@0"].length, 2);
});

test("a colour scale across spans every cell of its value", () => {
  const { table } = chart_config("Table", [CUSTOMER, STATE, INVOICES], BY_TWO, {
    across: "status",
    color_scale: { n: "sequential" },
  });
  assert.deepEqual(table.shade["n@0"], { lo: 1, hi: 3 });
  assert.deepEqual(table.shade["n@1"], { lo: 1, hi: 3 });
});

test("a grouping that keeps currencies apart never goes across: the plain table, no sum of ₹ and $ (U1)", () => {
  const company = {
    name: "company",
    label: "Company",
    kind: "group",
    currency_group: true,
  };
  const net = {
    name: "net",
    label: "Net",
    kind: "metric",
    fieldtype: "Currency",
    aggregate: "sum",
    currency_by: {
      field: "company",
      currencies: { "In Co": "INR", "US Co": "USD" },
    },
  };
  const { table } = chart_config(
    "Table",
    [CUSTOMER, company, net],
    [
      ["A", "In Co", 100],
      ["A", "US Co", 5],
      ["B", "In Co", 7],
    ],
    { across: "company", total_column: true }
  );
  assert.equal(table.across, undefined);
  assert.ok(!table.columns.some((c) => c.name.endsWith("@total")));
  assert.equal(goes_across(company, [CUSTOMER, company, net]), false);
  assert.equal(goes_across(CUSTOMER, [CUSTOMER, company, net]), true);
});

test("past the cap, a row's total still adds every value across, as its drill reads", () => {
  const rows = Array.from({ length: 30 }, (_, i) => [
    "Agra",
    `S${String(i).padStart(2, "0")}`,
    1,
  ]);
  const { table } = chart_config("Table", [CUSTOMER, STATE, INVOICES], rows, {
    across: "status",
    total_column: true,
  });
  assert.equal(table.rows[0]["n@total"], 30);
});

test("a value in one currency says so in the card's words, and why it shows in each currency in its note (tickets 210, 212)", () => {
  const converted = [{ metric: "mrr", to: "USD", rates: "Rates" }];
  const not_converted = [
    {
      metric: "mrr",
      to: "USD",
      rates: "Rates",
      not_converted:
        "No rate from INR to USD on or before 03-01-2025 in <strong>Rates</strong>",
    },
  ];
  assert.equal(convert_words(converted), " · in USD, at each day's rate");
  assert.equal(convert_words(not_converted), " · in each currency");
  // a page whose note says it does not say it twice
  assert.equal(convert_words(not_converted, {}, { why_said: true }), "");
  assert.equal(
    convert_words(converted, {}, { why_said: true }),
    " · in USD, at each day's rate"
  );
  assert.equal(convert_words(undefined), "");
  assert.equal(convert_note(converted), "");
  assert.equal(
    convert_note(not_converted),
    "In each currency: No rate from INR to USD on or before 03-01-2025 in Rates"
  );
  assert.equal(convert_note(undefined), "");
  assert.equal(
    result_note({
      convert: converted,
      limited_by: [{ doctype: "Company", values: ["K"], count: 1 }],
    }),
    "Shows only what you can read: K"
  );
});

describe("a value its own age rule cuts (ticket 220, N4)", () => {
  test("its cell in the cut period says the last day it counts; the others read as they are", () => {
    const month = { ...MONTH, interval: "month" };
    const rows = [
      ["2026-10-01", 10, 3],
      ["2026-11-01", 20, 4],
    ];
    const partial = {
      values: { Invoices: { period: "2026-11-01", to: "2026-11-08" } },
    };
    const table = chart_config(
      "Table",
      [month, SALES, COUNT],
      rows,
      {},
      { ...ENV, partial }
    ).table;
    const invoices = table.columns.find((c) => c.name === "Invoices");
    const sales = table.columns.find((c) => c.name === "Net Sales");
    const [oct, nov] = table.rows;
    assert.equal(invoices.format(nov.Invoices, nov), "4 (to Nov 8)");
    assert.equal(invoices.format(oct.Invoices, oct), "3");
    assert.ok(!sales.format(nov["Net Sales"], nov).includes("to Nov"));
    // a total row has no period: its figure reads as it is
    assert.equal(invoices.format(7), "7");
  });
});

describe("a funnel: the values in order, each a stage (ticket 224)", () => {
  const stage = (name) => ({
    name,
    label: name,
    kind: "metric",
    fieldtype: "Int",
    format: "Number",
    precision: 0,
  });
  const STAGES = ["Signed up", "Set up", "Active on day 7", "Paid"].map(stage);

  test("each value is a stage, in the result's order, with its label and number", () => {
    const config = chart_config(
      "Funnel",
      STAGES,
      [[2996, 1384, 446, 156]],
      {},
      ENV
    );
    assert.equal(config.type, "funnel");
    assert.equal(config.refused, undefined);
    assert.deepEqual(config.component_props.data, [
      { category: "Signed up", value: 2996 },
      { category: "Set up", value: 1384 },
      { category: "Active on day 7", value: 446 },
      { category: "Paid", value: 156 },
    ]);
    assert.equal(config.component_props.format(2996), "2,996");
    // frappe-ui's share under each stage is said once: of the first (ticket 227)
    assert.deepEqual(config.notes, [
      "The share under each stage is of Signed up (2,996).",
    ]);
  });

  test("a stage that counts more than the one before is drawn, and said", () => {
    const config = chart_config(
      "Funnel",
      STAGES,
      [[2996, 1384, 446, 710]],
      {},
      ENV
    );
    assert.equal(config.component_props.data.length, 4);
    assert.deepEqual(config.notes, [
      "Paid counts more than Active on day 7: its condition is not within the stage before.",
      "The share under each stage is of Signed up (2,996).",
    ]);
  });

  test("a click on a stage reads its value", () => {
    const config = chart_config(
      "Funnel",
      STAGES,
      [[2996, 1384, 446, 156]],
      {},
      ENV
    );
    const point = point_for_event(config, { name: "Set up", value: 1384 });
    assert.equal(point.metric, "Set up");
    assert.equal(point.value, 1384);
  });

  test("it refuses a group, one value, and values of two units", () => {
    const grouped = chart_config(
      "Funnel",
      [GROUP, COUNT, COUNT],
      [["A", 1, 1]],
      {},
      ENV
    );
    assert.match(grouped.refused, /take out the Group By/);
    assert.deepEqual(grouped.component_props.data, []);
    const over_time = chart_config(
      "Funnel",
      [MONTH, COUNT],
      [["2026-01-01", 1]],
      {},
      ENV
    );
    assert.match(over_time.refused, /take out the Group By/);
    const one = chart_config("Funnel", [COUNT], [[3]], {}, ENV);
    assert.match(one.refused, /two values or more/);
    const counted = { ...COUNT, aggregate: "count" };
    const average = { ...COUNT, name: "Days", label: "Days", aggregate: "avg" };
    assert.match(
      chart_config("Funnel", [counted, average], [[3, 20.5]], {}, ENV).refused,
      /Days is not in the unit of Invoices/
    );
    const mixed = chart_config("Funnel", [COUNT, SALES], [[3, 100]], {}, ENV);
    assert.equal(
      mixed.refused,
      "A funnel's stages are of one unit: Net Sales is not in the unit of Invoices."
    );
  });
});

// a level in a table read across (ticket 227): its total over the periods is the last one read
const LEVEL_RR = {
  name: "rr",
  label: "Recurring Revenue",
  kind: "metric",
  fieldtype: "Currency",
  aggregate: "sum",
  over_time: "snapshot",
  grain: "month",
  at: {
    "2026-10-01": "2026-10-01",
    "2026-11-01": "2026-11-01",
    "2026-12-01": "2026-12-01",
  },
};
const LEVEL_MONTH = {
  name: "period",
  label: "Month",
  kind: "time",
  interval: "month",
};
const LEVEL_ROWS = [
  ["2026-10-01", "Agra", 10],
  ["2026-10-01", "Bina", 5],
  ["2026-11-01", "Agra", 12],
  ["2026-12-01", "Agra", 15],
  ["2026-12-01", "Bina", 7],
];

test("a level with its months across: a row's total is its last month, labelled with it", () => {
  const { table } = chart_config(
    "Table",
    [LEVEL_MONTH, CUSTOMER, LEVEL_RR],
    LEVEL_ROWS,
    {
      across: "period",
      total_column: true,
    },
    { locale: "en-US" }
  );
  const total = table.columns.find((c) => c.name === "rr@total");
  assert.equal(total.label, "Total, at Dec 2026");
  assert.deepEqual(
    table.rows.map((r) => [r.customer, r["rr@total"]]),
    [
      ["Agra", 15],
      ["Bina", 7],
    ]
  );
  // down a month the groups add up: 22 in December, 22 in all
  assert.equal(table.totals["rr@2"], 22);
  assert.equal(table.totals["rr@total"], 22);
  assert.equal(table.total_label, "Total");
});

test("a saved Metric's level across months: the engine's total is under its last month alone", () => {
  // a saved Metric's column says no aggregate: the screen cannot add it, the engine's total is
  // every row at the last month read
  const saved = { ...LEVEL_RR, aggregate: null };
  const { table } = chart_config(
    "Table",
    [LEVEL_MONTH, CUSTOMER, saved],
    LEVEL_ROWS,
    { across: "period" },
    { locale: "en-US", totals: { rr: 22 } }
  );
  assert.deepEqual(table.totals, { "rr@2": 22 });
  assert.equal(table.total_label, "Total");
});

test("a level with its months down: the Total row is the last month's rows, labelled with it", () => {
  const { table } = chart_config(
    "Table",
    [LEVEL_MONTH, CUSTOMER, LEVEL_RR],
    LEVEL_ROWS,
    {
      across: "customer",
      total_column: true,
    },
    { locale: "en-US" }
  );
  assert.equal(table.total_label, "Total, at Dec 2026");
  // Agra's December, not 10 + 12 + 15
  assert.equal(table.totals["rr@0"], 15);
  assert.equal(table.totals["rr@1"], 7);
  // a month's total across its customers adds up
  assert.equal(
    table.rows.find((r) => r.period === "2026-12-01")["rr@total"],
    22
  );
  assert.equal(table.totals["rr@total"], 22);
});

test("a quarter of a monthly level: the Total says the month it read", () => {
  const quarter = { ...LEVEL_MONTH, interval: "quarter" };
  const level = {
    ...LEVEL_RR,
    at: { "2026-07-01": "2026-09-01", "2026-10-01": "2026-12-01" },
  };
  const { table } = chart_config(
    "Table",
    [quarter, CUSTOMER, level],
    [
      ["2026-07-01", "Agra", 9],
      ["2026-10-01", "Agra", 15],
    ],
    { across: "period", total_column: true },
    { locale: "en-US" }
  );
  assert.equal(
    table.columns.find((c) => c.name === "rr@total").label,
    "Total, at Dec 2026"
  );
  assert.equal(table.rows[0]["rr@total"], 15);
});

test("a table of levels by month: its Total row is the last month's, every value of it (ticket 227)", () => {
  const at = { "2026-11-01": "2026-11-01", "2026-12-01": "2026-12-01" };
  const level = { ...LEVEL_RR, total: "last", aggregate: null, at };
  const before = {
    ...level,
    name: "rr3",
    label: "3 months before",
    offset: { periods: 3 },
  };
  const change = {
    ...level,
    name: "ch",
    label: "Change",
    show_as: "percent_change",
    fieldtype: "Percent",
    format: "Percent",
  };
  const { table } = chart_config(
    "Table",
    [LEVEL_MONTH, level, before, change],
    [
      ["2026-11-01", 78271.56, 49840.05, 57.0],
      ["2026-12-01", 89508.7, 62261.87, 43.8],
    ],
    {},
    { locale: "en-US" }
  );
  assert.equal(table.total_label, "Total, at Dec 2026");
  assert.deepEqual(table.totals, { rr: 89508.7, rr3: 62261.87, ch: 43.8 });
});

test("a Table's filter row narrows its rows by what the reader types, and the total adds up those (ticket 244)", () => {
  const AVG = {
    name: "avg",
    label: "Average",
    kind: "metric",
    aggregate: "avg",
    fieldtype: "Currency",
    format: "Currency",
  };
  const rows = [
    ["Retail", 2, 10],
    ["Wholesale", 3, 30],
    ["Retail Online", 4, 20],
  ];
  const draw = (options, narrow) =>
    chart_config("Table", [GROUP, COUNT, AVG], rows, options, {
      ...ENV,
      totals: { avg: 21 },
      narrow,
    }).table;
  // without the option no row of filters, and a typed text narrows nothing
  assert.equal(draw({}, { customer_group: "retail" }).filters, null);
  assert.equal(draw({}, { customer_group: "retail" }).rows.length, 3);
  const all = draw({ filter_row: true }, {});
  assert.deepEqual(all.filters, ["customer_group"]);
  assert.deepEqual(all.totals, { Invoices: 9, avg: 21 });
  // case aside, by the text drawn; the engine's total of an average is of every row: none
  const some = draw({ filter_row: true }, { customer_group: " RETAIL " });
  assert.deepEqual(
    some.rows.map((r) => r.customer_group),
    ["Retail", "Retail Online"]
  );
  assert.deepEqual(some.totals, { Invoices: 6 });
  assert.equal(some.read, 3);
  // narrowed to nothing: no rows, and still read (the filter row stays to be cleared)
  const none = draw({ filter_row: true }, { customer_group: "export" });
  assert.equal(none.rows.length, 0);
  assert.equal(none.read, 3);
  assert.equal(none.totals, null);
});

test("a Table across narrows its rows down, every value across kept (ticket 244)", () => {
  const { table } = chart_config(
    "Table",
    [CUSTOMER, STATE, INVOICES],
    BY_TWO,
    { across: "status", filter_row: true, total_column: true },
    { narrow: { customer: "agr", status: "paid" } }
  );
  // the grouping across has no filter: its values are columns
  assert.deepEqual(table.filters, ["customer"]);
  assert.deepEqual(
    table.rows.map((r) => [r.customer, r["n@0"], r["n@1"], r["n@total"]]),
    [["Agra", 3, 1, 4]]
  );
  assert.equal(table.columns.filter((c) => c.across).length, 2);
  assert.equal(table.read, 2);
});

test("a colour scale centred on zero: below it one way, above it the other, zero untinted (ticket 244)", () => {
  const GROWTH = {
    ...COUNT,
    name: "growth",
    label: "Growth",
    format: "Percent",
  };
  const { table } = chart_config(
    "Table",
    [GROUP, GROWTH],
    [
      ["A", -5],
      ["B", 0],
      ["C", 2],
      ["D", 10],
    ],
    { color_scale: { growth: "diverging" } },
    ENV
  );
  const scale = table.shade.growth;
  assert.deepEqual(scale, { lo: -5, hi: 10, diverging: true });
  assert.equal(shade_of(scale, 10), 1);
  assert.equal(shade_of(scale, -5), -0.5);
  assert.equal(shade_of(scale, 0), 0);
  assert.equal(shade_of(scale, 2), 0.2);
  assert.equal(shade_of({ lo: 0, hi: 0, diverging: true }, 0), 0);
  // a small negative is no lighter shade of the positives' hue, as the sequential scale reads it
  assert.ok(shade_of(scale, -1) < 0);
  assert.ok(shade_of({ lo: -5, hi: 10 }, -1) > 0);
});

// a trend in a table cell (ticket 249): a value's periods as one line a row

const TREND_MONTH = {
  name: "period",
  label: "Posting Date",
  kind: "time",
  interval: "month",
};
const TREND_ROWS = [
  ["2026-10-01", "Agra", 2, 10],
  ["2026-12-01", "Agra", 6, 30],
  ["2026-11-01", "Agra", 4, 20],
  ["2026-12-01", "Bina", 1, 5],
];

test("a trend: the last period's figure, then a line of every period in time's order", () => {
  const { table } = chart_config(
    "Table",
    [TREND_MONTH, CUSTOMER, INVOICES, DAYS],
    TREND_ROWS,
    { across: "period", trend: ["n"] },
    {
      locale: "en-US",
      partial: { last: { period: "2026-12-01", to: "2026-12-12" } },
      today: "2026-12-12",
    }
  );
  assert.deepEqual(
    table.columns.map((c) => [c.label, c.kind]),
    [
      ["Customer", "group"],
      ["Invoices", "metric"],
      // the running December is a dot apart: the line covers two settled months
      ["2 months · Invoices", "trend"],
      ["Days", "metric"],
    ]
  );
  assert.deepEqual(
    table.rows.map((r) => [r.customer, r["n@2"], r["n@trend"], r["d@2"]]),
    [
      ["Agra", 6, [2, 4, 6], 30],
      ["Bina", 1, [null, null, 1], 5],
    ]
  );
  const line = table.columns[2].trend;
  assert.deepEqual(
    line.points.map((p) => [p.label, p.partial]),
    [
      ["Oct 2026", false],
      ["Nov 2026", false],
      ["Dec 2026 (to date)", true],
    ]
  );
  assert.equal(line.text(4, table.rows[0]), "4");
  // the total row: the figure adds up, the trend adds each period down; an average has neither
  assert.deepEqual(table.totals, { "n@2": 7, "n@trend": [2, 4, 7] });
});

test("a trend of one value: its span alone names the column; a value that does not add up has no trend total", () => {
  const { table } = chart_config(
    "Table",
    [TREND_MONTH, CUSTOMER, DAYS],
    TREND_ROWS.map(([p, c, , d]) => [p, c, d]),
    { across: "period", trend: ["d"] }
  );
  assert.deepEqual(
    table.columns.map((c) => c.label),
    ["Customer", "Days", "3 months"]
  );
  assert.equal(table.totals, null);
});

test("a trend narrowed by the filter row adds only the rows shown", () => {
  const { table } = chart_config(
    "Table",
    [TREND_MONTH, CUSTOMER, INVOICES],
    TREND_ROWS.map(([p, c, n]) => [p, c, n]),
    { across: "period", trend: ["n"], filter_row: true },
    { narrow: { customer: "bin" } }
  );
  assert.deepEqual(
    table.rows.map((r) => r.customer),
    ["Bina"]
  );
  assert.equal(table.totals, null);
});

test("a trend is drawn only across a time; across a grouping, or in an export, the columns stay", () => {
  const plain = chart_config("Table", [CUSTOMER, STATE, INVOICES], BY_TWO, {
    across: "status",
    trend: ["n"],
  });
  assert.deepEqual(
    plain.table.columns.map((c) => c.label),
    ["Customer", "Paid", "Overdue"]
  );
  const exported = chart_config(
    "Table",
    [TREND_MONTH, CUSTOMER, INVOICES],
    TREND_ROWS.map(([p, c, n]) => [p, c, n]),
    { across: "period", trend: ["n"] },
    { locale: "en-US", all_across: true }
  );
  assert.deepEqual(
    exported.table.columns.map((c) => c.label),
    ["Customer", "Oct 2026", "Nov 2026", "Dec 2026"]
  );
});
