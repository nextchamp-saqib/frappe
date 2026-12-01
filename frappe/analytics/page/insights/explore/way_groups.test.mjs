import { test } from "node:test";
import assert from "node:assert/strict";

import {
  keep_as_own,
  mark_way_groups,
  way_group_keys,
  without_way_groups,
} from "./way_groups.js";

const step = (group) => ({
  source: { type: "DocType", name: "Purchase Order" },
  group,
  numbers: [],
});

test("critic 7 #8: a way's groupings are known from the saved steps, after a reload", () => {
  const before = step([{ field: "supplier" }]);
  const taken = mark_way_groups(
    step([{ field: "supplier" }, { field: "currency" }]),
    before,
    "per_currency"
  );
  // as a chart's options.explore or a kept draft hold it
  const saved = JSON.parse(JSON.stringify([taken]));
  assert.deepEqual([...way_group_keys(saved)], ["0:currency"]);
  assert.deepEqual(without_way_groups(saved[0]), {
    group: [{ field: "supplier" }],
    way: "per_currency",
    count: 1,
  });
  // kept as the person's, it is no longer the way's
  assert.deepEqual(keep_as_own(saved[0], "currency"), [
    { field: "supplier" },
    { field: "currency" },
  ]);
});

test("a chart saved before the mark has no way's groupings: they are the person's", () => {
  const old = [step([{ field: "currency" }])];
  assert.equal(way_group_keys(old).size, 0);
  assert.equal(without_way_groups(old[0]).way, null);
  assert.equal(without_way_groups(old[0]).group.length, 1);
});
