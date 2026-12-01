// node --test frappe/analytics/page/insights/explore/ranges.test.mjs
import assert from "node:assert/strict";
import test from "node:test";

import {
  ranges_kind,
  site_number,
  steps_problem,
  steps_ranges,
  yes_no_ranges,
  ranges_overlap,
  proposed_ranges,
} from "./ranges.js";

test("steps of a size are ranges with both ends, then the rest as one", () => {
  const r = steps_ranges({ size: 50000, from: 0, to: 150000 });
  assert.deepEqual(
    r.map(([a, b]) => [a, b]),
    [
      [0, 50000],
      [50000, 100000],
      [100000, 150000],
      [150000, ""],
    ]
  );
  assert.match(r[3][2], /and more$/);
  // no end: ten steps, then the rest
  assert.equal(steps_ranges({ size: 10 }).length, 11);
});

test("steps that cannot be made say why", () => {
  assert.match(steps_problem({ size: "" }), /size of a step/);
  assert.match(steps_problem({ size: 1, from: 5, to: 2 }), /To:/);
  assert.match(
    steps_problem({ size: 1, from: 0, to: 100 }),
    /more than 19 steps/
  );
  assert.equal(steps_problem({ size: 50000, to: 500000 }), "");
});

test("a reopened group says what it was made as", () => {
  assert.deepEqual(ranges_kind(steps_ranges({ size: 50000, to: 150000 })), {
    kind: "steps",
    size: 50000,
    from: 0,
    to: 150000,
  });
  assert.deepEqual(ranges_kind(steps_ranges({ size: 5 })), {
    kind: "steps",
    size: 5,
    from: 0,
    to: "",
  });
  assert.deepEqual(ranges_kind(yes_no_ranges()), { kind: "yes_no" });
  assert.deepEqual(
    ranges_kind([
      [0, 0, "invoice"],
      [1, 1, "credit note"],
    ]),
    { kind: "ranges" }
  );
  // as the spec gives them back: numbers, an open end as ""
  const back = steps_ranges({ size: 2, to: 4 }).map(([a, b, l]) => [
    a,
    b === "" ? "" : b,
    l,
  ]);
  assert.equal(ranges_kind(back).kind, "steps");
});

test("the ends are written as the site writes numbers, and still read back as steps", () => {
  const num = site_number({
    locale: "en-IN",
    number_formats: { number_format: "#,##,###.##" },
  });
  const r = steps_ranges({ size: 100000, from: 0, to: 200000 }, undefined, num);
  assert.deepEqual(
    r.map((x) => x[2]),
    ["0–1,00,000", "1,00,000–2,00,000", "2,00,000 and more"]
  );
  assert.equal(ranges_kind(r, undefined, num).kind, "steps");
});

test("ranges that share more than an end are found; ranges that only touch are not", () => {
  // steps touch: the shared end is the first's
  assert.equal(
    ranges_overlap([
      [0, 50000],
      [50000, 100000],
      [100000, ""],
    ]),
    null
  );
  assert.equal(
    ranges_overlap([
      [1, 5],
      [6, 20],
      [21, ""],
    ]),
    null
  );
  // 75 is in both: the second would be short with no word
  assert.deepEqual(
    ranges_overlap([
      [0, 100],
      [50, 200],
    ]),
    [0, 1]
  );
  // an open end reaches every number past it
  assert.deepEqual(
    ranges_overlap([
      ["", 10],
      [20, 30],
      [25, ""],
    ]),
    [1, 2]
  );
  assert.deepEqual(
    ranges_overlap([
      [-50000, 0],
      ["", -1000],
    ]),
    [0, 1]
  );
});

test("critic 6 #20: the ranges proposed are drawn from the field's own lowest and highest values", () => {
  // an amount up to 48 lakh: three ranges of 20 lakh from 0, the last open
  assert.deepEqual(proposed_ranges(12.5, 4_812_345), [
    [0, 2_000_000],
    [2_000_000, 4_000_000],
    [4_000_000, ""],
  ]);
  // a quantity with returns below 0: what is below 0 first
  assert.deepEqual(proposed_ranges(-174, 5966), [
    ["", 0],
    [0, 2000],
    [2000, 4000],
    [4000, ""],
  ]);
  // a small count
  assert.deepEqual(proposed_ranges(1, 7), [
    [0, 2],
    [2, 4],
    [4, ""],
  ]);
  // values far from 0 start near their lowest; a rate under 1 rounds to tenths
  assert.deepEqual(proposed_ranges(1000, 1100), [
    [1000, 1025],
    [1025, 1050],
    [1050, ""],
  ]);
  assert.deepEqual(proposed_ranges(0, 0.3), [
    [0, 0.1],
    [0.1, 0.2],
    [0.2, ""],
  ]);
  // a step rounded up would start the open range above every value (sums per customer up to
  // 90,000 in steps of 50,000): the step is rounded down instead
  assert.deepEqual(proposed_ranges(3, 90_000), [
    [0, 25_000],
    [25_000, 50_000],
    [50_000, ""],
  ]);
  for (const [lo, hi] of [
    [0, 1],
    [1, 2],
    [0, 7],
    [3, 31],
    [1000, 1100],
    [0, 0.3],
    [0.5, 0.9],
    [12, 6001],
    [-5, 99],
    [17, 449_999],
    [0, 1_000_000],
    [2_500, 2_501],
    [0, 89_999.5],
  ]) {
    const r = proposed_ranges(lo, hi);
    // the open range holds the highest value
    assert.ok(r.at(-1)[0] < hi, `${lo}–${hi}: ${JSON.stringify(r)}`);
    assert.equal(ranges_overlap(r), null);
  }
  // every value the same, or none: nothing to propose from
  assert.equal(proposed_ranges(5, 5), null);
  assert.equal(proposed_ranges(null, null), null);
  // what it proposes never overlaps
  assert.equal(ranges_overlap(proposed_ranges(-174, 5966)), null);
});
