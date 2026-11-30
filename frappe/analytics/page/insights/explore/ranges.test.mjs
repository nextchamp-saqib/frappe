// node --test frappe/analytics/page/insights/explore/ranges.test.mjs
import assert from "node:assert/strict";
import test from "node:test";

import {
  ranges_kind,
  site_number,
  steps_problem,
  steps_ranges,
  yes_no_ranges,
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
