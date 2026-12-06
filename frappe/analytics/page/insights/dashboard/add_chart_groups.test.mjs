import assert from "node:assert/strict";
import { test } from "node:test";

import { add_chart_groups, chart_hint } from "./add_chart_groups.js";

const g = (label, n = 1) => ({
  label,
  items: Array.from({ length: n }, (_, i) => ({ key: `${label}${i}` })),
});

test("Add Chart offers the often explored and the metrics before 98 saved charts", () => {
  const saved = g("Saved charts", 98);
  const metrics = g("Metrics", 5);
  const doctypes = {
    groups: [g("Often explored", 6), g("Selling", 9)],
    searched: [g("DocTypes", 3)],
  };
  const out = add_chart_groups(saved, metrics, doctypes, "Often explored");
  assert.deepEqual(
    out.groups.map((x) => x.label),
    ["Often explored", "Metrics", "Saved charts", "Selling"]
  );
  // a typed name finds the metric before a chart that took its name
  assert.deepEqual(
    out.searched.map((x) => x.label),
    ["DocTypes", "Metrics", "Saved charts"]
  );
  // no often explored group (a new user): the metrics come first
  const fresh = add_chart_groups(
    saved,
    metrics,
    { groups: [g("Selling")] },
    "Often explored"
  );
  assert.deepEqual(
    fresh.groups.map((x) => x.label),
    ["Metrics", "Saved charts", "Selling"]
  );
});

test("a saved chart another person made says whose it is", () => {
  const ctx = {
    here: new Set(["c1"]),
    twins: new Set(["Net Sales|Number"]),
    user: "Administrator",
  };
  const theirs = {
    name: "f50",
    chart_name: "Net Sales",
    chart_type: "Bar",
    owner: "k@x",
    owner_name: "Kaveri Sales",
  };
  assert.equal(chart_hint(theirs, ctx), "Bar · Kaveri Sales");
  assert.equal(chart_hint({ ...theirs, name: "c1" }, ctx), "on this dashboard");
  const mine = {
    name: "abc",
    chart_name: "Net Sales",
    chart_type: "Number",
    owner: "Administrator",
  };
  assert.equal(chart_hint(mine, ctx), "Number · abc");
  assert.equal(chart_hint({ ...mine, chart_name: "Other" }, ctx), "Number");
});

test("an app's card the site hid says so: picked, it comes back", () => {
  const ctx = {
    here: new Set(["c1"]),
    hidden: new Set(["Sales"]),
    twins: new Set(),
    user: "u",
  };
  assert.equal(
    chart_hint({ name: "Sales", chart_type: "Bar" }, ctx),
    "hidden here"
  );
  // without a layer, no chart is hidden
  assert.equal(
    chart_hint(
      { name: "Sales", chart_type: "Bar" },
      { ...ctx, hidden: undefined }
    ),
    "Bar"
  );
});
