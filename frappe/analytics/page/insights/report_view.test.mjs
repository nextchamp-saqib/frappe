// node --test frappe/analytics/page/insights/report_view.test.mjs

import assert from "node:assert/strict";
import { describe, test } from "node:test";

import {
  explore_href,
  run_over_chart,
  run_over_words,
} from "./explore_link.js";
import { report_view_href, rows_counted } from "./report_view.js";

const YEAR = ["posting_date", "between", ["2026-01-01", "2026-12-31"]];
const SUBMITTED = ["docstatus", "=", 1];
const drill = (filters, more = {}) => ({
  doctype: "Sales Invoice",
  filters,
  date_field: "posting_date",
  ...more,
});
const query = (href) =>
  Object.fromEntries(new URL(href, "http://x").searchParams);

describe("Open in Report View shows the rows the chart counts", () => {
  test("its filters and its time range, as Desk's list reads them", () => {
    const target = rows_counted({
      result: {
        drill: { a: drill([SUBMITTED, ["company", "=", "Kaveri"], YEAR]) },
      },
    });
    const href = report_view_href(target.doctype, target.filters);
    assert.ok(href.startsWith("/desk/List/Sales%20Invoice/Report?"));
    assert.deepEqual(query(href), {
      docstatus: "1",
      company: "Kaveri",
      posting_date: JSON.stringify(["Between", ["2026-01-01", "2026-12-31"]]),
    });
  });

  test("several conditions on one field are all kept", () => {
    const href = report_view_href("Sales Invoice", [
      ["posting_date", ">=", "2026-01-01"],
      ["posting_date", "<", "2026-02-01"],
    ]);
    assert.deepEqual(JSON.parse(query(href).posting_date), [
      [">=", "2026-01-01"],
      ["<", "2026-02-01"],
    ]);
  });

  test("no filters clears the list's own last ones", () => {
    assert.deepEqual(query(report_view_href("Sales Invoice", [])), {
      reset_filters: "1",
    });
  });

  test("a value that looks like a list stays a value", () => {
    assert.deepEqual(
      JSON.parse(query(report_view_href("Item", [["code", "=", "[A]"]])).code),
      ["=", "[A]"]
    );
  });

  test("values over the same rows open them", () => {
    const one = drill([SUBMITTED, YEAR]);
    assert.equal(
      rows_counted({ result: { drill: { a: one, b: { ...one } } } }).doctype,
      "Sales Invoice"
    );
  });

  test("a condition Desk's list cannot say is said, not dropped", () => {
    assert.equal(
      rows_counted({
        result: {
          drill: { a: drill([YEAR], { derived_filters: [["age", ">", 30]] }) },
        },
      }).reason,
      "condition"
    );
    assert.equal(
      rows_counted({
        result: { drill: { a: drill([["customer.territory", "=", "South"]]) } },
      }).reason,
      "condition"
    );
    assert.equal(
      rows_counted({ rows: { doctype: "Sales Invoice", list_view: null } })
        .reason,
      "condition"
    );
  });

  test("values that count different rows, a child table, or no rows of a DocType", () => {
    const r = rows_counted({
      result: { drill: { a: drill([YEAR]), b: drill([SUBMITTED, YEAR]) } },
    });
    assert.equal(r.reason, "several");
    assert.equal(
      rows_counted({
        result: { drill: { a: drill([["parenttype", "=", "Sales Invoice"]]) } },
      }).reason,
      "child"
    );
    assert.equal(rows_counted({ result: { drill: {} } }).reason, "none");
    assert.equal(rows_counted({}).reason, "none");
  });

  test("a raw list opens with its own list filters", () => {
    const t = rows_counted({
      rows: {
        list_view: {
          doctype: "Sales Invoice",
          filters: [["Sales Invoice", "status", "=", "Paid"]],
        },
      },
    });
    assert.deepEqual(t, {
      doctype: "Sales Invoice",
      filters: [["status", "=", "Paid"]],
    });
  });
});

describe("Open in Explore from a card keeps the chart", () => {
  const spec = {
    version: 1,
    metrics: [{ metric: "Net Sales" }],
    time: { interval: "month" },
  };

  test("the link names the chart and the run over it", () => {
    const shown = { ...spec, filters: [["company", "=", "Kaveri"]] };
    const q = query(explore_href({ chart: "c1", spec: shown }));
    assert.equal(q.chart, "c1");
    assert.deepEqual(JSON.parse(q.spec), shown);
  });

  test("a run that adds nothing is the chart itself", () => {
    const same = {
      time: { interval: "month" },
      metrics: [{ metric: "Net Sales" }],
      version: 1,
    };
    assert.equal(run_over_chart(spec, same), null);
    const period = {
      ...spec,
      time: {
        interval: "month",
        range: { calendar: "current", unit: "quarter" },
      },
    };
    assert.deepEqual(run_over_chart(spec, period), period);
  });

  test("Explore's note names only what the dashboard's run changed", () => {
    const territory = { ...spec, filters: [["territory", "in", ["India"]]] };
    assert.equal(run_over_words(spec, territory), "filters");
    const period = {
      ...spec,
      time: { ...spec.time, range: { calendar: "current", unit: "quarter" } },
    };
    assert.equal(run_over_words(spec, period), "period");
    assert.equal(
      run_over_words(spec, { ...period, filters: territory.filters }),
      "both"
    );
  });
});
