// node --test frappe/analytics/page/insights/explore/kept_work.test.mjs
import assert from "node:assert/strict";
import { describe, test } from "node:test";

import {
  DRAFT,
  keep_aside,
  kept_source,
  newest_kept,
  take_kept,
} from "./kept_work.js";

function storage(entries = {}) {
  const m = new Map(
    Object.entries(entries).map(([k, v]) => [DRAFT + k, JSON.stringify(v)])
  );
  return {
    get length() {
      return m.size;
    },
    key: (i) => [...m.keys()][i] ?? null,
    getItem: (k) => (m.has(k) ? m.get(k) : null),
    setItem: (k, v) => m.set(k, String(v)),
    removeItem: (k) => m.delete(k),
    keys: () => [...m.keys()].map((k) => k.slice(DRAFT.length)).sort(),
  };
}
const work = (doctype, when) => ({
  steps: [{ source: { type: "DocType", name: doctype } }],
  at: 0,
  when,
});

describe("a source picked starts fresh; kept work stays offered (111 trip 7)", () => {
  test("the work on the picked source moves aside, and is the newest offered", () => {
    const s = storage({
      "DocType:Sales Invoice": work("Sales Invoice", 20),
      "DocType:Customer": work("Customer", 10),
      "chart:abc": work("Sales Invoice", 30),
    });
    keep_aside(s, "DocType:Sales Invoice");
    assert.deepEqual(s.keys(), [
      "DocType:Customer",
      "chart:abc",
      "kept:DocType:Sales Invoice",
    ]);
    const newest = newest_kept(s, "DocType:Sales Invoice");
    assert.equal(newest.key, "kept:DocType:Sales Invoice");
    assert.deepEqual(kept_source(newest.draft), {
      type: "DocType",
      name: "Sales Invoice",
    });
  });

  test("nothing kept: nothing offered, and a chart's changes are not offered", () => {
    assert.equal(newest_kept(storage()), null);
    assert.equal(
      newest_kept(storage({ "chart:abc": work("Sales Invoice", 1) })),
      null
    );
    keep_aside(storage(), "DocType:Customer");
  });

  test("Open it takes the work back to its source, and the work there now moves aside", () => {
    const s = storage({
      "kept:DocType:Sales Invoice": work("Sales Invoice", 20),
      "DocType:Sales Invoice": { ...work("Sales Invoice", 25), at: 1 },
    });
    const back = take_kept(
      s,
      "kept:DocType:Sales Invoice",
      "DocType:Sales Invoice"
    );
    assert.equal(back.when, 20);
    assert.equal(
      JSON.parse(s.getItem(DRAFT + "DocType:Sales Invoice")).when,
      20
    );
    assert.equal(
      JSON.parse(s.getItem(DRAFT + "kept:DocType:Sales Invoice")).when,
      25
    );
    assert.equal(take_kept(s, "kept:DocType:Gone", "DocType:Gone"), null);
  });

  test("a storage that throws keeps nothing and offers nothing", () => {
    const broken = {
      length: 1,
      key: () => {
        throw new Error("denied");
      },
      getItem: () => {
        throw new Error("denied");
      },
    };
    assert.equal(newest_kept(broken), null);
    keep_aside(broken, "DocType:Customer");
  });
});
