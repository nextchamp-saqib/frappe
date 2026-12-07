// A level and a year before on the screens (ticket 195): the spec the period's comparison writes
// and reads back, what a chart draws of it, the words after a chart's period, a table's period a
// year before, the Metric page's open-at-month-end, and a dashboard's comparison in its address.
import { test } from "node:test";
import assert from "node:assert/strict";

import { with_year_before, year_before_of } from "./year_before.js";
import {
  auto_chart_type,
  new_step,
  reconcile,
  steps_from_spec,
  to_spec,
} from "./state.js";
import { list_columns, list_rows, year_before } from "./result_columns.js";
import { reading_words, year_before_drawn } from "../chart/chart_config.js";
import {
  metric_fields,
  metric_spec,
  open_span,
} from "../metric/metric_spec.js";
import {
  address_compare,
  card_compare,
  opening_compare,
  stored_compare,
} from "../dashboard/periods.js";

const count = {
  key: "members",
  label: "New members",
  doctype: "Member",
  aggregate: "count",
};

test("beside it: each value, its value a year before and the change on it", () => {
  const out = with_year_before([count], "beside");
  assert.deepEqual(
    out.map((m) => [
      m.key,
      m.label,
      m.offset || null,
      m.show_as || null,
      m.compare || null,
    ]),
    [
      ["members", "New members", null, null, null],
      ["members_year_before", "A year before", "year", null, null],
      ["members_vs_year", "Change", null, "percent_change", "year"],
    ]
  );
  assert.deepEqual(year_before_of(out), { metrics: [count], mode: "beside" });
});

test("the change: each value and its change on a year before, named for each of several", () => {
  const two = [count, { ...count, key: "left", label: "Members who left" }];
  const out = with_year_before(two, "change");
  assert.deepEqual(
    out.map((m) => m.label),
    [
      "New members",
      "New members: % change on a year before",
      "Members who left",
      "Members who left: % change on a year before",
    ]
  );
  assert.deepEqual(year_before_of(out), { metrics: two, mode: "change" });
});

test("a saved Metric named by its name gives keys the spec takes", () => {
  const saved = { metric: "Net Sales" };
  const out = with_year_before([saved], "beside");
  assert.deepEqual(
    out.map((m) => m.key || null),
    [null, "net_sales_year_before", "net_sales_vs_year"]
  );
  assert.deepEqual(year_before_of(out), { metrics: [saved], mode: "beside" });
  // a key the spec takes is at most 64 long
  const long = with_year_before([{ ...count, key: "k".repeat(64) }], "beside");
  assert.ok(long.every((m) => m.key.length <= 64));
});

test("a value shown another way and a formula are not compared", () => {
  const running = { ...count, key: "run", show_as: "running_total" };
  const formula = { key: "f", label: "F", formula: "{members} * 2" };
  const out = with_year_before([count, running, formula], "change");
  assert.deepEqual(
    out.map((m) => m.key),
    ["members", "members_vs_year", "run", "f"]
  );
});

test("a year before in another shape is not the period's: Explore keeps it read only", () => {
  // one value compared and not the other
  const two = [count, { ...count, key: "left", label: "Left" }];
  assert.equal(
    year_before_of([...two, { ...count, key: "y", offset: "year" }]),
    null
  );
  // a value of the period before
  assert.equal(
    year_before_of([count, { ...count, key: "p", offset: "previous" }]),
    null
  );
  assert.deepEqual(year_before_of([count]), { metrics: [count], mode: null });
});

test("a chart's step writes the comparison over time only, and opens on it again", () => {
  const step = new_step({ type: "DocType", name: "Member" });
  step.date_field = "joined_on";
  step.group = [{ field: "joined_on", interval: "Monthly" }];
  step.numbers = [{ kind: "field", aggregate: "Count", id: "a" }];
  step.year_before = "beside";
  const spec = to_spec([step], 0, {
    __: (t, a) => (a ? t.replace("{0}", a[0]) : t),
  });
  assert.equal(spec.version, 2);
  assert.deepEqual(
    spec.metrics.map((m) => m.offset || m.compare || "own"),
    ["own", "year", "year"]
  );
  const [back] = steps_from_spec(spec);
  assert.equal(back.year_before, "beside");
  assert.equal(back.numbers.length, 1);
  // with no date by a grain there are no periods to match
  step.group = [];
  assert.equal(to_spec([step], 0).metrics.length, 1);
});

test("beside it the chart draws the two values; as the change, the change alone", () => {
  const value = { name: "members", kind: "metric" };
  const year = { name: "members_year_before", kind: "metric", offset: "year" };
  const change = {
    name: "members_vs_year",
    kind: "metric",
    show_as: "percent_change",
    compare: "year",
  };
  assert.deepEqual(
    year_before_drawn([value, year, change]).map((m) => m.name),
    ["members", "members_year_before"]
  );
  assert.deepEqual(
    year_before_drawn([value, change]).map((m) => m.name),
    ["members_vs_year"]
  );
  assert.deepEqual(
    year_before_drawn([value]).map((m) => m.name),
    ["members"]
  );
});

test("a chart's period says how its periods read", () => {
  const time = { name: "period", kind: "time", interval: "month" };
  assert.equal(
    reading_words([time, { name: "s", kind: "metric", over_time: "to_date" }]),
    " · at each month's end"
  );
  assert.equal(
    reading_words([
      time,
      { name: "s", kind: "metric" },
      { name: "y", kind: "metric", offset: "year" },
    ]),
    ", beside the same months a year before"
  );
  assert.equal(
    reading_words([
      time,
      { name: "c", kind: "metric", show_as: "percent_change", compare: "year" },
    ]),
    ", against the same months a year before"
  );
  assert.equal(reading_words([time, { name: "s", kind: "metric" }]), "");
});

test("a value a year before says which period it is", () => {
  assert.equal(year_before("2026-11-01", "month"), "2025-11-01");
  assert.equal(year_before("2024-02-29", "day"), "2023-02-28");
  assert.equal(year_before("2026-11-30", "week"), "2025-12-01");
  const columns = [
    { name: "period", kind: "time", interval: "month", fieldtype: "Date" },
    { name: "n", kind: "metric", fieldtype: "Int" },
    { name: "y", kind: "metric", fieldtype: "Int", offset: "year" },
  ];
  const listed = list_columns(columns);
  const [row] = list_rows(columns, [["2026-11-01", 71, 66]], {
    locale: "en-GB",
  });
  assert.equal(row[listed[2].suffix_key], "in Nov 2025");
  assert.equal(listed[1].suffix_key, undefined);
  // a period cut short is compared with the same days a year before, and says so
  const partial = {
    first: { period: "2026-09-01", from: "2026-09-06" },
    last: { period: "2026-12-01", to: "2026-12-06" },
  };
  const cut = list_rows(
    columns,
    [
      ["2026-09-01", 20, 1],
      ["2026-12-01", 0, 6],
    ],
    { locale: "en-GB", partial }
  );
  assert.equal(cut[0][listed[2].suffix_key], "in Sept 2025 (from 6 Sept)");
  assert.equal(cut[1][listed[2].suffix_key], "in Dec 2025 (to 6 Dec)");
});

test("open at month end is stored as what started less what ended so far", () => {
  const page = {
    type: "Aggregate",
    document_type: "HD Ticket",
    aggregate: "Count",
    date_field: "opening_date",
    end_date_field: "resolution_date",
    over_time: "to_date",
    filters: [],
  };
  const spec = metric_spec(page);
  assert.equal(spec.version, 2);
  assert.equal(spec.formula, "{started} - {ended}");
  assert.deepEqual(
    spec.parts.map((p) => [p.key, p.date_field, p.over_time, p.doctype]),
    [
      ["started", "opening_date", "to_date", "HD Ticket"],
      ["ended", "resolution_date", "to_date", "HD Ticket"],
    ]
  );
  assert.ok(open_span(spec));
  const back = metric_fields(spec);
  assert.equal(back.type, "Aggregate");
  assert.equal(back.date_field, "opening_date");
  assert.equal(back.end_date_field, "resolution_date");
  assert.equal(back.over_time, "to_date");
  // a formula of saved Metrics is no open span
  assert.equal(
    open_span({
      formula: "{a} - {b}",
      parts: [
        { key: "a", metric: "A" },
        { key: "b", metric: "B" },
      ],
    }),
    null
  );
  // at month end alone is one balance
  const level = metric_spec({ ...page, end_date_field: null });
  assert.equal(level.over_time, "to_date");
  assert.equal(level.formula, undefined);
});

test("a dashboard's comparison: saved, in the address for a visit, and kept by Save", () => {
  assert.equal(opening_compare(null, "year"), "year");
  assert.equal(opening_compare("previous", "year"), "previous");
  // a visit's "Each card's own" over a saved one
  assert.equal(opening_compare("own", "year"), null);
  assert.equal(opening_compare(null, null), null);
  assert.equal(address_compare("year", "year"), null);
  assert.equal(address_compare("previous", "year"), "previous");
  assert.equal(address_compare(null, "year"), "own");
  assert.equal(address_compare("year", null), "year");
  assert.equal(address_compare(null, null), null);
  assert.equal(stored_compare("year"), "year");
  assert.equal(stored_compare("previous"), "previous");
  assert.equal(stored_compare(null), null);
  assert.equal(card_compare(null), "own");
  assert.equal(card_compare("year"), "year");
});

test("a level by month draws as a line, as its Metric page draws it", () => {
  const step = new_step({ type: "DocType", name: "Stock Ledger Entry" });
  step.group = [{ field: "posting_date", interval: "Monthly" }];
  step.numbers = [{ kind: "saved", name: "Stock on hand", id: "a" }];
  const level = (n) => n.name === "Stock on hand";
  assert.equal(auto_chart_type(step, null, level), "Line");
  assert.equal(auto_chart_type(step), "Bar");
  // beside a value that is not a level, the bars stay
  step.numbers.push({ kind: "saved", name: "Sales", id: "b" });
  assert.equal(auto_chart_type(step, null, level), "Bar");
});

test("a period of Any time takes a year before with it, and says so", () => {
  const step = new_step({ type: "DocType", name: "Member" });
  step.group = [{ field: "joined_on", interval: "Monthly" }];
  step.range = { last: 12, unit: "month" };
  step.year_before = "beside";
  const before = JSON.parse(JSON.stringify([step]));
  assert.equal(reconcile(before, [step]).steps[0].year_before, "beside");
  const any = { ...step, range: null };
  const out = reconcile(before, [any]);
  assert.equal(out.steps[0].year_before, null);
  assert.deepEqual(out.gone, ["A year before"]);
});

test("N periods before: the same two, named by the grain, and read back with N", () => {
  const out = with_year_before([count], "beside", undefined, {
    back: 3,
    grain: "month",
  });
  assert.deepEqual(
    out.map((m) => [m.key, m.label, m.offset || null, m.compare || null]),
    [
      ["members", "New members", null, null],
      ["members_3_before", "3 months before", { periods: 3 }, null],
      ["members_vs_3", "Change", null, { periods: 3 }],
    ]
  );
  assert.deepEqual(year_before_of(out), {
    metrics: [count],
    mode: "beside",
    back: 3,
  });
  const change = with_year_before([count], "change", undefined, {
    back: 2,
    grain: "quarter",
  });
  assert.equal(change[1].label, "% change on 2 quarters before");
  assert.deepEqual(year_before_of(change), {
    metrics: [count],
    mode: "change",
    back: 2,
  });
  // a year before and N periods before in one chart is no shape the period says
  assert.equal(year_before_of([...out, { ...change[1], key: "x" }]), null);
});

test("a step against N periods before writes them, and opens on them", () => {
  const step = new_step({ type: "DocType", name: "Member" });
  step.date_field = "joined_on";
  step.group = [{ field: "joined_on", interval: "Monthly" }];
  step.numbers = [{ kind: "field", aggregate: "Count", id: "a" }];
  step.year_before = "change";
  step.year_back = 6;
  const spec = to_spec([step], 0);
  assert.deepEqual(spec.metrics[1].compare, { periods: 6 });
  const [back] = steps_from_spec(spec);
  assert.equal(back.year_before, "change");
  assert.equal(back.year_back, 6);
});

test("N periods before is drawn and said as a year before is", () => {
  const time = { name: "period", kind: "time", interval: "month" };
  const value = { name: "n", kind: "metric" };
  const back = { name: "n_3_before", kind: "metric", offset: { periods: 3 } };
  const change = {
    name: "n_vs_3",
    kind: "metric",
    show_as: "percent_change",
    compare: { periods: 3 },
  };
  assert.deepEqual(
    year_before_drawn([value, back, change]).map((m) => m.name),
    ["n", "n_3_before"]
  );
  assert.deepEqual(
    year_before_drawn([value, change]).map((m) => m.name),
    ["n_vs_3"]
  );
  assert.equal(
    reading_words([time, value, back, change]),
    ", beside the same months 3 months before"
  );
  assert.equal(
    reading_words([time, change]),
    ", against the same months 3 months before"
  );
});

test("a saved growth gets no value before nor change beside it (ticket 221)", () => {
  const growth = (name) => name === "Growth";
  const metrics = [{ metric: "Revenue" }, { metric: "Growth" }];
  const out = with_year_before(metrics, "beside", undefined, {
    back: 3,
    reads_before: growth,
  });
  assert.deepEqual(
    out.map((m) => m.key || m.metric),
    ["Revenue", "revenue_3_before", "revenue_vs_3", "Growth"]
  );
  // and the spec opens again as "beside it", 3 months before
  const back = year_before_of(out, growth);
  assert.equal(back.mode, "beside");
  assert.equal(back.back, 3);
  assert.deepEqual(back.metrics, metrics);
});
