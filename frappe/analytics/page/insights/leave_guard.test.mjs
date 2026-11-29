// node --test frappe/analytics/page/insights/leave_guard.test.mjs

import assert from "node:assert/strict";
import { test } from "node:test";

import { effectScope, nextTick, ref } from "vue";

import { ask_before_leaving, pending_question } from "./leave_guard.js";

function fake_host() {
  const guards = new Set();
  return {
    guards,
    before_leave(guard) {
      guards.add(guard);
      return () => guards.delete(guard);
    },
    // what desk's router does before it moves
    async may_leave(to) {
      for (const g of guards) if (!(await g(to))) return false;
      return true;
    },
  };
}

test("the host holds the page only while there is unsaved work", () => {
  const host = fake_host();
  const unsaved = ref(false);
  const scope = effectScope();
  scope.run(() =>
    ask_before_leaving(
      host,
      () => unsaved.value,
      () => false
    )
  );
  assert.equal(host.guards.size, 0);
  unsaved.value = true;
  // at once: a Save that navigates in the same tick must find the hold gone
  assert.equal(host.guards.size, 1);
  unsaved.value = false;
  assert.equal(host.guards.size, 0);
  unsaved.value = true;
  scope.stop();
  assert.equal(host.guards.size, 0, "an unmounted screen holds nothing");
});

test("a move asks, and stays when the person says no", async () => {
  const host = fake_host();
  const unsaved = ref(true);
  let answer = false;
  const asked = [];
  const scope = effectScope();
  scope.run(() =>
    ask_before_leaving(
      host,
      () => unsaved.value,
      (to) => {
        asked.push(to);
        return answer;
      }
    )
  );
  assert.equal(await host.may_leave("/desk/insights"), false);
  answer = true;
  assert.equal(await host.may_leave("/desk/insights"), true);
  assert.deepEqual(asked, ["/desk/insights", "/desk/insights"]);
  scope.stop();
});

test("the question is asked in a dialog and answered there", async () => {
  const shown = ref(false);
  const q = pending_question(shown);
  const first = q.ask();
  assert.equal(shown.value, true);
  q.answer(true);
  assert.equal(shown.value, false);
  assert.equal(await first, true);
  const second = q.ask();
  // a second question closes the first as "stay"
  const third = q.ask();
  assert.equal(await second, false);
  q.answer(false);
  assert.equal(await third, false);
  await nextTick();
});
