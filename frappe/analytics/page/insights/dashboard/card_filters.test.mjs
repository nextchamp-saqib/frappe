// node --test frappe/analytics/page/insights/dashboard/card_filters.test.mjs
import assert from "node:assert/strict";
import test from "node:test";

import { filters_after_removal } from "./card_filters.js";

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
