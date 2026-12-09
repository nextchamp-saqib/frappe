// node --test frappe/analytics/page/insights/explore/order.test.mjs
import assert from "node:assert/strict";
import test from "node:test";

import {
  new_step,
  orders_of,
  sort_of,
  steps_from_spec,
  to_spec,
  with_rank,
} from "./state.js";
import {
  dir_words,
  flipped,
  head_sorted,
  list_order_columns,
  moved_order,
  order_columns,
  order_rows,
  show_about,
  show_change,
  show_label,
  show_key,
  show_level,
  unused_columns,
  with_column,
  with_order,
  with_values,
  without_order,
  order_words,
  orderable_groups,
  other_refusal,
  show_words,
  values_to_order,
} from "./order.js";

const SI = { type: "DocType", name: "Sales Invoice" };
const label_of = (f) =>
  ({
    customer: "Customer",
    posting_date: "Posting Date",
    territory: "Territory",
  }[f] || f);
function parts(step) {
  const labels = step.numbers.length
    ? step.numbers.map((n) => n.label)
    : ["Count"];
  return {
    groups: orderable_groups(step, label_of),
    labels,
    names: labels.map((l) => [l, l.toLowerCase()]),
  };
}

test("at rest the items say what holds: A to Z and All; a limit ranks by the first value", () => {
  const s = new_step(SI);
  s.group = [{ field: "customer" }];
  assert.equal(order_words(s, parts(s)), "A to Z");
  assert.equal(show_words(s, parts(s)), "All");
  s.limit = 15;
  assert.equal(order_words(s, parts(s)), "High to low");
  assert.equal(show_words(s, parts(s)), "Top 15");
  s.other = true;
  assert.equal(show_words(s, parts(s)), "Top 15 + Other");
  // the engine takes the first N of each currency the groups keep apart (critic 5 A-12)
  s.other = false;
  assert.equal(
    show_words(s, parts(s), undefined, { each_currency: true }),
    "Top 15 in each currency"
  );
});

test("a sort reads back by a value's label or key, a grouping, or My order", () => {
  const s = new_step(SI);
  s.group = [{ field: "customer" }];
  s.sort = { by: "count", order: "asc" };
  assert.equal(order_words(s, parts(s)), "Low to high");
  s.limit = 5;
  // the order arranges the rows; Show's rank picks them (ticket 234)
  assert.equal(show_words(s, parts(s)), "Top 5");
  s.rank = { by: "count", order: "asc" };
  assert.equal(show_words(s, parts(s)), "Bottom 5");
  s.sort = { by: "Count", order: "desc" };
  assert.equal(order_words(s, parts(s)), "High to low");
  s.sort = { by: "customer", order: "desc" };
  assert.equal(order_words(s, parts(s)), "Z to A");
  s.sort = { by: "customer", order: "asc", values: ["B", "A"] };
  assert.equal(order_words(s, parts(s)), "My order");
});

test("with a date by its grain, the order and the limit name the grouping they are for", () => {
  const s = new_step(SI);
  s.group = [
    { field: "posting_date", interval: "Weekly" },
    { field: "customer" },
  ];
  assert.deepEqual(
    orderable_groups(s, label_of).map((g) => g.column),
    ["customer"]
  );
  s.sort = { by: "Count", order: "desc" };
  assert.equal(order_words(s, parts(s)), "Customer: high to low");
  s.sort = { by: "customer", order: "asc" };
  assert.equal(order_words(s, parts(s)), "Customer: A to Z");
  // two groupings and a value: the rows are ranked, not one grouping (critic 4 F-11)
  s.group = [{ field: "territory" }, { field: "company" }];
  s.sort = { by: "Count", order: "desc" };
  assert.equal(order_words(s, parts(s)), "High to low");
  s.sort = null;
  s.limit = 10;
  assert.equal(order_words(s, parts(s)), "High to low");
});

test("the rest as Other is refused, with the reason, where it cannot be one right number", () => {
  const s = new_step(SI);
  s.group = [{ field: "customer" }];
  assert.equal(other_refusal(s, parts(s)), "");
  s.group = [{ field: "customer" }, { field: "territory" }];
  // the groupings are named, and one a currency way added says why it is there (critic 4 F-16)
  assert.match(
    other_refusal(s, parts(s)),
    /Only with one grouping besides a date/
  );
  assert.match(
    other_refusal(s, { ...parts(s), added: ["territory"] }),
    /Not with amounts in several currencies/
  );
  s.group = [{ field: "customer" }];
  s.numbers = [
    {
      kind: "field",
      aggregate: "Sum",
      field: "grand_total",
      show_as: "percent_of_total",
      label: "Share",
    },
  ];
  assert.match(other_refusal(s, parts(s)), /Share is a share/);
  s.numbers = [];
  s.group = [{ field: "total_range" }];
  s.calculated = [
    {
      fieldname: "total_range",
      label: "Total in ranges",
      ui: { ranges: [[1, 2, "a"]], of: "total" },
    },
  ];
  assert.match(other_refusal(s, parts(s)), /in ranges/);
  assert.equal(order_words(s, parts(s)), "In the ranges' order");
  // a Check by Yes and No says its order in its own names
  s.calculated[0].ui.ranges = [
    [0, 0, "Sale"],
    [1, 1, "Return"],
  ];
  assert.equal(order_words(s, parts(s)), "Sale, then Return");
});

test("My order lists the person's values first, then the result's, never the rest's row", () => {
  const s = new_step(SI);
  s.group = [{ field: "status" }];
  const result = {
    columns: [{ name: "status" }, { name: "count" }],
    rows: [
      ["Closed", 4],
      ["Open", 9],
      [null, 1],
      ["Other", 3],
    ],
    other: true,
  };
  assert.deepEqual(values_to_order(s, "status", result), [
    "Closed",
    "Open",
    null,
  ]);
  s.sort = { by: "status", values: ["Open", "Gone"] };
  assert.deepEqual(values_to_order(s, "status", result), [
    "Open",
    "Gone",
    "Closed",
    null,
  ]);
});

test("critic 5 A-1, C-11: Show says an Other the step cannot hold, and first N taken after a filter", () => {
  const s = new_step(SI);
  s.group = [{ field: "customer" }];
  s.limit = 10;
  s.other = true;
  assert.equal(
    show_words(s, parts(s), undefined, { no_other: true }),
    "Top 10, no Other"
  );
  assert.equal(
    show_words(s, parts(s), undefined, { after: true }),
    "Top 10 after the filter + Other"
  );
  // a second grouping takes Other away: said, not dropped
  s.group.push({ field: "territory" });
  assert.equal(show_words(s, parts(s)), "Top 10, no Other");
  s.other = false;
  assert.equal(show_words(s, parts(s)), "Top 10");
});

test("a status's order is its own, said in its words, not A to Z (critic 7 #32)", () => {
  const s = new_step(SI);
  s.group = [{ field: "docstatus" }];
  const p = parts(s);
  assert.equal(order_words(s, p), "Draft first");
  s.sort = { by: "docstatus", order: "desc" };
  assert.equal(order_words(s, p), "Cancelled first");
  // beside another grouping it is named, its word keeps its capital
  s.group = [{ field: "docstatus" }, { field: "customer" }];
  assert.equal(order_words(s, parts(s)), "docstatus: Cancelled first");
  // a Check, from its field
  const c = new_step(SI);
  c.group = [{ field: "is_return" }];
  const field_of = (f) =>
    f === "is_return" ? { fieldname: f, fieldtype: "Check" } : null;
  const groups = orderable_groups(c, label_of, field_of);
  assert.equal(order_words(c, { ...parts(c), groups }), "No first");
});

// -- pick 37 A: an order's column, its direction on the row, + for the next (ticket 230)

function grouped() {
  const s = new_step(SI);
  s.group = [{ field: "territory" }, { field: "customer" }];
  s.numbers = [
    { kind: "field", aggregate: "Sum", field: "grand_total", label: "Revenue" },
  ];
  return s;
}

test("the columns an order can be by: the groupings, then the values, each once", () => {
  const s = grouped();
  const cols = order_columns(parts(s));
  assert.deepEqual(
    cols.map((c) => [c.key, c.label, c.kind]),
    [
      ["territory", "Territory", "group"],
      ["customer", "Customer", "group"],
      ["revenue", "Revenue", "value"],
    ]
  );
  // a value said in its kind's words, a grouping A to Z
  assert.equal(dir_words(cols[2], "desc"), "High to low");
  assert.equal(dir_words(cols[0], "asc"), "A to Z");
  // + offers only the columns not ordered by yet; a new order starts as most want it
  s.sort = with_order(s, cols[2]);
  assert.deepEqual(s.sort, { by: "revenue", order: "desc" });
  assert.deepEqual(
    unused_columns(s, cols).map((c) => c.key),
    ["territory", "customer"]
  );
  s.sort = with_order(s, cols[0]);
  assert.deepEqual(orders_of(s.sort), [
    { by: "revenue", order: "desc" },
    { by: "territory", order: "asc" },
  ]);
  assert.deepEqual(
    order_rows(s, cols).map((r) => r.column.label),
    ["Revenue", "Territory"]
  );
  // a sort by the value's label (an older chart's) is the same column
  s.sort = { by: "Revenue", order: "asc" };
  assert.equal(order_rows(s, cols)[0].column.key, "revenue");
  assert.equal(unused_columns(s, cols).length, 2);
});

test("a row flips, changes its column, goes, and moves; the next order then comes first", () => {
  const s = grouped();
  const cols = order_columns(parts(s));
  s.sort = sort_of([
    { by: "territory", order: "asc" },
    { by: "revenue", order: "desc" },
  ]);
  assert.equal(
    order_words(s, parts(s)),
    "Territory: A to Z, then Revenue: High to low"
  );
  assert.deepEqual(orders_of(flipped(s, 1))[1], {
    by: "revenue",
    order: "asc",
  });
  assert.deepEqual(orders_of(with_column(s, 0, cols[1]))[0], {
    by: "customer",
    order: "asc",
  });
  assert.deepEqual(moved_order(s, 1, 0), {
    by: "revenue",
    order: "desc",
    then: [{ by: "territory", order: "asc" }],
  });
  assert.deepEqual(without_order(s, 0), { by: "revenue", order: "desc" });
  assert.equal(without_order({ sort: without_order(s, 0) }, 0), null);
});

test("My order lives on a grouping's row; its own column again takes it back to A to Z", () => {
  const s = grouped();
  const cols = order_columns(parts(s));
  s.sort = sort_of([
    { by: "revenue", order: "desc" },
    { by: "customer", order: "asc" },
  ]);
  s.sort = with_values(s, 1, ["B", "A"]);
  assert.deepEqual(orders_of(s.sort)[1], {
    by: "customer",
    order: "asc",
    values: ["B", "A"],
  });
  assert.deepEqual(values_to_order(s, "customer", null), ["B", "A"]);
  assert.deepEqual(orders_of(with_column(s, 1, cols[1]))[1], {
    by: "customer",
    order: "asc",
  });
});

test("a column head puts its column first; the orders there were break its ties", () => {
  const s = grouped();
  s.sort = sort_of([
    { by: "territory", order: "asc" },
    { by: "revenue", order: "desc" },
  ]);
  assert.deepEqual(
    orders_of(head_sorted(s, "revenue", "asc", ["Revenue", "revenue"])),
    [
      { by: "revenue", order: "asc" },
      { by: "territory", order: "asc" },
    ]
  );
  assert.deepEqual(head_sorted({ sort: null }, "customer", "desc"), {
    by: "customer",
    order: "desc",
  });
});

test("a list orders by its fields: a number high to low, a date newest first", () => {
  const cols = list_order_columns([
    { fieldname: "grand_total", label: "Grand Total", fieldtype: "Currency" },
    { fieldname: "posting_date", label: "Posting Date", fieldtype: "Date" },
    { fieldname: "customer", label: "Customer", fieldtype: "Link" },
  ]);
  assert.deepEqual(
    cols.map((c) => dir_words(c, "desc")),
    ["High to low", "Newest first", "Z to A"]
  );
  const s = new_step(SI);
  s.sort = with_order(s, cols[1]);
  assert.deepEqual(s.sort, { by: "posting_date", order: "desc" });
});

// -- pick 38 A: Show as a list of the usual ones, and the rest as Others (ticket 230)

test("Show lists the usual ones; another number the chart holds is its own row", () => {
  const s = grouped();
  s.group = [{ field: "customer" }];
  const level = () => show_level(s, parts(s));
  const keys = () => level().groups[0].items.map((i) => i.label);
  assert.deepEqual(keys(), [
    "All",
    "Top 5",
    "Top 10",
    "Top 20",
    "Bottom 5",
    "Bottom 10",
  ]);
  assert.equal(show_key(s, parts(s)), "all");
  // nothing to make Others of while all show
  assert.equal(level().groups[1].items[0].disabled, true);
  s.limit = 7;
  assert.equal(show_key(s, parts(s)), "top:7");
  assert.deepEqual(keys(), [
    "All",
    "Top 5",
    "Top 7",
    "Top 10",
    "Top 20",
    "Bottom 5",
    "Bottom 10",
  ]);
  assert.equal(level().groups[1].items[0].disabled, false);
  // a rest that cannot be one row says why
  const refused = show_level(s, parts(s), { other_why: "Because" }).groups[1]
    .items[0];
  assert.deepEqual([refused.disabled, refused.title], [true, "Because"]);
  // a grouping first in the order leaves the rows ranked as they were
  s.sort = { by: "customer", order: "asc" };
  assert.ok(!keys().includes("First 7"));
  // the first N by a grouping, as a chart saved before Show ranked kept them
  s.rank = { by: "customer", order: "asc" };
  assert.ok(keys().includes("First 7"));
});

test("Top and Bottom rank by a value; the rest as Others turns on and off", () => {
  const s = grouped();
  s.group = [{ field: "customer" }];
  const p = parts(s);
  // Show writes the rank, never the order (ticket 234): by the first value
  assert.deepEqual(show_change(s, "top:10", p), {
    limit: 10,
    other: false,
    rank: { by: "revenue", order: "desc" },
  });
  assert.deepEqual(show_change(s, "bottom:5", p).rank, {
    by: "revenue",
    order: "asc",
  });
  assert.equal("sort" in show_change(s, "bottom:5", p), false);
  // a grouping first in the order: Top still ranks by the value
  s.sort = { by: "customer", order: "asc" };
  assert.deepEqual(show_change(s, "top:5", p).rank, {
    by: "revenue",
    order: "desc",
  });
  s.limit = 5;
  assert.equal(show_change(s, "others", p).other, true);
  assert.deepEqual(show_change({ ...s, other: true }, "all", p), {
    limit: null,
    other: false,
    rank: null,
  });
});

test("a change of the order keeps the rows Show picked (ticket 234)", () => {
  const s = grouped();
  s.group = [{ field: "customer" }];
  const p = parts(s);
  Object.assign(s, show_change(s, "top:10", p));
  s.sort = { by: "revenue", order: "desc" };
  const kept = () => [show_key(s, p), to_spec([s], 0).rank_by];
  const top = ["top:10", [{ by: "revenue", order: "desc" }]];
  assert.deepEqual(kept(), top);
  // a flip, a second order, a grouping first, a head click, a drag
  s.sort = flipped(s, 0);
  assert.deepEqual(kept(), top);
  assert.deepEqual(to_spec([s], 0).order_by, [{ by: "revenue", order: "asc" }]);
  s.sort = with_order(s, order_columns(p)[0]);
  assert.deepEqual(kept(), top);
  s.sort = moved_order(s, 0, 1);
  assert.deepEqual(kept(), top);
  s.sort = head_sorted(s, "customer", "desc");
  assert.deepEqual(kept(), top);
  s.sort = without_order(without_order(s, 0), 0);
  assert.deepEqual(kept(), top);
  // with no order of their own, the rows kept show as they rank
  assert.deepEqual(to_spec([s], 0).order_by, [
    { by: "revenue", order: "desc" },
  ]);
  // Bottom 10 on purpose
  Object.assign(s, show_change(s, "bottom:10", p));
  assert.deepEqual(kept(), ["bottom:10", [{ by: "revenue", order: "asc" }]]);
  assert.equal(order_words(s, p), "Low to high");
});

test("a chart saved before Show ranked keeps its rows: its order is its rank (ticket 234)", () => {
  const spec = {
    version: 1,
    metrics: [
      {
        key: "revenue",
        label: "Revenue",
        doctype: "Sales Invoice",
        aggregate: "sum",
        field: "grand_total",
      },
    ],
    group_by: ["customer"],
    order_by: [{ by: "revenue", order: "asc" }],
    limit: 10,
  };
  const [s] = steps_from_spec(spec);
  const p = parts(s);
  assert.equal(show_key(s, p), "bottom:10");
  s.sort = flipped(s, 0);
  assert.equal(show_key(s, p), "bottom:10");
  assert.deepEqual(to_spec([s], 0).rank_by, [{ by: "revenue", order: "asc" }]);
  // the first N A to Z, by a grouping first
  const [g] = steps_from_spec({
    ...spec,
    order_by: [{ by: "customer", order: "asc" }],
  });
  assert.equal(show_key(g, parts(g)), "first:10");
  // a draft kept before steps had a rank
  const draft = {
    ...new_step(SI),
    group: [{ field: "customer" }],
    limit: 5,
    sort: { by: "revenue", order: "asc" },
  };
  delete draft.rank;
  assert.deepEqual(with_rank(draft).rank, { by: "revenue", order: "asc" });
});

test("the Show row says only what shows; how the first N are taken is its hover (ticket 230 review)", () => {
  const s = new_step(SI);
  s.group = [{ field: "customer" }];
  s.limit = 10;
  assert.equal(show_label(s, parts(s)), "Top 10");
  s.other = true;
  assert.equal(show_label(s, parts(s)), "Top 10 + Other");
  assert.equal(show_label(s, parts(s), { no_other: true }), "Top 10");
  assert.equal(
    show_about(s, {
      each_currency: true,
      after: true,
      no_other: "Not with amounts in several currencies",
    }),
    "The first 10 of each currency. Taken from the rows the condition keeps. No Other: Not with amounts in several currencies."
  );
  assert.equal(show_about({ ...s, limit: null }, { each_currency: true }), "");
});
