import assert from "node:assert/strict"
import test from "node:test"

import { buildItems, initialConversation } from "../src/transcript.js"

const said = (seq, text, source) => ({ type: "user_message", seq, ts: seq, content: [{ type: "text", text }], ...(source && { source }) })
const calls = (seq, ...ids) => ({ type: "assistant_message", seq, ts: seq, content: ids.map((id) => ({ type: "tool_call", id, name: "read", arguments: {} })) })
const result = (seq, id, details = {}) => ({ type: "tool_result", seq, ts: seq, tool_call_id: id, content: "ok", details })
const words = (seq, text) => ({ type: "assistant_message", seq, ts: seq, content: [{ type: "text", text }] })
const conversation = (...entries) => ({ ...initialConversation(), entries })
const kinds = (items) => items.map((item) => item.kind)

const worked = conversation(
	said(1, "Do it."),
	calls(2, "a", "b"),
	result(3, "a", { source: { kind: "note", line: "Started a task" } }),
	result(4, "b"),
	words(21, "Done."),
)

test("by default a host's hooks and layout change nothing", () => {
	const items = buildItems(worked, new Set(), new Set(), { things: [] })
	assert.deepEqual(items, buildItems(worked, new Set(), new Set(), { things: [], drawsThing: null, sourceHidden: null, arrange: null }))
	assert.deepEqual(kinds(items), ["user", "turn-fold", "text", "line", "turn-copy"])
	assert.equal(items[1].label, "Worked for 20s")
	assert.ok(!("steps" in items[1]) && !items.some((item) => "folded" in item))
})

test("a thing the host cannot draw leaves its call a step, and the reply stays out of it", () => {
	const old = conversation(said(1, "x"), words(2, "Here."), calls(3, "a"), result(4, "a", { thing: { name: "gone" } }))
	const items = buildItems(old, new Set(["turn:1"]), new Set(), { things: [], drawsThing: () => false })
	assert.ok(!kinds(items).includes("thing"))
	assert.equal(items.find((item) => item.kind === "group").steps.length, 1)
})
