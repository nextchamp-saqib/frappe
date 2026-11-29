// node --test frappe/analytics/page/insights/dashboard/filter_pick.test.mjs
import assert from "node:assert/strict";
import test from "node:test";

import { ANY, NOT, picked } from "./filter_pick.js";
import { BETWEEN } from "./periods.js";

test("a reader's pick is the bar's value, and Any clears it (ticket 111, fault 1)", () => {
  assert.deepEqual(picked({ item: { key: "Jaipur Timber Works" }, path: [] }), {
    value: "Jaipur Timber Works",
  });
  assert.deepEqual(picked({ item: { key: ANY }, path: [] }), { value: null });
});

test("two days picked are one value; the Between row alone sets nothing", () => {
  assert.deepEqual(
    picked({ item: null, value: { between: ["2026-01-01", "2026-03-31"] } }),
    { value: "2026-01-01..2026-03-31" }
  );
  assert.equal(picked({ item: { key: BETWEEN } }), null);
  assert.equal(picked({}), null);
});

test("in Edit, the Value step sets the value too", () => {
  const path = [{ key: "value" }];
  assert.deepEqual(picked({ item: { key: "North India" }, path }), {
    value: "North India",
  });
});

test("Where it applies: a card's field, or Not filtered", () => {
  const path = [{ key: "where" }, { key: "chart-1" }, {}];
  assert.deepEqual(
    picked({
      item: {
        key: "Sales Invoice|customer",
        doctype: "Sales Invoice",
        field: "customer",
      },
      path,
    }),
    { where: "chart-1", on: true, field: ["Sales Invoice", "customer"] }
  );
  assert.deepEqual(picked({ item: { key: "__field" }, path }), {
    where: "chart-1",
    on: true,
    field: null,
  });
  assert.deepEqual(picked({ item: { key: NOT }, path }), {
    where: "chart-1",
    on: false,
    field: null,
  });
});
