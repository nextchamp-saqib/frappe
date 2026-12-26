import assert from "node:assert/strict";
import test from "node:test";

import { unreachable } from "../src/api/retry.js";

test("a web server that is not there can be asked again, its own refusals cannot", () => {
	assert.ok(unreachable(new TypeError("Failed to fetch")));
	assert.ok(unreachable({ status: 502 }));
	for (const status of [403, 404, 417, 500]) assert.ok(!unreachable({ status }));
});
