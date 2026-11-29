// node --test frappe/analytics/page/insights/dashboard/card_filters.test.mjs
import assert from "node:assert/strict";
import test from "node:test";

import {
  clean_filter,
  describe_filters,
  filters_after_removal,
  spec_as_run,
} from "./card_filters.js";

const company = { fieldname: "company", label: "Company" };

test("a filter goes with the last card it reached", () => {
  const named = { ...company, applies_to: ["Sales"] };
  const left = [{ item_type: "Chart", chart: "Orders" }];
  assert.deepEqual(filters_after_removal([named], left, "Sales"), {
    filters: [],
    gone: ["Company"],
  });
  // a filter of every card stays while a chart is left, and goes with the last one
  assert.deepEqual(filters_after_removal([company], left, "Sales"), {
    filters: [company],
    gone: [],
  });
  assert.deepEqual(
    filters_after_removal([company], [{ item_type: "Text" }], "Sales"),
    {
      filters: [],
      gone: ["Company"],
    }
  );
});

test("a filter of several cards keeps the ones left", () => {
  const named = { ...company, applies_to: ["Sales", "Orders"] };
  const left = [{ item_type: "Chart", chart: "Orders" }];
  assert.deepEqual(filters_after_removal([named], left, "Sales").filters, [
    { ...company, applies_to: ["Orders"] },
  ]);
});

test("a chart that is still on the dashboard keeps every filter", () => {
  const named = { ...company, applies_to: ["Sales"] };
  const left = [{ item_type: "Chart", chart: "Sales" }];
  assert.deepEqual(filters_after_removal([named], left, "Sales"), {
    filters: [named],
    gone: [],
  });
});

test("a filter that reaches no card stays when another chart's card goes", () => {
  const none = { ...company, applies_to: [] };
  const left = [{ item_type: "Chart", chart: "Orders" }];
  assert.deepEqual(filters_after_removal([none], left, "Sales"), {
    filters: [none],
    gone: [],
  });
});

test("a card says its own filters in words", () => {
  assert.deepEqual(
    describe_filters(
      [
        ["territory", "=", "South India"],
        ["creation", "timespan", "last month"],
        ["status", "in", ["Paid", "Unpaid", "Overdue"]],
      ],
      {
        label_of: (f) =>
          ({ territory: "Territory", creation: "Created On", status: "Status" }[
            f
          ]),
      }
    ),
    [
      "Territory is South India",
      "Created On Last month",
      "Status is Paid, Unpaid +1",
    ]
  );
});

test("any of several conditions is said, each joined by or", () => {
  assert.deepEqual(
    describe_filters([
      {
        any: [
          ["territory", "=", "North"],
          ["customer_group", "=", "Retail"],
        ],
      },
    ]),
    ["territory is North or customer_group is Retail"]
  );
});

test("a filter on a record keeps its match and its map of fields when the editor saves it", () => {
  const record = {
    label: "Customer",
    fieldname: "customer",
    fieldtype: "Link",
    options: "Customer",
    match: "record",
    fields: {
      "Sales Invoice": "customer",
      "Payment Entry": { field: "party", type_field: "party_type" },
    },
    _open: true,
  };
  const { _open, ...kept } = record;
  assert.deepEqual(clean_filter(record), kept);
});

test("the rows behind a point read the card's interval where its chart has one", () => {
  const trend = {
    metrics: [{ metric: "Net Sales" }],
    time: { interval: "month" },
  };
  assert.deepEqual(spec_as_run(trend, { interval: "week" }).time, {
    interval: "week",
  });
  // a breakdown is not turned into a trend
  const breakdown = {
    metrics: [{ metric: "Net Sales" }],
    group_by: ["territory"],
  };
  assert.equal(spec_as_run(breakdown, { interval: "week" }).time, undefined);
  // an interval the run skipped is not the card's
  assert.deepEqual(
    spec_as_run(trend, { interval: "hour" }, [
      { interval: "hour", reason: "days" },
    ]).time,
    { interval: "month" }
  );
});

test("a document's status reads in words", () => {
  assert.deepEqual(
    describe_filters([["docstatus", "=", 1]], {
      label_of: () => "Document Status",
    }),
    ["Document Status is Submitted"]
  );
  assert.deepEqual(
    describe_filters([["docstatus", "in", [0, 1]]], {
      label_of: () => "Document Status",
    }),
    ["Document Status is Draft, Submitted"]
  );
});
