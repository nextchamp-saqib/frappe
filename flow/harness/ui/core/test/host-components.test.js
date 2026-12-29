import assert from "node:assert/strict"
import test from "node:test"

import { JSDOM } from "jsdom"

// Vue's DOM runtime captures document at import time.
const dom = new JSDOM("<body></body>", { url: "http://localhost" })
for (const name of ["window", "document", "Document", "Element", "SVGElement", "HTMLElement", "Node", "NodeFilter"]) {
	globalThis[name] = dom.window[name]
}
dom.window.HTMLElement.prototype.scrollIntoView = () => {}
// jsdom lacks the inert property that browsers reflect onto the attribute
Object.defineProperty(dom.window.HTMLElement.prototype, "inert", {
	get() {
		return this.hasAttribute("inert")
	},
	set(value) {
		this.toggleAttribute("inert", !!value)
	},
})
globalThis.requestAnimationFrame = (callback) => setTimeout(callback, 0)
const { createApp, h, nextTick, provide, reactive, ref } = await import("vue")
const { dialog, dialogStack, loadComponent } = await import("./helpers/components.js")
const { applyEvent, formatTime, initialConversation } = await import("../src/transcript.js")
const { FlowAPIError } = await import("../src/client.js")
const { useThreadScroll } = await import("../src/thread.js")
const { layout } = await import("../src/layout.js")
const Composer = await loadComponent("Composer")
const ApprovalCard = await loadComponent("ApprovalCard")
const ToolGroup = await loadComponent("ToolGroup")
const MessageList = await loadComponent("MessageList")
const ThreadRows = await loadComponent("ThreadRows")
const EarlierRows = await loadComponent("EarlierRows")
const AskInline = await loadComponent("AskInline")
const ModelButton = await loadComponent("ModelButton")
const SettingsDialog = await loadComponent("SettingsDialog")
const SettingsPage = await loadComponent("SettingsPage")
const SubagentView = await loadComponent("SubagentView")
const TranscriptDialog = await loadComponent("TranscriptDialog")
const WorkspacePanel = await loadComponent("WorkspacePanel")
const EditorView = await loadComponent("EditorView")
const FilesBar = await loadComponent("FilesBar")
const SessionSidebar = await loadComponent("SessionSidebar")
const ModelPalette = await loadComponent("ModelPalette")
const KeyButton = await loadComponent("KeyButton")
const FileMentionPalette = await loadComponent("FileMentionPalette")
const ProvidersDialog = await loadComponent("ProvidersDialog")
const SettingsSkills = await loadComponent("SettingsSkills")
const ChatHeader = await loadComponent("ChatHeader")
const ThoughtStep = await loadComponent("ThoughtStep")
const MarkdownContent = await loadComponent("MarkdownContent")

function mount(t, component, props, flow) {
	const el = document.createElement("div")
	document.body.append(el)
	const app = createApp(component, props)
	app.provide("flow", flow)
	const vm = app.mount(el)
	let mounted = true
	const unmount = () => {
		if (mounted) app.unmount()
		mounted = false
	}
	t.after(() => {
		unmount()
		el.remove()
	})
	return { el, vm, unmount }
}

// jsdom measures nothing: a test that needs boxes stubs them for its duration
const box = (left, top, right, bottom) => ({ left, top, right, bottom, width: right - left, height: bottom - top })
function measure(t, boxes) {
	const protos = { element: dom.window.Element.prototype, range: dom.window.Range.prototype }
	const before = { element: protos.element.getBoundingClientRect, range: protos.range.getBoundingClientRect, lines: protos.range.getClientRects }
	for (const kind of ["element", "range"]) protos[kind].getBoundingClientRect = () => boxes[kind]
	// a text piece's line boxes: what the test lists for its text, else the range's one box
	protos.range.getClientRects = function () {
		if (!this.toString().trim()) return [] // collapsed, or whitespace between blocks
		return boxes.lines?.[this.startContainer.data] ?? [boxes.range]
	}
	t.after(() => {
		for (const kind of ["element", "range"]) protos[kind].getBoundingClientRect = before[kind]
		protos.range.getClientRects = before.lines
	})
}

test("a slash offers skills, mid-message only skills, and puts the one picked where it was typed; a host can turn them off", async (t) => {
	for (const enabled of [true, false]) {
		let loads = 0
		const flow = {
			options: { requireCwd: false, maxAttachments: 10, ...(enabled ? {} : { skillsEnabled: false }) },
			state: reactive({
				prefs: { mode: "ask" }, sessionId: null, session: null, models: [], codeRefs: [], quotes: [], queued: [],
				skills: [{ name: "review", description: "Review files" }], conversation: { sending: [] }, draft: null,
			}),
			loadSkills() { loads++ },
		}
		const { vm, el } = mount(t, Composer, { commands: ["new"], mentions: false }, flow)
		// a new chat's load before any "/", so its first list opens whole
		assert.equal(loads, enabled ? 1 : 0)
		const box = el.querySelector("textarea")
		vm.prefill("/")
		await nextTick()
		assert.ok(el.textContent.includes("Start a fresh conversation"))
		// a skill row reads its name and description, not its /skill: form
		assert.equal(el.textContent.includes("Review files"), enabled)
		assert.ok(!el.textContent.includes("/skill:review"))
		assert.equal(loads, enabled ? 2 : 0)
		vm.prefill("/skill:review investigate")
		await nextTick()
		assert.equal(box.classList.contains("text-transparent"), enabled)
		if (!enabled) continue

		vm.prefill("fix this /")
		await nextTick()
		assert.ok(el.textContent.includes("Review files"))
		assert.ok(!el.textContent.includes("Start a fresh conversation"))
		// a slash no skill matches, like a path, opens nothing
		vm.prefill("see /usr")
		await nextTick()
		assert.ok(!el.querySelector("[data-palette-item]"))
		assert.ok(!el.textContent.includes("No matching commands"))

		vm.prefill("fix /re that")
		await nextTick()
		const loaded = loads
		box.setSelectionRange(7, 7)
		box.dispatchEvent(new window.Event("click"))
		await nextTick()
		// a slash the caret reaches loads them too, as a typed "/" does once the caret passes it
		assert.equal(loads, loaded + 1)
		rowButton(el, "Review files").click()
		await nextTick()
		assert.equal(box.value, "fix /skill:review that")
		assert.equal(el.querySelector(".text-ink-blue-6").textContent, "/skill:review")

		// Escape closes the list and keeps what was typed
		vm.prefill("fix this /")
		await nextTick()
		box.dispatchEvent(new window.KeyboardEvent("keydown", { key: "Escape", bubbles: true }))
		await nextTick()
		assert.ok(!el.querySelector("[data-palette-item]"))
		assert.equal(box.value, "fix this /")
	}
})

const ArgsView = {
	props: ["arguments"],
	setup: (props) => () => h("dl", { "data-test": "args" }, [
		h("dt", "Status"), h("dd", props.arguments.fields.status),
	]),
}
const args = { fields: { status: "Paid" } }

const ResultView = {
	props: ["arguments", "result"],
	setup: (props) => () => h("table", { "data-test": "result" }, [
		h("tr", [h("td", props.arguments.fields.status), h("td", props.result.content)]),
	]),
}

test("an opened tool row shows its output, or a host's views of its arguments and result", async (t) => {
	// no host: the call's display segments; a command opens to itself once streamed in, then to its output
	const bash = reactive({ call: { id: "bash", name: "bash", arguments: { command: "pwd", description: "Print the folder" },
		display: [{ text: "Running command · " }, { text: "Print the folder", arg: "description" }],
	}, result: null, streaming: true })
	const { el } = mount(t, ToolGroup, { steps: [bash] }, { state: {} })
	assert.ok(el.textContent.includes("Running command · Print the folder"))
	assert.equal(el.querySelector("button"), null)
	bash.streaming = false
	await nextTick()
	// its one chevron sits in the icon's place, not after the text
	const row = el.querySelector("button")
	assert.equal(row.querySelectorAll("[class*=lucide-chevron]").length, 1)
	assert.ok(row.firstElementChild.querySelector(".lucide-chevron-right"))
	row.click()
	await nextTick()
	assert.ok(row.querySelector(".lucide-chevron-right").classList.contains("rotate-90"))
	assert.equal(el.querySelector("pre").textContent, "$ pwd")
	bash.result = { content: "/project" }
	await nextTick()
	assert.equal(el.querySelector("pre").textContent, "/project")
	assert.equal(el.querySelector("[data-test=args]"), null)

	// a call opens once its result lands: a host's argument view above the output
	const step = reactive({ call: { id: "c1", name: "update_document", arguments: args } })
	const host = mount(t, ToolGroup, { steps: [step] }, { options: { presentTool: () => ({ argsComponent: ArgsView }) }, state: {} })
	assert.equal(host.el.querySelector("button"), null)
	step.result = { content: "Document updated" }
	await nextTick()
	host.el.querySelector("button").click()
	await nextTick()
	assert.equal(host.el.querySelector("[data-test=args] dd").textContent, "Paid")
	assert.equal(host.el.querySelector("pre").textContent, "Document updated")

	// a host's own result view and stat take the place of both
	const viewed = reactive({ call: { id: "c1", name: "update_document", arguments: args } })
	const presentTool = (name, callArgs, result) => ({
		argsComponent: ArgsView,
		resultComponent: ResultView,
		stat: result ? "3 updated" : "",
	})
	const own = mount(t, ToolGroup, { steps: [viewed] }, { options: { presentTool }, state: {} })
	viewed.result = { content: "3 records" }
	await nextTick()
	own.el.querySelector("button").click()
	await nextTick()
	assert.equal(own.el.querySelector("[data-test=result] td").textContent, "Paid")
	assert.equal(own.el.querySelector("[data-test=args]"), null)
	assert.equal(own.el.querySelector("pre"), null)
	assert.ok(!own.el.textContent.includes("3 updated")) // counts stay off the row
})

test("an approval card names the call and shows what it will do, in a host's own view if it has one", async (t) => {
	const answers = []
	const flow = {
		options: { presentTool: () => ({ title: "Update invoice?", body: "fallback", argsComponent: ArgsView }) },
		answerApproval: (...answer) => answers.push(answer),
	}
	const { el } = mount(t, ApprovalCard, { call: { id: "c1", name: "update_document", args } }, flow)
	assert.ok(el.textContent.includes("Update invoice?"))
	assert.equal(el.querySelector("[data-test=args] dd").textContent, "Paid")
	assert.equal(el.querySelector("pre"), null)
	for (const label of ["Approve", "Deny"]) {
		[...el.querySelectorAll("button")].find((button) => button.textContent === label).click()
	}
	assert.deepEqual(answers, [["c1", "Approve"], ["c1", "Deny"]])

	// without a host: the command it runs, the diff of an edit
	const calls = [
		{ id: "bash", name: "bash", args: { command: "pwd" } },
		{ id: "edit", name: "edit", args: { path: "a.txt", edits: [{ old: "before", new: "after" }] } },
	]
	const standalone = mount(t, { render: () => calls.map((call) => h(ApprovalCard, { call })) }, {}, { options: {} })
	assert.ok(standalone.el.textContent.includes("Run this command?"))
	assert.ok(standalone.el.textContent.includes("Apply 1 edit to a.txt?"))
	assert.ok(!standalone.el.textContent.includes(" of "), "a lone card carries no batch counter")
	assert.deepEqual([...standalone.el.querySelectorAll("pre")].map((pre) => pre.textContent), ["pwd", "- before+ after"])
})

test("a host view that answers its card gets the call and replaces the card's buttons", async (t) => {
	const answers = []
	const AnswersItself = {
		props: ["arguments", "call"],
		setup: (props) => () =>
			h("button", { "data-test": "own", onClick: () => answers.push([props.call.id, "Approve"]) }, "Save"),
	}
	const flow = { options: { presentTool: () => ({ argsComponent: AnswersItself, ownAnswers: true }) } }
	const { el } = mount(t, ApprovalCard, { call: { id: "c7", name: "request_secret", args } }, flow)
	assert.deepEqual([...el.querySelectorAll("button")].map((button) => button.textContent), ["Save"])
	el.querySelector("[data-test=own]").click()
	assert.deepEqual(answers, [["c7", "Approve"]])
})

test("a host view that declares a call prop reads the call and keeps the card's buttons", async (t) => {
	const ReadsPrompt = { props: { arguments: Object, call: Object }, setup: (props) => () => h("p", props.call.prompt) }
	const flow = { options: { presentTool: () => ({ argsComponent: ReadsPrompt }) } }
	const { el } = mount(t, ApprovalCard, { call: { id: "c8", name: "run_action", args, prompt: "Assign To: Add\nToDo: Call the courier" } }, flow)
	assert.ok(el.querySelector("p").textContent.includes("ToDo: Call the courier"))
	assert.deepEqual([...el.querySelectorAll("button")].map((button) => button.textContent), ["Ask for changes", "Deny", "Approve"])
})

test("an answered ask is one line that says the answer and what to, and opens what was asked on one press", async (t) => {
	const thing = { kind: "document", title: "Newsletter (draft)", parts: [{ kind: "rows", rows: [{ label: "Tasks", value: { text: "16 open" } }] }] }
	const card = { say: "I'll send it.", thing, yes: "Send it", no: "Not now" }
	const flow = { options: {}, state: { workspace: { tabs: [] } }, openAsk: () => {} }
	const ask = async (over) => {
		const { el } = mount(t, AskInline, { item: { kind: "ask", id: "c1", name: "send_draft", args: {}, batch: null, answer: "Approve", result: "Done", card, ...over } }, flow)
		await nextTick()
		return el
	}
	const icon = (el) => [...el.querySelector(".flow-slot [class*=lucide-]").classList].find((name) => name.startsWith("lucide-"))
	const reads = (el) => [el.querySelector("button").textContent, icon(el)]

	const approved = await ask()
	assert.deepEqual(reads(approved), ["Approved: Newsletter (draft)", "lucide-check"])
	assert.ok(!approved.textContent.includes("What was asked"))
	const line = approved.querySelector("button")
	assert.deepEqual([approved.querySelectorAll("button").length, line.getAttribute("aria-expanded")], [1, "false"])
	line.click()
	await nextTick()
	assert.equal(line.getAttribute("aria-expanded"), "true")
	assert.ok(approved.textContent.includes("I'll send it.") && approved.querySelector("[data-thing-line]"))
	line.click()
	await nextTick()
	assert.equal(approved.querySelector("[data-thing-line]"), null)

	assert.deepEqual(reads(await ask({ answer: "Deny" })), ["Denied: Newsletter (draft)", "lucide-ban"])
	assert.deepEqual(reads(await ask({ failed: true })), ["Approved, but it didn't go through: Newsletter (draft)", "lucide-circle-alert"])

	const reply = await ask({ answer: "Keep the drafts in the archive" })
	assert.deepEqual(reads(reply), ["Changes asked: Keep the drafts in the archive", "lucide-pencil"])
	reply.querySelector("button").click()
	await nextTick()
	assert.ok(reply.textContent.includes("“Keep the drafts in the archive”"))

	// the host's own words are used as it gave them
	const worded = { ...card, done: { yes: "Sent", no: "Kept in the archive" } }
	assert.equal((await ask({ card: worded })).textContent, "Sent: Newsletter (draft)")
	assert.equal((await ask({ card: worded, answer: "Deny" })).textContent, "Kept in the archive: Newsletter (draft)")
	assert.equal((await ask({ card: { ...card, done: { yes: "Sent to the team", name: false } } })).textContent, "Sent to the team")

	// nothing to open: the same line as plain text, whole in its title
	const plain = await ask({ card: { yes: "Yes", no: "No" }, answer: "Just the drafts" })
	assert.equal(plain.querySelector("button"), null)
	assert.deepEqual([plain.textContent, icon(plain)], ["Changes asked: Just the drafts", "lucide-pencil"])
	assert.ok(plain.querySelector("[title='Changes asked: Just the drafts']"))

	// without a card, it opens where the item still holds what a yes runs
	const args = { command: "rm a.txt", description: "Remove a.txt" }
	const ran = await ask({ card: null, name: "bash", args, call: { id: "c1", name: "bash", args, prompt: "Run?" } })
	assert.equal(ran.querySelector("button").textContent, "Approved: Remove a.txt")
	assert.equal(ran.querySelector("pre"), null)
	ran.querySelector("button").click()
	await nextTick()
	assert.equal(ran.querySelector("pre").textContent, "rm a.txt")
	const bare = await ask({ card: null })
	assert.deepEqual([bare.querySelector("button"), bare.textContent], [null, "Approved"])
})

test("a reading fold keeps its icon and the chevron after its words, a compact fold swaps its icon", async (t) => {
	const flow = { options: { reading: true }, state: reactive({ sessionId: "s1", prefs: {} }) }
	for (const reading of [true, false]) {
		const items = [false, true].map((expanded) => ({ kind: "earlier", key: String(expanded), expanded }))
		const { el } = mount(t, ThreadRows, { items, conversation: initialConversation(), reading }, flow)
		await nextTick()
		assert.equal(el.querySelectorAll(".flow-line-icon").length, 2)
		assert.equal(el.querySelectorAll(".flow-line-opens").length, reading ? 0 : 2)
	}
	const steps = ["a", "b"].map((id) => ({ call: { id, name: "bash", arguments: {} }, result: { content: "" } }))
	const { el } = mount(t, ToolGroup, { steps, reading: true }, flow)
	assert.ok(el.querySelector(".flow-line-icon"))
	assert.equal(el.querySelector(".flow-line-opens"), null)
})

test("read, every quiet status line has its icon in the thread's slot: working, compacting, and retrying", async (t) => {
	const conversation = reactive(initialConversation())
	applyEvent(conversation, { type: "run_started", seq: 1, ts: 10 })
	applyEvent(conversation, { type: "user_message", seq: 2, ts: 10, content: "tidy up" })
	const flow = { options: { reading: true }, state: reactive({ sessionId: "s1", loading: false, conversation, prefs: {} }) }
	const { el } = mount(t, MessageList, {}, flow)
	const line = (words) => [...el.querySelectorAll(".flow-line")].find((found) => found.textContent.trim() === words)
	const drawn = (words) => line(words)?.querySelector(".flow-slot [class*=lucide-]:not(.lucide-chevron-right)")?.className.match(/lucide-[\w-]+/)[0]
	await nextTick()
	assert.equal(drawn("Working"), "lucide-list-tree")
	applyEvent(conversation, { type: "retry", status: "scheduled" })
	await nextTick()
	assert.equal(drawn("Retrying"), "lucide-rotate-cw")
	applyEvent(conversation, { type: "compaction_started" })
	await nextTick()
	assert.equal(drawn("Compacting context"), "lucide-archive")
	applyEvent(conversation, { type: "compaction_ended", reason: "threshold" })
	// inside a run of calls, the line that waits for the next row has one too
	const step = { call: { id: "c2", name: "bash", arguments: {} }, result: { content: "" } }
	const group = mount(t, ToolGroup, { steps: [step], bare: true, sealed: false, reading: true, liveLabel: "Compacting context" }, { state: {} })
	assert.ok(group.el.querySelector(".flow-rows > div:last-child .flow-step-icon .lucide-archive"))
})

test("read, an app's line with `more` opens to it on a press, and closes on the next", async (t) => {
	const conversation = reactive(initialConversation())
	const said = (seq, text) => ({ type: "assistant_message", seq, ts: seq, content: [{ type: "text", text }], stop_reason: "stop" })
	for (const event of [
		{ type: "run_started", seq: 1, ts: 1 },
		{ type: "user_message", seq: 2, ts: 2, content: "Save the draft" },
		{ type: "assistant_message", seq: 3, ts: 3, content: [{ type: "tool_call", id: "c1", name: "save", arguments: {} }] },
		{ type: "tool_result", seq: 4, ts: 4, tool_call_id: "c1", content: "ok", details: { source: { line: "Draft saved", icon: "lucide-check", more: "Drafts stay in the outbox." } } },
		said(5, "Saved."),
		{ type: "run_ended", seq: 6, ts: 6, reason: "done" },
	])
		applyEvent(conversation, event)
	const flow = { options: { reading: true }, state: reactive({ sessionId: "s1", loading: false, conversation, prefs: {} }) }
	const { el } = mount(t, MessageList, {}, flow)
	await nextTick()
	const line = rowButton(el, "Draft saved")
	assert.equal(line.getAttribute("aria-expanded"), "false")
	assert.ok(!el.textContent.includes("Drafts stay in the outbox."))
	line.click()
	await nextTick()
	assert.equal(line.getAttribute("aria-expanded"), "true")
	assert.ok(el.textContent.includes("Drafts stay in the outbox."))
	line.click()
	await nextTick()
	assert.ok(!el.textContent.includes("Drafts stay in the outbox."))
})

// a host's own lines in the reading thread, each worded as `said` for the source of its `line`
function hostLines(t, said, options = {}) {
	const conversation = reactive(initialConversation())
	applyEvent(conversation, { type: "run_started", seq: 1, ts: 1 })
	Object.keys(said).forEach((line, at) => applyEvent(conversation, { type: "user_message", seq: at + 2, ts: at + 2, content: "raw", source: { line, text: "Written for the agent" } }))
	applyEvent(conversation, { type: "run_ended", seq: 99, ts: 99, reason: "done" })
	const sent = []
	const flow = {
		options: { reading: true, sourceLine: (source) => said[source.line], openSource: (source) => sent.push(source.line), ...options },
		state: reactive({ sessionId: "s1", loading: false, conversation, prefs: {} }),
	}
	const { el } = mount(t, MessageList, {}, flow)
	const press = () => el.querySelector("[data-fold-line]")
	const lead = () => [...el.querySelectorAll("button")].find((button) => button.textContent === "DOC-01")
	return { el, sent, press, lead }
}

test("read, a host's line with `lead` draws it as a link of its own beside the press, which names who and what", async (t) => {
	const said = { done: { text: "finished", lead: "DOC-01", hover: "Fix the empty page" } }
	const { el, sent, press, lead } = hostLines(t, said)
	await nextTick()
	assert.equal(lead().title, "Fix the empty page")
	assert.ok(lead().compareDocumentPosition(press()) & Node.DOCUMENT_POSITION_FOLLOWING, "reached before the press")
	assert.equal(el.querySelector("button button"), null)
	assert.equal(press().textContent, "DOC-01 finished")
	assert.equal(el.querySelector("[data-fold-line] ~ [aria-hidden]").textContent, " finished", "the words beside the press")
	lead().click()
	await nextTick()
	assert.deepEqual(sent, ["done"])
	assert.equal(press().getAttribute("aria-expanded"), "false", "the lead does not open the line")

	// a line with nothing to open is the lead and plain words
	const plain = hostLines(t, said, { sourceOpens: () => true })
	await nextTick()
	assert.equal(plain.press(), null)
	assert.equal(plain.el.querySelector(".flow-line").textContent, "DOC-01 finished")
	plain.lead().click()
	assert.deepEqual(plain.sent, ["done"])
})

test("read, a host's line with `gist` says it after the text, and not while the line is open", async (t) => {
	const { el, press } = hostLines(t, { done: { text: "finished", gist: "An empty page now exports\nwith its title" } })
	await nextTick()
	assert.equal(press().textContent, "finished: An empty page now exports with its title")
	press().click()
	await nextTick()
	assert.equal(press().textContent, "finished")
	assert.ok(el.textContent.includes("Written for the agent"))
})

test("read, a host's line with `words` opens to them as Markdown, safely, from the whole line but its lead", async (t) => {
	const words = "Exports with its title.\n\n- A test covers **no rows**<img src=x onerror=alert(1)><script>alert(2)</script>"
	const said = { done: { text: "finished", lead: "DOC-01", link: " the task", words } }
	const { el, sent, press, lead } = hostLines(t, said, { sourceOpens: () => true })
	await nextTick()
	assert.equal(press().textContent, "DOC-01 finished the task")
	assert.equal(el.querySelectorAll(".flow-line button").length, 2, "the lead and the press: `link` opens nothing of its own")
	press().click()
	await nextTick()
	assert.equal(press().getAttribute("aria-expanded"), "true")
	const shown = el.querySelector(".flow-md")
	assert.equal(shown.querySelector("li strong").textContent, "no rows")
	assert.equal(shown.querySelector("script, [onerror]"), null)
	assert.ok(!el.textContent.includes("Written for the agent"))
	assert.deepEqual(sent, [])
	lead().click()
	await nextTick()
	assert.deepEqual(sent, ["done"])
	assert.ok(el.querySelector(".flow-md"), "the lead does not close the line")
	press().click()
	await nextTick()
	assert.equal(el.querySelector(".flow-md"), null)
})

test("read, a host's line with no lead, gist or words is one press, or its link, as before", async (t) => {
	const { el, sent, press } = hostLines(t, { done: { text: "finished" }, ran: { text: "Started a task: ", link: "DOC-02" } }, { sourceOpens: (source) => source.line === "ran" })
	await nextTick()
	assert.equal(press().textContent, "finished")
	const link = [...el.querySelectorAll("button")].find((button) => button.textContent.trim() === "DOC-02")
	link.click()
	assert.deepEqual(sent, ["ran"])
	press().click()
	await nextTick()
	assert.equal(el.querySelector("p").textContent, "Written for the agent")
})

test("read, there is one gap between turns and one within a turn, whatever stands there", async (t) => {
	const flow = { options: {}, state: reactive({ sessionId: "s1", prefs: {} }) }
	const items = [{ key: "a", turn: 1 }, { key: "b", turn: 1 }, { key: "c", turn: 1, overlay: true }, { key: "d", turn: 2 }].map((row) => ({ ...row, kind: "custom" }))
	const props = { items, reading: true, conversation: initialConversation() }
	const { el } = mount(t, { render: () => h(ThreadRows, props, { "row-custom": ({ item }) => h("span", item.key) }) }, {}, flow)
	await nextTick()
	const gaps = [...el.querySelectorAll("[data-item]")].map((row) => [row.textContent, ["mt-2.5", "mt-7"].find((gap) => row.classList.contains(gap)) ?? null])
	assert.deepEqual(gaps, [["a", null], ["b", "mt-2.5"], ["c", null], ["d", "mt-7"]])
})

test("read, a host that lays the items out itself says what belongs together (`turn`)", async (t) => {
	const line = (key, turn, more) => ({ kind: "line", key, turnKey: key, turn, source: { line: key }, ...more })
	const flow = { options: { reading: true, sourceLine: (source) => source.line }, state: reactive({ sessionId: "s1", prefs: {} }) }
	const items = [line("a", 1), line("b", 1, { inset: true }), line("c", 2)]
	const { el } = mount(t, ThreadRows, { items, conversation: { ...initialConversation() }, reading: true }, flow)
	await nextTick()
	const rows = [...el.querySelectorAll("[data-item]")]
	assert.deepEqual(rows.map((row) => ["mt-2.5", "mt-7", "pl-5"].filter((one) => row.classList.contains(one))), [[], ["mt-2.5", "pl-5"], ["mt-7"]])
})

test("read, a host's lines with `lead` say when they are open", async (t) => {
	const named = { text: "finished", lead: "DOC-01", words: "Done." }
	const { el, press } = hostLines(t, { before: { text: "noted" }, one: named, two: named, three: named, after: { text: "noted" } })
	await nextTick()
	const rows = () => [...el.querySelectorAll("[data-item]")]
	assert.equal(el.querySelector("[data-line-open]"), null)
	press().click()
	await nextTick()
	assert.ok(rows()[0].querySelector("[data-line-open]"), "an opened line says so, for the room under its words")
})

test("read, one message with `also` draws a line each, in one turn, each with its own words and link", async (t) => {
	const report = (name) => ({ text: "finished", lead: name, words: `Report of ${name}.` })
	const said = { one: report("DOC-01"), two: report("DOC-02"), three: report("DOC-03"), four: { text: "finished", lead: "DOC-04" } }
	const also = [{ line: "two" }, { line: "three" }, { line: "four", text: "Written for the agent", more: "Nor this" }]
	const conversation = reactive(initialConversation())
	applyEvent(conversation, { type: "run_started", seq: 1, ts: 1 })
	applyEvent(conversation, { type: "user_message", seq: 2, ts: 2, content: "raw", source: { line: "one", text: "Written for the agent", also } })
	applyEvent(conversation, { type: "run_ended", seq: 3, ts: 3, reason: "done" })
	const sent = []
	const options = { reading: true, sourceLine: (source) => said[source.line], openSource: (source) => sent.push(source.line) }
	const { el } = mount(t, MessageList, {}, { options, state: reactive({ sessionId: "s1", loading: false, conversation, prefs: {} }) })
	await nextTick()
	const rows = [...el.querySelectorAll("[data-item]")]
	assert.deepEqual(rows.map((row) => row.dataset.item), ["u:2", "u:2:1", "u:2:2", "u:2:3"])
	assert.deepEqual(rows.map((row) => row.classList.contains("mt-2.5")), [false, true, true, true])
	for (const row of rows.slice(0, 3)) row.querySelector("[data-fold-line]").click()
	for (const row of rows) [...row.querySelectorAll("button")].find((button) => button.textContent.startsWith("DOC-")).click()
	await nextTick()
	assert.deepEqual(rows.map((row) => row.querySelector(".flow-md")?.textContent.trim() ?? null), ["Report of DOC-01.", "Report of DOC-02.", "Report of DOC-03.", null])
	assert.deepEqual(sent, ["one", "two", "three", "four"])
	assert.equal(rows[3].querySelector("[data-fold-line]"), null, "a line from `also` without `words` has nothing to open")
	assert.ok(!el.textContent.includes("Written for the agent"))
})

test("a card says in its header why auto mode held the call, and nowhere else", async (t) => {
	const prompt = 'Send Email\n{\n  "to": "a@b.c"\n}\n\nNot auto-approved: it mails a customer'
	const call = { id: "c9", name: "send_email", args: { to: "a@b.c" }, prompt }
	const header = (el) => [...el.firstElementChild.firstElementChild.firstElementChild.children].map((line) => line.textContent.trim())
	const plain = mount(t, ApprovalCard, { call }, { options: {} })
	assert.deepEqual(header(plain.el), ["Send Email", "Not auto-approved: it mails a customer"])
	assert.equal(plain.el.querySelector("pre").textContent, '{\n  "to": "a@b.c"\n}')

	// a host's view reads the prompt without it
	const ReadsPrompt = { props: { arguments: Object, call: Object }, setup: (props) => () => h("p", props.call.prompt) }
	const hosted = mount(t, ApprovalCard, { call }, { options: { presentTool: () => ({ argsComponent: ReadsPrompt }) } })
	assert.equal(hosted.el.querySelector("p").textContent, 'Send Email\n{\n  "to": "a@b.c"\n}')
	assert.deepEqual(header(hosted.el), ["Send Email", "Not auto-approved: it mails a customer"])

	// a call that was only asked about has no second line
	const asked = mount(t, ApprovalCard, { call: { ...call, prompt: "Send Email\nMail it" } }, { options: {} })
	assert.deepEqual(header(asked.el), ["Send Email"])
})

test("a card for a call with no arguments shows its tool's own prompt, and no empty braces", async (t) => {
	const card = (prompt) => mount(t, ApprovalCard, { call: { id: "c10", name: "restart_queue", args: {}, prompt } }, { options: {} }).el
	assert.equal(card("Restart Queue\n{}").querySelector("pre"), null)
	assert.equal(card("Restart Queue").querySelector("pre"), null)
	assert.equal(card("Restart Queue\nJobs that are running will be lost.").querySelector("pre").textContent, "Jobs that are running will be lost.")
	const held = card("Restart Queue\nJobs that are running will be lost.\n\nNot auto-approved: nobody asked for a restart")
	assert.equal(held.querySelector("pre").textContent, "Jobs that are running will be lost.")
	assert.ok(held.textContent.includes("Not auto-approved: nobody asked for a restart"))
})

test("a row leaves a host's counts to the result, showing the user's decision or an error instead; a host picks its dropdown", async (t) => {
	const presentTool = () => ({ stat: "3 updated" })
	const step = { call: { id: "c1", name: "update_document", arguments: args }, result: { content: "ok", details: { lines: 12 } } }
	const { el } = mount(t, ToolGroup, { steps: [step] }, { options: { presentTool }, state: {} })
	await nextTick()
	assert.ok(!el.textContent.includes("3 updated"))
	assert.ok(!el.textContent.includes("12 lines"))

	const denied = { call: { id: "c2", name: "update_document", arguments: args }, result: { content: '{"status": "denied"}', details: { user_answer: "Deny" } } }
	const card = mount(t, ToolGroup, { steps: [denied] }, { options: { presentTool }, state: {} })
	await nextTick()
	assert.ok(card.el.textContent.includes("Denied"))
	assert.ok(!card.el.textContent.includes("3 updated"))

	// a failed call says so in red, though its host has no count for an error
	const broken = { call: { id: "c3", name: "update_document", arguments: args }, result: { content: "No module named 'x'", is_error: true } }
	const failedRow = mount(t, ToolGroup, { steps: [broken] }, { options: { presentTool: () => ({}) }, state: {} })
	await nextTick()
	assert.ok(failedRow.el.querySelector(".text-ink-red-5")?.textContent === "Failed")
	// beside the text that shortens, so a long row still says it
	assert.equal(failedRow.el.querySelector(".text-ink-red-5").closest(".truncate"), null)

	// a host's subject that is code reads as code
	const fn = { call: { id: "c4", name: "call_api", arguments: {} }, result: { content: "{}" } }
	const coded = mount(t, ToolGroup, { steps: [fn] }, { options: { presentTool: () => ({ label: "Running a function", subject: "frappe.db.count", codeSubject: true }) }, state: {} })
	await nextTick()
	assert.equal(coded.el.querySelector(".font-mono")?.textContent, "frappe.db.count")

	// no dropdown for a host's own lookups, name clash or not
	for (const [name, presented, expanded] of [
		["read", { resultComponent: ResultView }, true],
		["read", {}, false],
		["find_doctypes", { expandable: false }, false],
	]) {
		const lookup = { call: { id: "c1", name, arguments: args }, result: { content: "[]" } }
		const row = mount(t, ToolGroup, { steps: [lookup] }, { options: { presentTool: () => presented }, state: {} })
		assert.equal(!!row.el.querySelector("button"), expanded, `${name} ${JSON.stringify(presented)}`)
	}

	// an error always opens, its output in place of the host's result view
	const failed = { call: { id: "c1", name: "describe", arguments: args }, result: { content: "boom", is_error: true } }
	const error = mount(t, ToolGroup, { steps: [failed] }, {
		options: { presentTool: () => ({ resultComponent: ResultView, expandable: false }) },
		state: {},
	})
	error.el.querySelector("button").click()
	await nextTick()
	assert.equal(error.el.querySelector("pre").textContent, "boom")
	assert.equal(error.el.querySelector("[data-test=result]"), null)
})

test("a host's empty state and turn actions take the list's place", async (t) => {
	const TurnActions = {
		props: ["turnKey", "text", "ts"],
		setup: (props) => () => h("span", { "data-test": "actions" }, `${props.turnKey}:${props.text}`),
	}
	const conversation = reactive({
		entries: [], partial: [], running: false, pendingApproval: null, liveLabel: null, liveErrorSeqs: [],
	})
	const flow = {
		options: { turnActions: TurnActions },
		state: reactive({ sessionId: "s1", loading: false, conversation }),
	}
	const { el } = mount(t, {
		render: () => h(MessageList, null, { empty: () => h("h2", { "data-test": "empty" }, "How can I help?") }),
	}, {}, flow)
	assert.equal(el.querySelector("[data-test=empty]").textContent, "How can I help?")
	assert.equal(el.querySelector("[data-stub=BrandMark]"), null)

	conversation.entries.push(
		{ type: "user_message", seq: 2, content: "hi", ts: 10 },
		{ type: "assistant_message", seq: 3, content: [{ type: "text", text: "hello" }], ts: 11 },
	)
	await nextTick()
	assert.equal(el.querySelector("[data-test=actions]")?.textContent, "turn:2:hello")
	const bare = mount(t, MessageList, {}, { options: {}, state: flow.state })
	await nextTick()
	assert.equal(bare.el.querySelector("[data-test=actions]"), null)
})

test("a host fills the composer with its pickers, commands, palette pages and words, and can make it all inert", async (t) => {
	const flow = {
		options: { requireCwd: false, maxAttachments: 10, skillsEnabled: false },
		state: reactive({
			prefs: { mode: "ask" }, sessionId: null, session: null, models: [], codeRefs: [], quotes: [], queued: [],
			skills: [], conversation: { sending: [] }, draft: null,
		}),
		setMode: (mode) => (flow.state.prefs.mode = mode),
	}
	const bare = mount(t, Composer, { commands: [], mentions: false }, flow)
	assert.ok(bare.el.querySelector("button[title^='Choose Model']"))

	const commands = [{ name: "agents", label: "Agent", icon: "user", hint: "choose the agent", view: "agents" }, "model"]
	const modes = [
		{ id: "ask", label: "Ask first", desc: "Pauses before documents change." },
		{ id: "auto_approve", label: "Just do it", desc: "Never asks." },
	]
	const host = reactive({ disabled: false })
	const { el, vm } = mount(t, {
		render: () => h(Composer, { ref: "composer", commands, mentions: false, placeholder: "Ask Sales…", modes, disabled: host.disabled }, {
			toolbar: ({ openPalette }) => [
				h("button", { "data-test": "agent", onClick: () => openPalette("thinking") }, "Agent"),
				h(ModelButton, { onOpen: openPalette }),
			],
			palette: ({ view, query, close }) =>
				view === "agents" ? h("div", { "data-test": "host-palette", onClick: close }, `${view}:${query}`) : null,
		}),
	}, {}, flow)
	const agent = el.querySelector("[data-test=agent]")
	const model = el.querySelector("button[title^='Choose Model']")
	// the approval mode by the attach button, the pickers by Send
	const order = ["button[aria-label='Attach images']", "button[aria-label^='Approval mode']", "[data-test=agent]", "button[title^='Choose Model']", "button[aria-label=Send]"]
	const placed = order.map((selector) => el.querySelector(selector))
	placed.slice(1).forEach((node, i) => assert.ok(placed[i].compareDocumentPosition(node) & Node.DOCUMENT_POSITION_FOLLOWING, order[i + 1]))
	assert.equal(el.querySelector("[data-stub=ThinkingPalette]"), null)
	agent.click()
	await nextTick()
	assert.ok(el.querySelector("[data-stub=ThinkingPalette]"))
	// a picker opened over an empty composer searches with it, and its "/" goes when it closes
	const box = el.querySelector("textarea")
	assert.equal(box.value, "/")
	el.querySelector("[data-stub=ThinkingPalette]").dispatchEvent(new window.Event("close"))
	await nextTick()
	assert.equal(box.value, "")

	// the model button's menu is its own, hung from it, a bare row each: the composer's stay shut.
	// A row's list opens beside the menu on hover, or on a click
	model.click()
	await nextTick()
	const picker = model.parentElement
	const entries = [...picker.querySelectorAll("[data-palette-item]")].map((row) => [...row.querySelectorAll("span:not([aria-hidden])")].map((span) => span.textContent))
	assert.deepEqual(entries, [["Model"], ["Thinking"]])
	const [modelRow, thinkingRow] = picker.querySelectorAll("[data-palette-item]")
	modelRow.dispatchEvent(new window.Event("pointerenter"))
	await nextTick()
	assert.ok(picker.querySelector("[data-stub=ModelPalette]"))
	thinkingRow.dispatchEvent(new window.Event("pointerenter"))
	await nextTick()
	assert.equal(picker.querySelector("[data-stub=ModelPalette]"), null)
	assert.ok(picker.querySelector("[data-stub=ThinkingPalette]"))
	modelRow.click()
	await nextTick()
	assert.ok(picker.querySelector("[data-palette-item]"))
	assert.ok(picker.querySelector("[data-stub=ModelPalette]"))
	assert.equal(box.value, "")
	picker.querySelector("[data-stub=ModelPalette]").dispatchEvent(new window.Event("close"))
	await nextTick()
	assert.equal(picker.querySelector("[data-palette-item]"), null)
	assert.equal(picker.querySelector("[data-stub=ModelPalette]"), null)
	assert.equal(el.querySelector("[data-stub=ModelPalette]"), null)

	// the host's own command opens its palette slot
	vm.$refs.composer.prefill("/")
	await nextTick()
	// the host's command first, each row its label and what it does
	const rows = [...el.querySelectorAll("[data-palette-item]")]
	assert.deepEqual(rows.map((row) => [...row.querySelectorAll("span:not([aria-hidden])")].map((span) => span.textContent)), [
		["Agent", "choose the agent"],
		["Model", "Choose the model"],
	])
	el.querySelector("[data-palette-item]").click()
	await nextTick()
	// the page searches with the composer's text after its "/"
	assert.equal(el.querySelector("[data-test=host-palette]").textContent, "agents:")
	vm.$refs.composer.prefill("/sa")
	await nextTick()
	assert.equal(el.querySelector("[data-test=host-palette]").textContent, "agents:sa")
	// Backspace on the bare "/" goes back to the commands, keeping the "/"
	vm.$refs.composer.prefill("/")
	await nextTick()
	box.dispatchEvent(new window.KeyboardEvent("keydown", { key: "Backspace", bubbles: true, cancelable: true }))
	await nextTick()
	assert.equal(el.querySelector("[data-test=host-palette]"), null)
	assert.equal(box.value, "/")
	assert.equal(el.querySelectorAll("[data-palette-item]").length, 2)
	el.querySelector("[data-palette-item]").click()
	await nextTick()
	el.querySelector("[data-test=host-palette]").click()
	await nextTick()
	assert.equal(el.querySelector("[data-test=host-palette]"), null)
	assert.equal(box.value, "")
	// a "/command" at the head of a draft opens its page unfiltered, and the draft outlives it
	vm.$refs.composer.prefill("/ag\nplease fix the login bug")
	await nextTick()
	box.setSelectionRange(3, 3)
	box.dispatchEvent(new window.Event("select"))
	await nextTick()
	el.querySelector("[data-palette-item]").click()
	await nextTick()
	assert.equal(el.querySelector("[data-test=host-palette]").textContent, "agents:")
	el.querySelector("[data-test=host-palette]").click()
	await nextTick()
	assert.equal(box.value, "\nplease fix the login bug")
	// one after spaces alone is all the box holds: its page searches from a bare "/"
	vm.$refs.composer.prefill("  /ag")
	await nextTick()
	el.querySelector("[data-palette-item]").click()
	await nextTick()
	assert.equal(el.querySelector("[data-test=host-palette]").textContent, "agents:")
	assert.equal(box.value, "/")
	el.querySelector("[data-test=host-palette]").click()
	await nextTick()
	// back from a toolbar picker over a "/" whose list Escape put away brings the commands back
	vm.$refs.composer.prefill("/")
	await nextTick()
	box.dispatchEvent(new window.KeyboardEvent("keydown", { key: "Escape", bubbles: true, cancelable: true }))
	await nextTick()
	assert.equal(el.querySelectorAll("[data-palette-item]").length, 0)
	agent.click()
	await nextTick()
	box.dispatchEvent(new window.KeyboardEvent("keydown", { key: "Backspace", bubbles: true, cancelable: true }))
	await nextTick()
	assert.equal(el.querySelectorAll("[data-palette-item]").length, 2)
	box.dispatchEvent(new window.KeyboardEvent("keydown", { key: "Escape", bubbles: true, cancelable: true }))
	vm.$refs.composer.prefill("")
	await nextTick()

	assert.equal(el.querySelector("textarea").placeholder, "Ask Sales…")
	const mode = el.querySelector("button[aria-label^='Approval mode']")
	assert.equal(mode.textContent.trim(), "Ask first")
	mode.click()
	await nextTick()
	// a row a mode, what it does under its name, the one in force ticked
	const modeRows = [...mode.parentElement.querySelectorAll("[data-palette-item]")]
	assert.deepEqual(modeRows.map((row) => [[...row.querySelectorAll(":scope > span > span")].map((span) => span.textContent), row.getAttribute("aria-current")]), [
		[["Ask first", "Pauses before documents change."], "true"],
		[["Just do it", "Never asks."], null],
	])
	modeRows[1].click()
	await nextTick()
	assert.equal(mode.parentElement.querySelector("[data-palette-item]"), null)
	assert.equal(mode.textContent.trim(), "Just do it")

	// a narrow frame shows the mode as its icon, named in its label; its list puts each icon by its mode
	layout.narrow = true
	t.after(() => (layout.narrow = false))
	await nextTick()
	const icon = (node) => [...(node.querySelector("[class*='lucide-']")?.classList ?? [])].find((name) => name.startsWith("lucide-"))
	assert.equal(mode.getAttribute("aria-label"), "Approval mode: Just do it")
	assert.deepEqual([mode.textContent.trim(), icon(mode)], ["", "lucide-shield-alert"])
	mode.click()
	await nextTick()
	assert.deepEqual([...mode.parentElement.querySelectorAll("[data-palette-item]")].map(icon), ["lucide-hand", "lucide-shield-alert"])
	mode.click()
	layout.narrow = false
	await nextTick()

	// disabled, it is shown but inert, the host's pickers included
	host.disabled = true
	await nextTick()
	assert.ok(el.querySelector("textarea").matches(":disabled"))
	assert.ok(el.querySelector("button[aria-label='Send']").matches(":disabled"))
	assert.ok(el.querySelector("[data-test=agent]").matches(":disabled"))
})

test("the composer asks a pending batch one call at a time above the box, names a sub-agent's question, and gives back the keyboard", async (t) => {
	const pending = {
		seq: 4,
		calls: [
			{ id: "c1", name: "bash", args: { command: "pwd" } },
			{ id: "c2", name: "write", args: { path: "a.txt", content: "hi" } },
		],
		answers: {},
	}
	const flow = composerFlow({
		answerApproval: (id, answer) => (flow.state.conversation.pendingApproval.answers[id] = answer),
	})
	flow.state.conversation = { pendingApproval: pending }
	// on a phone a card ignores a tap in its first moment: it came up under a finger going
	// elsewhere, or in the place of the call just answered
	t.mock.timers.enable({ apis: ["Date"] })
	layout.phone = true
	t.after(() => (layout.phone = false))
	const { el } = mount(t, Composer, { commands: [], mentions: false }, flow)
	const approve = () => [...el.querySelectorAll("button")].find((button) => button.textContent === "Approve")
	assert.ok(el.textContent.includes("Run this command?"))
	assert.ok(!el.textContent.includes("Write a.txt?"))
	assert.ok(el.textContent.includes("1 of 2"))
	assert.ok(approve().compareDocumentPosition(el.querySelector("fieldset")) & Node.DOCUMENT_POSITION_FOLLOWING)

	approve().click()
	await nextTick()
	assert.deepEqual(pending.answers, {})
	t.mock.timers.tick(400)
	approve().click()
	await nextTick()
	assert.ok(!el.textContent.includes("Run this command?"))
	assert.ok(el.textContent.includes("Write a.txt?"))
	assert.ok(el.textContent.includes("2 of 2"))
	approve().click()
	await nextTick()
	assert.deepEqual(pending.answers, { c1: "Approve" })
	t.mock.timers.tick(400)
	layout.phone = false

	// answering the last call hands the keyboard to the box, not the page
	approve().focus()
	approve().click()
	await nextTick()
	await nextTick()
	assert.equal(approve(), undefined)
	assert.ok(!el.textContent.includes("Write a.txt?"))
	assert.equal(document.activeElement, el.querySelector("textarea"))

	// a sub-agent's question says which sub-agent asks, and leaves when the session's run ends
	const conversation = subagentConversation()
	applyEvent(conversation, {
		type: "approval_required", seq: 6, calls: [{ id: "c2", name: "bash", args: { command: "rm x" } }], subagent_id: "c1",
	})
	applyEvent(conversation, { type: "run_ended", seq: 7, reason: "paused", subagent_id: "c1" })
	const answers = []
	const asked = composerFlow({ answerApproval: (id, answer) => answers.push([id, answer]) })
	asked.state.conversation = conversation
	const child = mount(t, Composer, { commands: [], mentions: false }, asked)
	assert.ok(child.el.textContent.includes("Run this command?"))
	assert.ok(child.el.textContent.includes("Sub-agent: count beans"))
	;[...child.el.querySelectorAll("button")].find((button) => button.textContent === "Approve").click()
	assert.deepEqual(answers, [["c2", "Approve"]])
	applyEvent(conversation, { type: "run_ended", seq: 8, reason: "aborted" })
	await nextTick()
	assert.ok(!child.el.textContent.includes("Run this command?"))
})

test("a link the app says is its own opens there, and any other link, or a click for a new tab, goes its way", async (t) => {
	const opened = []
	const own = (url) => url.pathname.startsWith("/demo/") && !!opened.push(url.pathname)
	const text = "[DOC-05](/demo/task/abc) and [Frappe](https://frappe.io)\n\n- one\n\n  ```\n  x\n  ```\n\n  [DOC-06](/demo/task/def)"
	const app = { setup: () => (provide("flowOpenLink", own), () => h(MarkdownContent, { text })) }
	const { el } = mount(t, app, {}, {})
	const click = (link, init) => link.dispatchEvent(new window.MouseEvent("click", { bubbles: true, cancelable: true, button: 0, ...init }))
	const [task, other, inList] = el.querySelectorAll("a")
	assert.equal(click(task), false) // the page does not follow it: the app shows it, in the same tab
	assert.equal(click(task, { metaKey: true }), true)
	assert.equal(click(other), true)
	assert.equal(click(inList), false) // once, though a list with code draws each item with its own handler
	assert.deepEqual(opened, ["/demo/task/abc", "/demo/task/def"])
})

test("a reply's suggested replies wait under it: a tap sends one, or ticks several to send together", async (t) => {
	const sent = []
	const conversation = reactive(initialConversation())
	const flow = {
		options: {},
		state: reactive({ sessionId: "s1", loading: false, conversation }),
		send: async (text) => !!sent.push(text),
	}
	let seq = 0
	const reply = (args) => {
		for (const event of [
			{ type: "run_started" },
			{ type: "user_message", content: "go" },
			{ type: "assistant_message", content: [{ type: "text", text: "Which?" }] },
			{ type: "run_ended", reason: "done" },
			{ type: "replies_suggested", multi_select: false, ...args },
		])
			applyEvent(conversation, { ...event, seq: ++seq })
	}
	reply({ replies: ["Yes", "No"] })
	const { el } = mount(t, MessageList, {}, flow)
	await nextTick()
	const button = (label, root = el) => [...root.querySelectorAll("button")].find((b) => b.textContent.trim() === label)
	button("Yes").click()
	assert.deepEqual(sent, ["Yes"])

	// a pick-several set sends the ticked answers together, in its order
	reply({ replies: ["CRM", "Helpdesk", "HR"], multi_select: true })
	await nextTick()
	assert.equal(button("Yes"), undefined)
	assert.ok(button("Send").classList.contains("invisible")) // until something is ticked
	for (const label of ["HR", "CRM", "Helpdesk", "Helpdesk"]) button(label).click()
	await nextTick()
	assert.deepEqual(["CRM", "Helpdesk", "HR"].map((label) => button(label).getAttribute("aria-pressed")), ["true", "false", "true"])
	button("Send").click()
	assert.equal(sent.at(-1), "CRM, HR")

	// none while a run goes, where the user can't send, nor once they say something
	conversation.running = true
	await nextTick()
	assert.equal(button("CRM"), undefined)
	conversation.running = false
	await nextTick()
	assert.ok(button("CRM"))
	const readOnly = mount(t, MessageList, { suggestions: false }, flow)
	await nextTick()
	assert.equal(button("CRM", readOnly.el), undefined)
	applyEvent(conversation, { type: "user_message", seq: ++seq, content: "CRM, HR" })
	await nextTick()
	assert.equal(button("CRM"), undefined)
})

test("the queue steers or takes back a waiting message", async (t) => {
	const calls = []
	const flow = {
		options: { requireCwd: false, maxAttachments: 10, skillsEnabled: false },
		state: reactive({
			prefs: { mode: "ask" }, sessionId: "s1", session: null, models: [], codeRefs: [], quotes: [],
			queued: [{ key: "q1", label: "Also check this" }],
			skills: [], conversation: { running: true }, draft: null,
		}),
		sendQueued: (item) => calls.push(["send", item.key]),
		removeQueued: (item) => calls.push(["remove", item.key]),
	}
	const { el } = mount(t, Composer, { commands: [], mentions: false }, flow)
	const button = (text) => [...el.querySelectorAll("button")].find((b) => b.textContent.trim() === text)
	assert.match(el.textContent, /Queued\s*Also check this/)
	// Enter queues, so the button that steers wears no Enter sign
	assert.equal(button("Steer").querySelector("span"), null)

	const box = el.querySelector("fieldset textarea")
	button("Steer").click()
	assert.equal(document.activeElement, box) // back to typing
	button("Steer").focus()
	el.querySelector("button[title='Take it back']").click()
	assert.equal(document.activeElement, box)
	assert.deepEqual(calls, [
		["send", "q1"],
		["remove", "q1"],
	])

	// a compaction takes no steering: the message can only be taken back
	flow.state.conversation.compacting = true
	await nextTick()
	assert.equal(button("Steer"), undefined)
	assert.ok(el.querySelector("button[title='Take it back']"))
	flow.state.conversation.compacting = false

	// no run to steer into: the same button sends it as the next turn
	flow.state.conversation.running = false
	await nextTick()
	assert.equal(button("Steer"), undefined)
	assert.ok(button("Send"))
})

test("the thread shows the empty state, a loading line while a chat opens, and a sent message before the server echoes it", async (t) => {
	const conversation = reactive(initialConversation())
	const flow = { options: {}, state: reactive({ sessionId: "s1", loading: false, conversation }) }
	const { el } = mount(t, MessageList, {}, flow)
	const sending = [{ key: "sending:1", entry: { type: "user_message", content: [{ type: "text", text: "count the todos" }], ts: 10 } }]
	// a session without saved messages, as after a reload
	assert.ok(el.querySelector("[data-stub=BrandMark][look=pointer]"))

	flow.state.loading = true
	await nextTick()
	assert.ok(el.textContent.includes("Loading"))
	assert.equal(el.querySelector("[data-stub=BrandMark]"), null)

	// a first message in flight keeps its bubble and status while the new session loads
	conversation.sending = sending
	await nextTick()
	assert.ok(!el.textContent.includes("Loading"))
	assert.ok(el.textContent.includes("count the todos"))
	assert.ok(el.textContent.includes("Working"))

	// nothing left once it has loaded: the empty state again
	conversation.sending = []
	flow.state.loading = false
	await nextTick()
	assert.ok(!el.textContent.includes("Loading"))
	assert.ok(el.querySelector("[data-stub=BrandMark]"))

	// the server's copy arrives: the same message, now a real entry
	conversation.sending = sending
	await nextTick()
	applyEvent(conversation, { type: "user_message", seq: 1, content: [{ type: "text", text: "count the todos" }], ts: 11 })
	await nextTick()
	assert.equal(conversation.sending.length, 0)
	assert.equal(el.textContent.match(/count the todos/g).length, 1)
})

test("selecting text in the thread shows Add to chat, which quotes it for the composer, unless the chat is read-only", async (t) => {
	t.mock.timers.enable({ apis: ["setTimeout"] })
	const boxes = { element: box(0, 0, 800, 600), range: box(100, 200, 300, 220) }
	measure(t, boxes)
	const conversation = reactive(initialConversation())
	applyEvent(conversation, { type: "user_message", seq: 1, ts: 10, content: "the daemon pins the list" })
	const quotes = []
	const flow = {
		options: {},
		state: reactive({ sessionId: "s1", loading: false, conversation }),
		addQuote: (text) => quotes.push(text),
	}
	const { el } = mount(t, MessageList, {}, flow)
	await nextTick()
	const pill = () => el.querySelector(".flow-add-to-chat")
	const selectRange = (range) => {
		document.getSelection().removeAllRanges()
		document.getSelection().addRange(range)
		t.mock.timers.tick(150) // jsdom's queued selectionchange arms the pill
		t.mock.timers.tick(150) // the debounce
		return nextTick()
	}
	const select = (node) => {
		const range = document.createRange()
		range.selectNodeContents(node)
		return selectRange(range)
	}

	await select(el.querySelector("[data-prompt-key] [data-message-text]"))
	assert.equal(pill().textContent.trim(), "Add to chat")
	// centered over the selection, sitting above it
	assert.equal(pill().style.left, "200px")
	assert.equal(pill().style.top, "200px")
	assert.ok(pill().style.transform.includes("-100%"))
	// over several lines the box spans the column: the pill stays over the first line…
	boxes.range = box(0, 200, 800, 268)
	boxes.lines = { "the daemon pins the list": [box(100, 200, 160, 220), box(0, 224, 800, 244), box(0, 248, 240, 268)] }
	document.dispatchEvent(new window.Event("scroll"))
	await nextTick()
	assert.equal(pill().style.left, "130px")
	assert.equal(pill().style.top, "200px")
	// …or goes under the last one when there is no room above
	boxes.range = box(0, 10, 800, 78)
	boxes.lines = { "the daemon pins the list": [box(100, 10, 160, 30), box(0, 34, 800, 54), box(0, 58, 240, 78)] }
	document.dispatchEvent(new window.Event("scroll"))
	await nextTick()
	assert.equal(pill().style.left, "120px")
	assert.equal(pill().style.top, "78px")
	delete boxes.lines

	// scrolled out of view, the selection takes the pill with it; scrolled back, it returns
	boxes.range = box(100, -40, 300, -20)
	document.dispatchEvent(new window.Event("scroll"))
	await nextTick()
	assert.equal(pill(), null)
	// back near the top, with no room above: it sits under the selection
	boxes.range = box(100, 10, 300, 30)
	document.dispatchEvent(new window.Event("scroll"))
	await nextTick()
	assert.equal(pill().style.top, "30px")
	assert.ok(!pill().style.transform.includes("-100%"))
	// a selection filling the view keeps the pill inside the list, not under the composer
	boxes.range = box(100, -40, 300, 900)
	document.dispatchEvent(new window.Event("scroll"))
	await nextTick()
	assert.equal(pill().style.top, "564px")

	pill().click()
	await nextTick()
	assert.deepEqual(quotes, ["the daemon pins the list"])
	assert.equal(document.getSelection().rangeCount, 0)
	assert.equal(pill(), null)

	// bold and italic split a line into runs, and a drag from the end of the line above
	// covers whole blocks: either way the pill centers on the first line's selected text
	const block = document.createElement("div")
	block.innerHTML = "<p>Here it is:</p>\n<p><strong>Done</strong> so <em>far</em></p>"
	el.querySelector(".flow-thread").append(block)
	const [intro, line] = block.querySelectorAll("p")
	const far = line.querySelector("em").firstChild
	boxes.range = box(0, 260, 800, 320)
	boxes.lines = {
		"Here it is:": [box(0, 260, 90, 280)],
		Done: [box(100, 300, 140, 320)],
		" so ": [box(140, 300, 170, 320)],
		far: [box(170, 300, 200, 320)],
	}
	for (const [node, offset] of [[line.querySelector("strong").firstChild, 0], [intro.firstChild, "Here it is:".length]]) {
		const range = document.createRange()
		range.setStart(node, offset)
		range.setEnd(far, far.length)
		await selectRange(range)
		assert.equal(pill().style.left, "150px")
		assert.equal(pill().style.top, "300px")
	}
	delete boxes.lines
	block.remove()

	// text outside the thread is not the thread's to quote
	const outside = document.createElement("p")
	outside.textContent = "elsewhere"
	document.body.append(outside)
	t.after(() => outside.remove())
	await select(outside)
	assert.equal(pill(), null)

	// a chat the host reports read-only has no composer to quote into
	t.after(() => document.getSelection().removeAllRanges())
	flow.state.session = { read_only: true }
	await nextTick()
	await select(el.querySelector("[data-prompt-key] [data-message-text]"))
	assert.equal(pill(), null)
})

test("a bubble shows the message as written: its quotes, code references and skill commands", async (t) => {
	const { createFlowStore } = await import("../src/store.js")
	const UserBubble = await loadComponent("UserBubble")
	const store = createFlowStore({}, { requireCwd: false, skillsEnabled: false })
	const bubble = (entry) => mount(t, UserBubble, { entry: { type: "user_message", ...entry } }, store).el

	// quotes above its text, a code reference as a chip
	const quoted = bubble({ seq: 1, ts: 10, content: "why?\n\n> pins the list\n> in place\n\n@/w/a.py:3" })
	assert.equal(quoted.querySelector("blockquote").textContent, "pins the list\nin place")
	assert.ok(quoted.textContent.includes("a.py (3)"))
	assert.ok(!quoted.textContent.includes(">"))
	assert.ok(quoted.querySelector("[data-message-text]").textContent.trim().endsWith("why?"))

	// its Markdown has a form, a tag and a line break stay as typed
	const formed = bubble({ seq: 3, content: "try `x`:\nline two <b>raw</b>\n\n- **one**\n- __init__" })
	assert.equal(formed.querySelector("code").textContent, "x")
	assert.equal(formed.querySelector("p br") !== null, true)
	assert.ok(formed.textContent.includes("<b>raw</b>"))
	assert.deepEqual([...formed.querySelectorAll("li")].map((li) => li.textContent), ["one", "__init__"])

	// a skill the user started keeps its blue command prefix, its body hidden
	const block = (name) => `<skill name="${name}" location="/skills/${name}/SKILL.md">\nbody\n</skill>`
	const started = bubble({ seq: 2, content: `${block("security-review")}\n\ncheck this branch` })
	assert.equal(started.querySelector(".text-ink-blue-6").textContent, "/skill:security-review")
	assert.ok(started.textContent.includes("/skill:security-review check this branch"))
	assert.ok(!started.textContent.includes("body"))

	// skill commands anywhere in a bubble stay blue
	const sent = bubble({ seq: 2, content: `${block("review")}\n\n${block("tests")}\n\ncheck /skill:review then /skill:tests` })
	assert.deepEqual([...sent.querySelectorAll(".text-ink-blue-6")].map((span) => span.textContent), [
		"/skill:review",
		"/skill:tests",
	])
	// a bubble still sending has no expansion yet, so the catalog decides
	store.state.skills = [{ name: "review", description: "" }]
	const sending = bubble({ content: "please /skill:review /skill:nope" })
	assert.deepEqual([...sending.querySelectorAll(".text-ink-blue-6")].map((span) => span.textContent), ["/skill:review"])
})

test("a new chat shows its folder, branch and preset over the box until its first message goes out; a sent message leaves the box at once, which takes the next one; a failed send comes back ahead of it", async (t) => {
	let finishSend
	let sent
	let picks = 0
	let creates = 0
	const flow = composerFlow({
		send(message, attachments) {
			sent = { message, attachments }
			return new Promise((resolve) => (finishSend = resolve))
		},
		pickFolder: async () => void picks++,
		folderName: (path) => ({ "/w/expenses": "Expenses app" })[path],
		activePreset: () => flow.state.presets.find((p) => p.id === flow.state.prefs.activePreset) ?? null,
		setActivePreset: (id) => (flow.state.prefs.activePreset = id),
		createPreset: () => creates++,
	})
	Object.assign(flow.state, {
		sessionId: null,
		prefs: { mode: "ask", cwd: "/w/expenses", activePreset: null },
		presets: [{ id: "r1", name: "Reviewer", tools: [] }],
		conversation: { running: false, sending: [] },
	})
	const { el, vm } = mount(t, Composer, { commands: [], mentions: false, imagesOnly: false }, flow)
	const box = el.querySelector("textarea")
	const sendButton = () => el.querySelector("button[aria-label='Send']")
	const folder = () => el.querySelector("button[title='Change working directory']")
	await new Promise((resolve) => setImmediate(resolve))
	assert.equal(folder().textContent.trim(), "Expenses app") // its workspace's name
	assert.equal(el.querySelector("[title='Branch']"), null)
	folder().click()
	assert.equal(picks, 1)

	// the preset: Standard, or one picked from its own list, found by its search; a search that
	// finds none leads to a new one
	const preset = () => el.querySelector("button[title='Agent preset']")
	const rows = () => [...preset().parentElement.querySelectorAll("[data-palette-item]")].map((row) => [row.textContent.trim(), row.getAttribute("aria-current")])
	const row = (name) => [...preset().parentElement.querySelectorAll("[data-palette-item]")].find((r) => r.textContent.trim() === name)
	const search = async (text) => {
		const field = preset().parentElement.querySelector("input")
		field.value = text
		field.dispatchEvent(new window.Event("input"))
		await nextTick()
	}
	assert.equal(preset().textContent.trim(), "Standard")
	preset().click()
	await nextTick()
	await nextTick()
	assert.equal(document.activeElement.placeholder, "Search presets…")
	assert.deepEqual(rows(), [["Standard", "true"], ["Reviewer", null]])
	await search("rev")
	assert.deepEqual(rows(), [["Reviewer", null]])
	await search("rev x")
	assert.deepEqual(rows(), [["Create a preset", null]])
	assert.match(preset().parentElement.textContent, /No matching presets/)
	await search("")
	row("Reviewer").click()
	await nextTick()
	assert.equal(flow.state.prefs.activePreset, "r1")
	assert.equal(preset().textContent.trim(), "Reviewer")
	assert.deepEqual(rows(), [])
	preset().click()
	await nextTick()
	assert.equal(preset().parentElement.querySelector("input").value, "")
	assert.deepEqual(rows(), [["Standard", null], ["Reviewer", "true"]])
	await search("zzz")
	row("Create a preset").click()
	await nextTick()
	assert.equal(creates, 1)
	assert.deepEqual(rows(), [])

	// gone once the first message is out, and from the chat it starts
	flow.state.conversation.sending = [{ key: "sending:1" }]
	await nextTick()
	assert.equal(folder(), null)
	flow.state.sessionId = "s1"
	flow.state.conversation.sending = []
	await nextTick()
	assert.equal(folder(), null)
	vm.prefill("Review this")
	const input = el.querySelector("input[type=file]")
	Object.defineProperty(input, "files", {
		configurable: true,
		value: [new dom.window.File(["document"], "notes.pdf", { type: "application/pdf" })],
	})
	input.dispatchEvent(new dom.window.Event("change", { bubbles: true }))
	await nextTick()
	assert.ok(el.textContent.includes("notes.pdf"))

	sendButton().focus()
	sendButton().click()
	await nextTick()
	await nextTick()
	// the message is already a bubble in the thread: its attachment leaves the box with the text
	assert.equal(box.value, "")
	assert.ok(!el.textContent.includes("notes.pdf"))
	assert.equal(el.querySelector('[role="status"]'), null)
	assert.equal(sent.message, "Review this")
	assert.equal(sent.attachments[0].name, "notes.pdf")
	// while it is out, the box takes the next one, and sends it without waiting for the first
	assert.equal(box.disabled, false)
	assert.equal(document.activeElement, box)
	assert.equal(el.querySelector("button[aria-label='Attach files']").disabled, false)
	assert.equal(sendButton().getAttribute("aria-busy"), "false")
	assert.equal(el.querySelector(".animate-spin"), null)
	const type = async (words) => {
		box.value = words
		box.dispatchEvent(new window.Event("input"))
		await nextTick()
	}
	const enter = async () => {
		box.dispatchEvent(new window.KeyboardEvent("keydown", { key: "Enter", bubbles: true }))
		await nextTick()
	}
	const finishFirst = finishSend
	await type("and this")
	await enter()
	assert.equal(sent.message, "and this")
	finishSend(true)
	await new Promise((resolve) => setImmediate(resolve))

	// a send that fails hands the draft back
	finishFirst(false)
	await new Promise((resolve) => setImmediate(resolve))
	assert.equal(box.value, "Review this")
	assert.ok(el.textContent.includes("notes.pdf"))
	assert.equal(sendButton().disabled, false)
	assert.equal(el.querySelector(".animate-spin"), null)

	// ahead of what was typed while it was out
	sendButton().click()
	await nextTick()
	box.value = "second"
	box.dispatchEvent(new window.Event("input"))
	finishSend(false)
	await new Promise((resolve) => setImmediate(resolve))
	assert.equal(box.value, "Review this\n\nsecond")

	// a new chat is made by its first send, which the next waits for: it spins until it lands, even once the run starts
	flow.state.sessionId = null
	await nextTick()
	sendButton().click()
	await nextTick()
	flow.state.sessionId = "s2"
	flow.state.conversation.running = true
	await nextTick()
	assert.ok(el.querySelector("button[aria-label='Send'] .animate-spin"))
	await type("too soon")
	await enter()
	assert.equal(sent.message, "Review this\n\nsecond")
	finishSend(true)
	await new Promise((resolve) => setImmediate(resolve))
	assert.equal(box.value, "too soon")
	await type("")
	assert.ok(!el.textContent.includes("notes.pdf"))
	assert.equal(el.querySelector(".animate-spin"), null)
	assert.ok(el.querySelector("button[aria-label='Stop']"))
})

test("a file attached while a message is out stays with the chat it creates; a switch or closing the composer discards it", async (t) => {
	const discarded = []
	let prepared = 0
	const flow = composerFlow({
		send: () => new Promise(() => {}),
		prepareAttachment: async (file) => ({ id: `F${++prepared}`, name: file.name, kind: "file" }),
		discardAttachments: async (ids) => discarded.push(...ids),
	})
	flow.state.sessionId = null
	flow.state.conversation = { running: false, sending: [] }
	const view = reactive({ open: true })
	const host = { render: () => (view.open ? h(Composer, { ref: "composer", commands: [], mentions: false, imagesOnly: false }) : null) }
	const { el, vm } = mount(t, host, {}, flow)
	vm.$refs.composer.prefill("first")
	await nextTick()
	el.querySelector("button[aria-label='Send']").click()
	await nextTick()
	const input = el.querySelector("input[type=file]")
	Object.defineProperty(input, "files", { value: [new window.File(["document"], "notes.pdf", { type: "application/pdf" })] })
	const attach = () => {
		input.dispatchEvent(new window.Event("change"))
		return new Promise((resolve) => setImmediate(resolve))
	}
	await attach()

	// the store opens the chat the message created with the message still on its way
	flow.state.conversation = { running: false, sending: [{ key: "sending:1" }] }
	flow.state.sessionId = "new"
	await nextTick()
	assert.ok(el.textContent.includes("notes.pdf"))
	assert.deepEqual(discarded, [])

	flow.state.conversation = { running: false, sending: [] }
	flow.state.sessionId = "other"
	await nextTick()
	assert.ok(!el.textContent.includes("notes.pdf"))
	assert.deepEqual(discarded, ["F1"])

	// the message still out, the composer goes away
	await attach()
	view.open = false
	await nextTick()
	assert.deepEqual(discarded, ["F1", "F2"])
})

test("quotes and code references stage as chips, go out under the message, and come back with a rewound draft", async (t) => {
	let sent
	let finishSend
	const flow = {
		options: { requireCwd: false, maxAttachments: 10, skillsEnabled: false },
		state: reactive({
			prefs: { mode: "ask" }, sessionId: "s1", session: null, models: [], queued: [],
			codeRefs: [{ path: "/w/a.py", rel: "a.py", start: 3, end: 3 }], quotes: ["pins the list\nin place", "stale row"],
			skills: [], conversation: { running: false }, draft: null,
		}),
		send(message) {
			sent = message
			return new Promise((resolve) => (finishSend = resolve))
		},
		addCodeRef(path, start, end) { this.state.codeRefs.push({ path, rel: path, start, end }) },
		addQuote(text) { this.state.quotes.push(text) },
		clearCodeRefs(went) { this.state.codeRefs = went ? this.state.codeRefs.filter((ref) => !went.includes(ref)) : [] },
		clearQuotes(went) { this.state.quotes = went ? this.state.quotes.filter((quote) => !went.includes(quote)) : [] },
		removeQuote(i) { this.state.quotes.splice(i, 1) },
		setDraft(draft) { this.state.draft = draft },
		notify() {},
	}
	const { el, vm } = mount(t, Composer, { commands: [], mentions: false }, flow)
	await nextTick()
	const chips = () => [...el.querySelectorAll("[title]")].filter((node) => flow.state.quotes.includes(node.title))
	assert.equal(chips().length, 2)
	assert.equal(chips()[0].textContent.trim(), "pins the list in place") // one line; the full text is the title
	chips()[1].querySelector("button[title='Remove quote']").click()
	await nextTick()
	assert.deepEqual(flow.state.quotes, ["pins the list\nin place"])
	assert.equal(el.querySelector("button[aria-label='Send']").disabled, false) // a quote alone can go

	vm.prefill("why?")
	el.querySelector("button[aria-label='Send']").click()
	await nextTick()
	assert.equal(sent, "why?\n\n> pins the list\n> in place\n\n@a.py:3")
	// staged while the send is still out: these outlive it
	flow.state.quotes.push("added meanwhile")
	flow.state.codeRefs.push({ path: "/w/b.py", rel: "b.py", start: 1, end: 1 })
	finishSend(true)
	await new Promise((resolve) => setImmediate(resolve))
	assert.deepEqual(flow.state.quotes, ["added meanwhile"])
	assert.deepEqual(flow.state.codeRefs.map((ref) => ref.rel), ["b.py"])

	// a rewound message brings its quotes and code references back as chips, in place of the staged ones
	flow.state.draft = { text: "why?\n\n> pins the list\n\n@a.py:3-4", attachments: [] }
	await nextTick()
	assert.equal(el.querySelector("textarea").value, "why?")
	assert.deepEqual(flow.state.quotes, ["pins the list"])
	assert.deepEqual(flow.state.codeRefs, [{ path: "a.py", rel: "a.py", start: 3, end: 4 }])
	assert.equal(flow.state.draft, null)
})

test("a box with a name to keep things under brings unsent words and quotes back", async (t) => {
	const kept = new Map()
	globalThis.localStorage = {
		getItem: (key) => kept.get(key) ?? null,
		setItem: (key, value) => kept.set(key, value),
		removeItem: (key) => kept.delete(key),
	}
	t.after(() => delete globalThis.localStorage)
	const flow = () => ({
		state: reactive({
			prefs: { mode: "ask" }, sessionId: null, session: null, models: [], queued: [],
			codeRefs: [], quotes: [], skills: [], conversation: { running: false, sending: [] }, draft: null,
		}),
		options: { maxAttachments: 4, skillsEnabled: false },
		addQuote(text) { this.state.quotes.push(text) },
		clearCodeRefs() {},
		clearQuotes() { this.state.quotes = [] },
		notify() {},
		send: async () => true,
	})
	const props = { commands: [], mentions: false, keepAs: "kept" }
	const first = flow()
	const one = mount(t, Composer, props, first)
	first.state.sessionId = "s1"
	await nextTick()
	one.vm.prefill("half a thought")
	first.addQuote("this line")
	await nextTick()
	const second = flow()
	const two = mount(t, Composer, props, second)
	assert.equal(two.el.querySelector("textarea").value, "half a thought")
	second.state.sessionId = "s1" // the conversation opens, which clears the quotes of another
	await nextTick()
	assert.deepEqual(second.state.quotes, ["this line"])
	two.vm.prefill("")
	second.clearQuotes()
	await nextTick()
	assert.equal(localStorage.getItem("kept"), null)
})

function preparingComposer(t) {
	const requests = []
	const sent = []
	const discarded = []
	const flow = {
		options: { requireCwd: false, maxAttachments: 10, skillsEnabled: false },
		state: reactive({
			prefs: { mode: "ask", lastModel: "GPT" }, sessionId: null, session: null, models: [], codeRefs: [],
			quotes: [], queued: [], skills: [], conversation: { running: false, sending: [] }, draft: null,
		}),
		prepareAttachment(file, model) {
			return new Promise((resolve, reject) => requests.push({ file, model, resolve, reject }))
		},
		async discardAttachments(ids) { discarded.push(...ids) },
		async send(text, items) { sent.push({ text, ids: items.map((item) => item.id) }); return true },
		clearCodeRefs() { this.state.codeRefs = [] },
		clearQuotes() { this.state.quotes = [] },
		notify() {},
	}
	const { el, vm } = mount(t, Composer, { commands: [], mentions: false, imagesOnly: false }, flow)
	vm.prefill("Read this")
	const input = el.querySelector("input[type=file]")
	Object.defineProperty(input, "files", {
		value: [new dom.window.File(["document"], "notes.pdf", { type: "application/pdf" })],
	})
	input.dispatchEvent(new dom.window.Event("change", { bubbles: true }))
	return { el, flow, requests, sent, discarded }
}

test("a send waits for its attachment's preparation, which can fail and be retried", async (t) => {
	const { el, flow, requests, sent, discarded } = preparingComposer(t)
	await nextTick()
	assert.equal(requests.length, 1)
	assert.equal(requests[0].model, "GPT")
	assert.equal(flow.state.sessionId, null)
	assert.equal(el.querySelector('[role="status"]').getAttribute("aria-label"), "Preparing notes.pdf")
	requests[0].reject(new Error("Upload failed"))
	await new Promise((resolve) => setImmediate(resolve))
	assert.ok(el.textContent.includes("Upload failed"))
	el.querySelector("button[aria-label='Send']").click()
	await nextTick()
	assert.equal(sent.length, 0)
	assert.equal(el.querySelector("textarea").value, "Read this")

	el.querySelector("button[aria-label='Retry notes.pdf']").click()
	await nextTick()
	el.querySelector("button[aria-label='Send']").click()
	await nextTick()
	assert.equal(sent.length, 0)
	assert.equal(el.querySelector("textarea").value, "Read this")
	assert.ok(el.querySelector("textarea").disabled) // it still holds the message going out
	assert.ok(el.querySelector("button[aria-label='Send'] .animate-spin"))
	requests[1].resolve({ id: "F2", name: "notes.pdf", kind: "file" })
	await new Promise((resolve) => setImmediate(resolve))
	assert.deepEqual(sent, [{ text: "Read this", ids: ["F2"] }])
	assert.equal(requests.length, 2)
	assert.equal(el.querySelector("textarea").value, "")
	assert.deepEqual(discarded, [])
})

test("a file removed, or left behind by a chat switch, while it is prepared is discarded and never sent", async (t) => {
	const { el, flow, requests, sent, discarded } = preparingComposer(t)
	await nextTick()
	el.querySelector("button[aria-label='Remove notes.pdf']").click()
	requests[0].resolve({ id: "F1", name: "notes.pdf", kind: "file" })
	await new Promise((resolve) => setImmediate(resolve))
	assert.deepEqual(discarded, ["F1"])
	assert.equal(sent.length, 0)
	assert.ok(!el.textContent.includes("notes.pdf"))

	// attached again and sent, then the chat switches before the file is ready
	el.querySelector("input[type=file]").dispatchEvent(new dom.window.Event("change", { bubbles: true }))
	await nextTick()
	el.querySelector("button[aria-label='Send']").click()
	flow.state.sessionId = "other"
	await nextTick()
	requests[1].resolve({ id: "F2", name: "notes.pdf", kind: "file" })
	await new Promise((resolve) => setImmediate(resolve))
	assert.equal(sent.length, 0)
	assert.equal(el.querySelector("textarea").value, "Read this")
	assert.ok(!el.textContent.includes("notes.pdf")) // a switch drops staged files, send or not
})

test("the settings shell renders a host's tabs and panels, as a page on a phone", async (t) => {
	const groups = [{ label: "Settings", tabs: [{ id: "alpha", label: "Alpha", icon: "x" }, { id: "beta", label: "Beta", icon: "y" }] }]
	const flow = { state: reactive({ settingsOpen: true }), setSettingsOpen() {} }
	const { el, unmount } = mount(t, {
		render: () => h(SettingsDialog, { groups }, {
			alpha: () => h("p", { "data-test": "alpha" }, "A"),
			beta: () => h("p", { "data-test": "beta" }, "B"),
		}),
	}, {}, flow)
	assert.deepEqual([...el.querySelectorAll("[data-stub=SettingsNavItem]")].map((b) => b.textContent.trim()), ["Alpha", "Beta"])
	assert.deepEqual([...el.querySelectorAll("[data-stub=SettingsPanel]")].map((p) => `${p.dataset.value}:${p.textContent.trim()}`), ["alpha:A", "beta:B"])
	unmount() // the page below has the browser's history to itself

	// a narrow frame worked by a mouse, like the launcher's panel, keeps the dialog
	layout.narrow = true
	t.after(() => (layout.narrow = false))
	const panel = mount(t, { render: () => h(SettingsDialog, { groups }) }, {}, flow)
	assert.deepEqual([!!panel.el.querySelector("[data-stub=SettingsDialog]"), panel.el.querySelector("[role=dialog]")], [true, null])
	panel.unmount()

	// a phone shows them as a page: a list whose rows open their panel, a way back, a close
	layout.narrow = layout.phone = true
	t.after(() => (layout.narrow = layout.phone = false))
	const narrow = { state: reactive({ settingsOpen: false }), setSettingsOpen: (open) => (narrow.state.settingsOpen = open) }
	const beta = reactive({ form: false, dirty: false }) // a sub-page in beta's panel, like a record's form
	const { el: host } = mount(t, {
		render: () => h(SettingsDialog, { groups }, {
			alpha: () => h("p", { "data-test": "alpha" }, "A"),
			beta: () => beta.form
				? h(SettingsPage, {
					title: "Edit beta",
					back: "Back to beta",
					onBack: () => (beta.dirty ? (dialogStack.value = [{ id: 1 }]) : (beta.form = false)),
				})
				: h("p", { "data-test": "beta" }, "B"),
		}),
	}, {}, narrow)
	// a slide or a back is a chain of 0ms timers (frames, history steps): more waits in turn than it has links outlast it
	// on a busy machine too, which a set time does not
	const slid = async () => {
		for (let step = 0; step < 10; step++) await new Promise((resolve) => setTimeout(resolve))
	}
	// a phone's back goes back a screen: each page and dialog is an entry in the browser's history, added after a tap
	const entries = () => window.history.state?.flowSettings ?? 0
	const phoneBack = () => (window.history.back(), slid())
	const tap = () => document.body.click()
	tap()
	narrow.state.settingsOpen = true
	await slid()
	const page = () => host.querySelector("[role=dialog]")
	const rows = () => [...page().querySelectorAll("nav button")].map((row) => row.textContent.trim())
	assert.deepEqual([rows(), entries()], [["Alpha", "Beta"], 1])
	page().querySelectorAll("nav button")[1].click()
	await slid()
	assert.deepEqual([rows(), page().querySelector("[data-test=beta]")?.textContent, entries()], [[], "B", 2])
	// the sub-page's way back is the header's, to its section, and not a second button of its own
	beta.form = true
	await nextTick()
	const head = () => page().querySelector("header button")
	assert.deepEqual([head().textContent.trim(), page().querySelector("button[title='Back to beta']"), entries()], ["Beta", null, 3])
	// a phone turned mid-edit keeps the page until settings closes: the form stays mounted, its way back the header's
	const form = page().querySelector("h2")
	layout.narrow = layout.phone = false
	await nextTick()
	assert.deepEqual([page()?.querySelector("h2") === form, page()?.querySelector("button[title='Back to beta']")], [true, null])
	layout.narrow = layout.phone = true
	await nextTick()
	head().click()
	await slid()
	assert.deepEqual([beta.form, head().textContent.trim(), entries()], [false, "Settings", 2])
	// a form with changes asks first, and the back closes the ask: an ask a tap opened is an entry of its own
	tap()
	beta.form = beta.dirty = true
	await nextTick()
	head().click()
	await nextTick()
	assert.deepEqual([beta.form, dialogStack.value.length, entries()], [true, 1, 4])
	await phoneBack()
	assert.deepEqual([beta.form, dialogStack.value.length, entries()], [true, 0, 3])
	// one the back opens can't be (no tap since), so the form is short of its entry until the next tap
	await phoneBack()
	assert.deepEqual([beta.form, dialogStack.value.length, entries()], [true, 1, 2])
	await phoneBack()
	assert.deepEqual([beta.form, dialogStack.value.length, entries()], [true, 0, 1])
	tap()
	await nextTick()
	assert.equal(entries(), 3)
	beta.dirty = false
	await phoneBack()
	assert.deepEqual([beta.form, head().textContent.trim(), entries()], [false, "Settings", 2])
	;[...page().querySelectorAll("button")].find((button) => button.textContent.trim() === "Settings").click()
	await slid()
	assert.deepEqual([rows(), page().querySelector("[data-test=beta]"), entries()], [["Alpha", "Beta"], null, 1])
	await phoneBack()
	assert.deepEqual([narrow.state.settingsOpen, entries()], [false, 0])
	// the close leaves every page's entry
	tap()
	narrow.state.settingsOpen = true
	await slid()
	page().querySelectorAll("nav button")[1].click()
	await slid()
	page().querySelector("button[title=Close]").click()
	await slid()
	assert.deepEqual([narrow.state.settingsOpen, entries()], [false, 0])
	// settings opened before the frame was a phone's keeps its dialog until it closes: one entry, whatever
	// section the page last showed, so one back closes it
	layout.narrow = layout.phone = false
	tap()
	narrow.state.settingsOpen = true
	await slid()
	assert.equal(entries(), 0)
	layout.narrow = layout.phone = true
	await nextTick()
	assert.deepEqual([page(), !!host.querySelector("[data-stub=SettingsDialog]"), entries()], [null, true, 1])
	await phoneBack()
	assert.deepEqual([narrow.state.settingsOpen, entries()], [false, 0])
})

test("a settings page takes a way back and actions beside its heading, or after its body when narrow", (t) => {
	let backs = 0
	const page = () => mount(t, {
		render: () => h(SettingsPage, { title: "Edit agent", back: "Back to agents", onBack: () => backs++ }, {
			actions: () => h("button", { "data-test": "toggle" }, "Enabled"),
			default: () => h("p", "fields"),
			footer: () => h("button", { "data-test": "save" }, "Save"),
		}),
	}, {}, {}).el
	const el = page()
	assert.equal(el.querySelector("h2").textContent, "Edit agent")
	assert.equal(el.textContent, "Edit agentEnabledfieldsSave")
	assert.ok(el.querySelector(".border-t [data-test=save]"), "the footer sits outside the scrolling body")
	el.querySelector("button[title='Back to agents']").click()
	assert.equal(backs, 1)
	const bare = mount(t, SettingsPage, { title: "General" }, {})
	assert.equal(bare.el.querySelector(".flow-icon-btn"), null)
	assert.equal(bare.el.querySelector(".border-t"), null)
	// in a narrow panel beside a wide window, the page sits in a wide dialog
	layout.narrow = true
	t.after(() => (layout.narrow = false))
	assert.equal(page().textContent, "Edit agentEnabledfieldsSave")
	layout.narrowWindow = true
	t.after(() => (layout.narrowWindow = false))
	assert.equal(page().textContent, "Edit agentfieldsEnabledSave")
})

test("rewind is offered on a logged message of a chat that can rewind, and nowhere else", async (t) => {
	const { createFlowStore } = await import("../src/store.js")
	const UserBubble = await loadComponent("UserBubble")
	const rewind = (store, entry) =>
		mount(t, UserBubble, { entry: { type: "user_message", content: "hello", ...entry } }, store).el.querySelector(
			'button[title="Rewind to this message"]',
		)
	// the host client's capability decides, for the bubbles and the composer's /rewind
	for (const supported of [false, true]) {
		const client = supported ? { rewind() {} } : {}
		const store = createFlowStore(client, { requireCwd: false, skillsEnabled: false })
		assert.equal(!!rewind(store, { seq: 2 }), supported)
		const composer = mount(t, Composer, { mentions: false }, store)
		composer.vm.prefill("/rewind")
		await nextTick()
		assert.equal(composer.el.textContent.includes("Branch from before your last message"), supported)
	}

	const store = createFlowStore({ rewind() {} }, { requireCwd: false, skillsEnabled: false })
	// not a message steered into a running turn, though the run's own message has one
	store.state.conversation.steeredSeqs = [4]
	assert.equal(rewind(store, { seq: 4 }), null)
	assert.ok(rewind(store, { seq: 2 }))
	// not a message still on its way
	assert.equal(rewind(store, {}), null)
	// not in a chat the host reports read-only
	store.state.session = { read_only: true }
	assert.equal(rewind(store, { seq: 2 }), null)
})

function rowButton(el, text) {
	return [...el.querySelectorAll("button")].find((button) => button.textContent.includes(text))
}

test("a steered message waits below the running turn, Working under it, the turn still live above", async (t) => {
	const conversation = reactive(initialConversation())
	applyEvent(conversation, { type: "run_started", seq: 1, ts: 10 })
	applyEvent(conversation, { type: "user_message", seq: 2, ts: 10, content: "list files" })
	applyEvent(conversation, { type: "tool_call_display_ready", id: "call-1", name: "bash", arguments: { command: "ls" } })
	conversation.steering.push({ key: "steering:1", entry: { type: "user_message", content: "only src", ts: 11 } })
	const flow = { options: {}, state: reactive({ sessionId: "s1", loading: false, conversation }) }
	const { el } = mount(t, MessageList, {}, flow)
	await nextTick()

	const bubble = el.querySelector("[data-prompt-key='steering:1']")
	const liveTool = rowButton(el, "Running command")
	assert.ok(liveTool.querySelector(".flow-shimmer"))
	assert.ok(bubble.compareDocumentPosition(liveTool) & bubble.DOCUMENT_POSITION_PRECEDING)
	assert.equal(bubble.nextElementSibling.textContent.trim(), "Working")

	// the turn's own status stays with the turn
	conversation.liveLabel = "Thinking"
	await nextTick()
	assert.equal(bubble.nextElementSibling.textContent.trim(), "Working")
})

test("open thoughts and tool rows stay open as the run ends, and their turn unfolded even once they close, until it is folded; a click focuses nothing", async (t) => {
	const conversation = reactive(initialConversation())
	applyEvent(conversation, { type: "run_started", seq: 1, ts: 10 })
	applyEvent(conversation, { type: "user_message", seq: 2, ts: 10, content: "list files" })
	applyEvent(conversation, { type: "thinking_delta", thinking: "I should list them" })
	const flow = { options: {}, state: reactive({ sessionId: "s1", loading: false, conversation }) }
	const { el } = mount(t, MessageList, {}, flow)
	await nextTick()
	const panel = () => el.querySelector(".flow-md:not([data-message-text] *)")
	assert.equal(panel(), null)
	rowButton(el, "Thinking").click()
	await nextTick()
	assert.ok(panel())
	// a thought's one chevron sits in its icon's place, turned while open
	const chevron = (label) => {
		const row = rowButton(el, label)
		const found = row.querySelectorAll("[class*=lucide-chevron]")
		assert.equal(found.length, 1)
		assert.equal(found[0].parentElement, row.firstElementChild)
		return found[0]
	}
	assert.ok(chevron("Thinking").classList.contains("rotate-90"))

	// the thought merges into a tool group
	applyEvent(conversation, { type: "tool_call_display_ready", id: "call-1", name: "bash", arguments: { command: "ls" } })
	await nextTick()
	assert.ok(rowButton(el, "Thought"))
	assert.ok(panel())
	assert.ok(chevron("Thought").classList.contains("rotate-90"))

	applyEvent(conversation, {
		type: "assistant_message",
		seq: 3,
		ts: 11,
		content: [
			{ type: "thinking", thinking: "I should list them" },
			{ type: "tool_call", id: "call-1", name: "bash", arguments: { command: "ls" } },
		],
		stop_reason: "tool_use",
	})
	applyEvent(conversation, { type: "tool_result", seq: 4, ts: 12, tool_call_id: "call-1", content: "a.js" })
	await nextTick()
	rowButton(el, "ls").click()
	await nextTick()
	assert.ok(el.querySelector("pre"))

	applyEvent(conversation, { type: "assistant_message", seq: 5, ts: 13, content: [{ type: "text", text: "One file." }], stop_reason: "stop" })
	applyEvent(conversation, { type: "run_ended", seq: 6, ts: 13, reason: "done" })
	await nextTick()
	const fold = el.querySelector("[data-turn-fold] button")
	assert.equal(fold.getAttribute("aria-expanded"), "true")
	assert.ok(panel())
	assert.ok(el.querySelector("pre"))

	// closing them leaves the turn unfolded; folding it by hand closes the rows with it
	rowButton(el, "Thought").click()
	rowButton(el, "ls").click()
	await nextTick()
	assert.equal(panel(), null)
	assert.equal(fold.getAttribute("aria-expanded"), "true")
	rowButton(el, "ls").click()
	await nextTick()
	fold.click()
	await nextTick()
	assert.equal(fold.getAttribute("aria-expanded"), "false")
	assert.equal(el.querySelector("pre"), null)

	// a click doesn't focus the thread's buttons, links or summaries, so a closing dialog can't scroll back to one:
	// false once a handler cancels the press, which is what stops the browser focusing
	const press = (target) => target.dispatchEvent(new window.MouseEvent("mousedown", { bubbles: true, cancelable: true }))
	assert.equal(press(el.querySelector("[data-turn-fold] span")), false)
	// links in replies and summaries in host tool views take focus on click too
	const thread = el.querySelector(".flow-thread")
	thread.insertAdjacentHTML("beforeend", '<a href="#x">docs</a><details><summary>Fields</summary></details>')
	assert.equal(press(thread.querySelector("a[href]")), false)
	assert.equal(press(thread.querySelector("summary")), false)
	assert.equal(press(thread), true)
})

test("a run of tool calls shares one line, the latest calls while it works and what they did after; it opens to their rows, and a setting lists every call", async (t) => {
	const conversation = reactive(initialConversation())
	const prefs = reactive({})
	const flow = { options: {}, state: reactive({ sessionId: "s1", loading: false, conversation, prefs }) }
	const bash = { id: "c1", name: "bash", arguments: { command: "ls" }, display: [{ text: "Running command · " }, { text: "List files", arg: "description" }] }
	const read = { id: "c2", name: "read", arguments: { path: "/w/a.js" }, display: [{ text: "Reading file " }, { text: "/w/a.js", arg: "path" }] }
	applyEvent(conversation, { type: "run_started", seq: 1, ts: 10 })
	applyEvent(conversation, { type: "user_message", seq: 2, ts: 10, content: "tidy up" })
	applyEvent(conversation, { type: "tool_call_display_ready", ...bash })
	const { el } = mount(t, MessageList, {}, flow)
	await nextTick()
	const line = () => [...el.querySelectorAll("button[aria-expanded]")].find((button) => !button.closest("[data-turn-fold]"))
	const output = () => el.querySelector("pre")

	// the line reads the running call, shimmering, and holds it until the next call or a real wait
	assert.equal(line().textContent, "List files")
	assert.ok(line().querySelector(".flow-shimmer"))
	assert.equal(rowButton(el, "ls"), undefined)
	applyEvent(conversation, { type: "assistant_message", seq: 3, ts: 11, content: [{ type: "tool_call", ...bash }], stop_reason: "tool_use" })
	applyEvent(conversation, { type: "tool_result", seq: 4, ts: 12, tool_call_id: "c1", content: "a.js" })
	await nextTick()
	assert.equal(line().textContent, "List files")
	applyEvent(conversation, { type: "retry", status: "scheduled" })
	await nextTick()
	assert.equal(line().textContent, "Retrying")
	applyEvent(conversation, { type: "retry", status: "started" })
	applyEvent(conversation, { type: "tool_call_display_ready", ...read })
	await nextTick()
	assert.equal(line().textContent, "Reading file a.js")

	// it opens to the rows, each with its own dropdown; closing it closes them
	line().click()
	await nextTick()
	assert.equal(line().getAttribute("aria-expanded"), "true")
	assert.ok(el.querySelector(".flow-tool-live").textContent.includes("/w/a.js"))
	rowButton(el, "List files").click()
	await nextTick()
	assert.equal(output().textContent, "a.js")
	line().click()
	await nextTick()
	assert.equal(output(), null)
	line().click()
	await nextTick()
	assert.equal(output(), null)

	// back-to-back calls of one kind share the line
	const readB = { id: "c4", name: "read", arguments: { path: "/w/b.js" }, display: [{ text: "Reading file " }, { text: "/w/b.js", arg: "path" }] }
	applyEvent(conversation, { type: "assistant_message", seq: 5, ts: 13, content: [{ type: "tool_call", ...read }], stop_reason: "tool_use" })
	applyEvent(conversation, { type: "tool_result", seq: 6, ts: 14, tool_call_id: "c2", content: "let a" })
	applyEvent(conversation, { type: "tool_call_display_ready", ...readB })
	await nextTick()
	assert.equal(line().textContent, "Reading file a.js, b.js")

	// settled, it lists what the calls did and says one failed; left open it holds its turn unfolded
	applyEvent(conversation, { type: "assistant_message", seq: 7, ts: 15, content: [{ type: "tool_call", ...readB }], stop_reason: "tool_use" })
	applyEvent(conversation, { type: "tool_result", seq: 8, ts: 16, tool_call_id: "c4", content: "no such file", is_error: true })
	applyEvent(conversation, { type: "assistant_message", seq: 9, ts: 17, content: [{ type: "text", text: "Tidy." }], stop_reason: "stop" })
	applyEvent(conversation, { type: "run_ended", seq: 10, ts: 17, reason: "done" })
	await nextTick()
	assert.equal(line().textContent, "Ran commands, Read files · 1 failed")
	assert.equal(line().querySelector(".flow-shimmer"), null)
	assert.ok(rowButton(el, "List files"))
	const fold = el.querySelector("[data-turn-fold] button")
	assert.equal(fold.getAttribute("aria-expanded"), "true")

	// the setting puts every call on its own row
	prefs.separateToolCalls = true
	await nextTick()
	assert.equal(line(), undefined)
	assert.ok(rowButton(el, "List files"))

	// folding the turn closes the line with it
	prefs.separateToolCalls = false
	await nextTick()
	fold.click()
	await nextTick()
	assert.equal(fold.getAttribute("aria-expanded"), "false")

	// a host's tool reads in the host's words; a lone call that has run is its own row, with no line over it
	const step = { call: { id: "c3", name: "read_records", arguments: {} }, result: null }
	const host = { options: { presentTool: () => ({ label: "Reading Records", subject: "Invoice" }) }, state: {} }
	const working = mount(t, ToolGroup, { steps: [step], sealed: false }, host)
	assert.equal(working.el.querySelector("button").textContent, "Reading Records · Invoice")
	const done = mount(t, ToolGroup, { steps: [{ ...step, result: { content: "[]" } }] }, host)
	assert.equal(done.el.querySelector("[aria-expanded]"), null)
	assert.ok(done.el.textContent.includes("Invoice"))

	// settled, a host's tools read in its past tense and a custom tool by its name, each once
	const said = { read_records: "Read records", run_report: "Ran reports" }
	const past = { options: { presentTool: (name) => ({ label: name, done: said[name] }) }, state: {} }
	const run = ["read_records", "get_weather", "read_records", "run_report"].map((name, i) => ({ call: { id: `p${i}`, name, arguments: {} }, result: { content: "" } }))
	const settled = mount(t, ToolGroup, { steps: run }, past)
	assert.equal(settled.el.querySelector("button").textContent, "Read records, Get weather, Ran reports")
})

test("a streaming table keeps its scroll box as rows and text arrive", async (t) => {
	const props = reactive({ text: "| a | b |\n| --- | --- |\n| 1 | 2 |" })
	const { el } = mount(t, { render: () => h(MarkdownContent, props) }, {}, {})
	const box = el.querySelector(".flow-md-table")
	props.text += "\n| 3 | 4 |\n\nAfter the table"
	await nextTick()
	assert.equal(el.querySelector(".flow-md-table"), box)
	assert.equal(box.querySelectorAll("tbody tr").length, 2)
	assert.ok(el.textContent.includes("After the table"))
})

test("a code block inside a list item renders as a code block, in its item", async (t) => {
	const text = "2. Set it:\n   ```bash\n   bench set-config k v\n   ```\n3. Retry."
	const { el } = mount(t, { render: () => h(MarkdownContent, { text }) }, {}, {})
	const list = el.querySelector("ol")
	assert.equal(list.getAttribute("start"), "2")
	const items = list.querySelectorAll(":scope > li")
	assert.equal(items.length, 2)
	assert.ok(items[0].querySelector("[data-stub=CodeBlock]"))
	assert.ok(items[0].textContent.includes("Set it:"))
	assert.equal(el.querySelector("pre"), null)
})

test("the composer keeps the thread's room at the sides, the same before and after the prompt rail comes", async (t) => {
	for (const promptRail of [undefined, false]) {
		const conversation = reactive(initialConversation())
		const flow = { ...composerFlow(), options: { promptRail } }
		flow.state.conversation = conversation
		const list = mount(t, MessageList, {}, flow)
		const box = mount(t, Composer, { commands: [], mentions: false }, flow)
		const wide = (el) => /(^| )md:px-/.test(el.className)
		for (let seq = 1; seq <= 4; seq++) {
			applyEvent(conversation, { type: "user_message", seq, ts: seq, content: `ask ${seq}` })
			await nextTick()
			assert.equal(wide(list.el.querySelector("[data-flow-thread]")), promptRail !== false)
			assert.equal(wide(box.el.querySelector("[data-flow-box]").closest(".flow-column").parentElement), promptRail !== false)
		}
		assert.equal(Boolean(list.el.querySelector("[data-stub=PromptRail]")), promptRail !== false)
	}
})

test("the room kept for a scrollbar comes out of the thread's own padding", async (t) => {
	const sizes = { offsetWidth: 820, clientWidth: 790 }
	for (const [name, value] of Object.entries(sizes)) {
		const own = Object.getOwnPropertyDescriptor(window.HTMLElement.prototype, name)
		Object.defineProperty(window.HTMLElement.prototype, name, { configurable: true, get: () => value })
		t.after(() => (own ? Object.defineProperty(window.HTMLElement.prototype, name, own) : delete window.HTMLElement.prototype[name]))
	}
	const flow = { options: {}, state: reactive({ sessionId: "s1", loading: false, conversation: reactive(initialConversation()) }) }
	const { el } = mount(t, MessageList, {}, flow)
	await nextTick()
	assert.equal(el.querySelector("[data-flow-thread]").style.getPropertyValue("--flow-gutter"), "15px")
})

test("a view on the bottom stays there when a panel or the window resizes the list, unless an opened row pushed it off; only the reader's own scroll follows again", async (t) => {
	const observers = []
	globalThis.ResizeObserver = class {
		constructor(callback) {
			this.callback = callback
			this.targets = new Set()
			observers.push(this)
		}
		observe(target) {
			this.targets.add(target)
		}
		disconnect() {
			this.targets.clear()
		}
	}
	t.after(() => delete globalThis.ResizeObserver)
	const conversation = reactive(initialConversation())
	applyEvent(conversation, { type: "user_message", seq: 1, ts: 10, content: "wait what" })
	applyEvent(conversation, { type: "assistant_message", seq: 2, ts: 11, content: [{ type: "text", text: "Context." }], stop_reason: "stop" })
	const flow = { options: {}, state: reactive({ sessionId: "s1", loading: false, conversation }) }
	const { el } = mount(t, MessageList, {}, flow)
	await nextTick()
	// jsdom has no layout: the list's scroll geometry is faked (scrollTop clamps like a
	// browser's) and resizes are reported by hand
	const thread = el.querySelector(".flow-thread")
	const list = thread.parentElement
	const box = { height: 2165, top: 0 }
	Object.defineProperty(list, "clientHeight", { get: () => 816 })
	Object.defineProperty(list, "scrollHeight", { get: () => box.height })
	Object.defineProperty(list, "scrollTop", {
		get: () => box.top,
		set: (value) => (box.top = Math.max(0, Math.min(value, box.height - 816))),
	})
	const scrolled = () => list.dispatchEvent(new window.Event("scroll"))
	const resize = (...targets) => {
		for (const observer of observers) {
			const entries = targets.filter((target) => observer.targets.has(target)).map((target) => ({ target }))
			if (entries.length) observer.callback(entries)
		}
	}
	list.scrollTop = box.height
	scrolled()

	// a panel opens: the text re-wraps taller and the browser keeps the visible lines in place
	box.height = 2325
	list.scrollTop += 107
	resize(list, thread)
	scrolled()
	assert.equal(list.scrollTop, 2325 - 816)

	// a slight widening: the browser moves the view up with the lines it keeps in place
	box.height = 2245
	list.scrollTop -= 54
	resize(list, thread)
	scrolled()
	await nextTick()
	assert.equal(list.scrollTop, 2245 - 816)
	assert.equal(el.querySelector("button[title='Scroll to bottom']"), null)

	// a row opened below the view, then a panel opening, leaves the view where it is
	box.height = 2400
	resize(thread)
	box.height = 2480
	resize(list, thread)
	assert.equal(list.scrollTop, 2245 - 816)

	// our own scroll to the bottom (a row nudged into view) doesn't follow again; the reader's does
	const down = () => el.querySelector("button[title='Scroll to bottom']")
	list.scrollTop = 0
	scrolled()
	await nextTick()
	assert.ok(down())
	list.scrollTop = box.height
	scrolled()
	await nextTick()
	assert.ok(down())
	list.scrollTop = 0
	scrolled()
	list.dispatchEvent(new window.Event("wheel"))
	list.scrollTop = box.height
	scrolled()
	await nextTick()
	assert.equal(down(), null)
})

test("a saved preset stays open as saved: a new one becomes an edit of itself, the Standard one locks the core tools, a chat marks the one it was made with, and the composer's \"Create a preset\" opens a blank one", async (t) => {
	const { createFlowStore } = await import("../src/store.js")
	const SettingsPresets = await loadComponent("SettingsPresets")
	globalThis.localStorage = { getItem: () => null, setItem() {} }
	t.after(() => delete globalThis.localStorage)
	const tools = [
		{ name: "bash", description: "Run a command", extension: null, bundled: false },
		{ name: "grep", description: "Search files", extension: null, bundled: true },
		{ name: "hello", description: "Say hi", extension: "hello", bundled: false },
	]
	const store = createFlowStore({ async tools() { return { tools } } }, { requireCwd: false, skillsEnabled: false })
	const { el } = mount(t, SettingsPresets, {}, store)
	const button = (label) => [...el.querySelectorAll("button")].find((b) => b.textContent === label)
	const type = (field, value) => {
		field.value = value
		field.dispatchEvent(new window.Event("input"))
		return nextTick()
	}
	button("New preset").click()
	await nextTick()
	await type(el.querySelector("input"), "Reviewer ")
	button("Save").click()
	await nextTick()
	assert.equal(el.querySelector("h2").textContent, "Edit preset")
	assert.equal(el.querySelector("input").value, "Reviewer")
	assert.ok(button("Save").disabled)
	assert.ok(button("Delete"))

	await type(el.querySelector("textarea"), "Be brief.")
	button("Save").click()
	await nextTick()
	assert.deepEqual(store.state.presets.map((p) => [p.name, p.prompt]), [["Reviewer", "Be brief."]]) // updated, not a second preset
	el.querySelector("button[title='Back to presets']").click()
	await nextTick()

	assert.match(el.textContent, /Core tools and the built-in prompt/) // no list yet: nothing to count
	await store.refreshTools()
	await nextTick()
	assert.match(el.textContent, /2 of 3 tools/) // the Standard row: core and extensions on, bundled off

	el.querySelector("button[title='Edit preset']").click() // the Standard row comes first
	await nextTick()
	assert.equal(el.querySelector("h2").textContent, "Standard preset")
	assert.equal(el.querySelector("input[type=text]"), null, "no name to edit")
	assert.equal(el.querySelector("textarea"), null, "no prompt to edit")
	const boxes = [...el.querySelectorAll("input[type=checkbox]")]
	assert.deepEqual(boxes.map((box) => [box.checked, box.disabled]), [[true, true], [false, false], [true, false]])
	assert.ok(button("Save").disabled)

	boxes[1].click()
	await nextTick()
	assert.ok(!button("Save").disabled)
	button("Save").click()
	await nextTick()
	assert.deepEqual(store.state.prefs.defaultPreset, { tools: ["grep"], extensionTools: ["hello"] })
	assert.equal(el.querySelector("h2").textContent, "Standard preset") // the form stays open
	assert.ok(button("Save").disabled)
	el.querySelector("button[title='Back to presets']").click()
	await nextTick()
	assert.match(el.textContent, /3 of 3 tools/)

	// inside a chat, the list marks the preset the chat records
	const marked = () => [...el.querySelectorAll(".bg-surface-gray-1 .text-base-medium")].map((name) => name.textContent)
	assert.deepEqual(marked(), ["Standard"])
	store.state.sessionId = "s1"
	store.state.session = { config: { preset: store.state.presets[0].id } }
	await nextTick()
	assert.deepEqual(marked(), ["Reviewer"])

	// settings opens on this tab, on a blank preset; the next opening is the list again
	store.createPreset()
	assert.deepEqual([store.state.settingsOpen, store.state.settingsTab], [true, "presets"])
	assert.equal(mount(t, SettingsPresets, {}, store).el.querySelector("h2").textContent, "New preset")
	assert.equal(mount(t, SettingsPresets, {}, store).el.querySelector("h2").textContent, "Agent presets")
})

function subagentConversation() {
	const conversation = reactive(initialConversation())
	applyEvent(conversation, { type: "run_started", seq: 1, ts: 10 })
	applyEvent(conversation, { type: "user_message", seq: 2, ts: 10, content: "go" })
	applyEvent(conversation, {
		type: "assistant_message",
		seq: 3,
		ts: 11,
		content: [{ type: "tool_call", id: "c1", name: "subagent", arguments: { task: "count", description: "count beans" } }],
	})
	applyEvent(conversation, { type: "run_started", seq: 4, ts: 11, subagent_id: "c1" })
	applyEvent(conversation, { type: "user_message", seq: 5, ts: 11, content: "count", subagent_id: "c1" })
	return conversation
}

test("a sub-agent's row opens its tab and shows its state, or keeps its dropdown for a host without a workspace panel", async (t) => {
	const conversation = subagentConversation()
	const opened = []
	const prefs = { separateToolCalls: true } // the row itself, not its run's fold
	const flow = { options: {}, state: reactive({ sessionId: "s1", loading: false, conversation, prefs }), openSubagent: (id) => opened.push(id) }
	const { el } = mount(t, MessageList, {}, flow)
	await nextTick()
	const row = () => rowButton(el, "count beans")
	assert.ok(row().textContent.includes("Working"))
	applyEvent(conversation, { type: "thinking_delta", thinking: "hmm", subagent_id: "c1" })
	await nextTick()
	assert.ok(row().textContent.includes("Thinking"))
	row().click()
	await nextTick()
	assert.deepEqual(opened, ["c1"])
	assert.equal(el.querySelector("pre"), null)

	applyEvent(conversation, { type: "assistant_message", seq: 6, ts: 12, content: [{ type: "text", text: "forty-two" }], subagent_id: "c1" })
	applyEvent(conversation, { type: "run_ended", seq: 7, ts: 12, reason: "done", subagent_id: "c1" })
	applyEvent(conversation, {
		type: "tool_result", seq: 8, ts: 12, tool_call_id: "c1", name: "subagent",
		content: "forty-two\n\n[subagent_id: c1]", details: { subagent_id: "c1", agent: "researcher", end_reason: "done" },
	})
	await nextTick()
	assert.ok(row().textContent.includes("researcher"))
	assert.ok(!el.textContent.includes("forty-two")) // the child's answer lives in its tab

	// a host without a workspace panel keeps the row's dropdown
	const done = subagentConversation()
	applyEvent(done, { type: "assistant_message", seq: 6, ts: 12, content: [{ type: "text", text: "forty-two" }], subagent_id: "c1" })
	applyEvent(done, { type: "run_ended", seq: 7, ts: 12, reason: "done", subagent_id: "c1" })
	applyEvent(done, {
		type: "tool_result", seq: 8, ts: 12, tool_call_id: "c1", name: "subagent",
		content: "forty-two\n\n[subagent_id: c1]", details: { subagent_id: "c1", agent: "general", end_reason: "done" },
	})
	const bare = mount(t, MessageList, {}, {
		options: { workspace: false },
		state: reactive({ sessionId: "s1", loading: false, conversation: done, prefs }),
		openSubagent: (id) => opened.push(id),
	})
	await nextTick()
	rowButton(bare.el, "count beans").click()
	await nextTick()
	assert.deepEqual(opened, ["c1"])
	assert.ok(bare.el.querySelector("pre").textContent.includes("forty-two"))
})

test("a sub-agent's tab says it is loading with its session, starting until it runs, then draws its thread with the session's rows", async (t) => {
	const conversation = subagentConversation()
	const prefs = { separateToolCalls: true }
	const flow = { options: {}, capabilities: { rewind: true }, state: reactive({ sessionId: "s1", loading: true, conversation, prefs }) }
	const { el } = mount(t, SubagentView, { id: "c9" }, flow)
	assert.ok(el.textContent.includes("Loading"))
	assert.ok(!el.textContent.includes("Starting"))
	flow.state.loading = false
	await nextTick()
	assert.ok(!el.textContent.includes("Loading"))
	assert.ok(el.textContent.includes("Starting…"))

	const { el: view } = mount(t, SubagentView, { id: "c1" }, flow)
	await nextTick()
	assert.ok(view.textContent.includes("count")) // the task bubble
	assert.equal(view.querySelector("button[title='Rewind to this message']"), null)
	applyEvent(conversation, {
		type: "assistant_message", seq: 6, ts: 12, subagent_id: "c1",
		content: [{ type: "tool_call", id: "c2", name: "bash", arguments: { command: "wc -l beans" } }],
	})
	applyEvent(conversation, { type: "tool_result", seq: 7, ts: 12, tool_call_id: "c2", content: "42", subagent_id: "c1" })
	await nextTick()
	rowButton(view, "wc -l beans").click() // the same tool dropdowns
	await nextTick()
	assert.equal(view.querySelector("pre").textContent, "42")

	applyEvent(conversation, { type: "assistant_message", seq: 8, ts: 13, content: [{ type: "text", text: "forty-two" }], subagent_id: "c1" })
	applyEvent(conversation, { type: "run_ended", seq: 9, ts: 13, reason: "done", subagent_id: "c1" })
	await nextTick()
	assert.ok(view.querySelector("[data-turn-fold] button").textContent.includes("Worked")) // and the same turn fold
	assert.ok(view.querySelector("[data-stub='AssistantText']"))
})

test("the workspace panel is inert while closed, slides only as it opens or shuts, draws a sub-agent's tab itself, takes the host's menu, view and empty state, and fills a narrow frame", async (t) => {
	const conversation = subagentConversation()
	const workspace = reactive({
		open: false, maximized: false, view: null, active: "c1",
		tabs: [{ kind: "subagent", path: "c1", name: "Sub-agent: beans" }],
	})
	const flow = { options: {}, state: reactive({ sessionId: "s1", loading: false, conversation, workspace, prefs: {} }) }
	const panel = {
		render: () => h(WorkspacePanel, null, {
			actions: () => h("button", { "data-host": "add" }, "+"),
			view: ({ tab }) => h("div", { "data-host": "view" }, tab?.path ?? "no tab"),
			empty: () => h("p", { "data-host": "empty" }, "Nothing open"),
		}),
	}
	t.mock.timers.enable({ apis: ["setTimeout"] })
	const { el } = mount(t, panel, {}, flow)
	await nextTick()
	// closed, its hidden buttons can't take focus
	const aside = el.querySelector("aside")
	assert.ok(aside.hasAttribute("inert"))
	// it slides as it opens, and only then: a frame crossing the narrow width moves it at once
	const sliding = () => aside.className.includes("transition-")
	assert.ok(!sliding())
	workspace.open = true
	await nextTick()
	assert.ok(!aside.hasAttribute("inert"))
	assert.ok(sliding())
	t.mock.timers.tick(250)
	await nextTick()
	assert.ok(!sliding())

	assert.ok(el.querySelector("[role='tab']").textContent.includes("Sub-agent: beans"))
	assert.ok(el.querySelector("[data-host='add']"))
	assert.ok(el.textContent.includes("count")) // the child's task bubble: the panel draws the thread
	assert.equal(el.querySelector("[data-host='view']"), null)

	workspace.tabs.push({ kind: "editor", path: "beans.txt", name: "beans.txt" })
	workspace.active = "beans.txt"
	await nextTick()
	assert.equal(el.querySelector("[data-host='view']").textContent, "beans.txt")
	assert.ok(!el.textContent.includes("count")) // the thread left with its tab

	workspace.tabs.splice(0)
	workspace.active = null
	workspace.view = "files" // a view with no tab yet stands in for one
	await nextTick()
	assert.equal(el.querySelector("[data-host='view']").textContent, "no tab")
	assert.ok(el.querySelector("[role='tab']").textContent.includes("Files"))

	workspace.view = null
	await nextTick()
	assert.equal(el.querySelector("[role='tab']"), null)
	assert.equal(el.querySelector("[data-host='add']"), null)
	assert.ok(el.querySelector("[data-host='empty']"))

	// a narrow frame's panel fills it already: no full screen, only the close
	assert.ok(el.querySelector("button[title='Full screen']"))
	layout.narrow = true
	t.after(() => (layout.narrow = false))
	await nextTick()
	assert.deepEqual([el.querySelector("button[title='Full screen']"), !!el.querySelector("button[title='Close panel']")], [null, true])
	assert.ok(!sliding())
})

const settle = () => new Promise((resolve) => setImmediate(resolve))

// monaco can't run under jsdom: a fake of what the editor view calls, keeping its
// models by uri like monaco does (one per uri, gone once disposed)
const monacoModels = new Map()
let anonymousModels = 0
function fakeEditor() {
	let model = null
	return {
		addCommand() {},
		onDidChangeCursorSelection() {},
		addContentWidget() {},
		getModel: () => model,
		setModel: (next) => (model = next),
		updateOptions() {},
		dispose() {},
	}
}
globalThis.monaco = {
	KeyMod: { CtrlCmd: 2048 },
	KeyCode: { KeyS: 49 },
	Uri: { file: (path) => `file://${path}` },
	editor: {
		create: fakeEditor,
		createDiffEditor: () => ({ ...fakeEditor(), getModifiedEditor: fakeEditor }),
		createModel(value, language, uri = `inmemory://${++anonymousModels}`) {
			assert.ok(!monacoModels.has(uri), `a second model for ${uri}`)
			let version = 1
			const listeners = []
			const model = {
				getValue: () => value,
				// typing and a refetch both land here
				setValue(text) {
					value = text
					version++
					for (const listener of listeners) listener()
				},
				getAlternativeVersionId: () => version,
				getLanguageId: () => language ?? "plaintext",
				onDidChangeContent: (listener) => listeners.push(listener),
				dispose: () => monacoModels.delete(uri),
			}
			monacoModels.set(uri, model)
			return model
		},
		defineTheme() {},
		setTheme() {},
	},
}

// the harness app's panel and file view on the real store, browsing /proj
async function editorPanel(t, client = {}) {
	const { createFlowStore } = await import("../src/store.js")
	globalThis.localStorage = { getItem: () => null, setItem() {} }
	globalThis.MutationObserver = window.MutationObserver
	globalThis.getComputedStyle = (el) => window.getComputedStyle(el)
	const daemon = { readFile: async (cwd, path) => ({ path, content: "v0" }), ...client }
	const store = createFlowStore(daemon, { requireCwd: false, skillsEnabled: false })
	store.setCwd("/proj")
	const panel = { render: () => h(WorkspacePanel, null, { view: () => h(EditorView) }) }
	const { el } = mount(t, panel, {}, store)
	// after the unmount: an editor still loading then finds no element and stops
	t.after(() => {
		delete globalThis.localStorage
		delete globalThis.MutationObserver
		delete globalThis.getComputedStyle
	})
	return { el, store }
}

test("an open file keeps unsaved edits through a save in flight, a sub-agent's tab and a closed panel, and frees its model once closed", async (t) => {
	const writes = []
	let finish
	const { el, store } = await editorPanel(t, {
		writeFsFile(cwd, path, content) {
			writes.push(content)
			return new Promise((resolve) => (finish = () => resolve({ path })))
		},
	})
	await store.openFile("/proj/a.txt")
	await settle()
	const model = (path) => monacoModels.get(`file://${path}`)
	const tab = store.state.workspace.tabs[0]
	// keys typed while a save is in flight stay, and the tab stays unsaved
	const save = () => el.querySelector("[title='Save (⌘S)']").click()
	model("/proj/a.txt").setValue("v0A")
	await nextTick()
	save()
	model("/proj/a.txt").setValue("v0AB") // typed before the write returns
	finish()
	await settle()
	assert.equal(model("/proj/a.txt").getValue(), "v0AB")
	assert.equal(tab.content, "v0A")
	assert.equal(tab.dirty, true)

	save() // nothing typed this time: the tab ends clean
	finish()
	await settle()
	assert.deepEqual(writes, ["v0A", "v0AB"])
	assert.equal(tab.content, "v0AB")
	assert.equal(tab.dirty, false)

	// unsaved edits outlive a sub-agent's tab and a panel closed from the Files view
	model("/proj/a.txt").setValue("v0AB edited")
	assert.equal(tab.dirty, true)
	store.openSubagent("c1")
	await settle()
	assert.ok(el.textContent.includes("Starting…")) // the sub-agent's tab is the one showing
	store.selectFile("/proj/a.txt")
	await settle()
	assert.equal(model("/proj/a.txt").getValue(), "v0AB edited")

	store.showFilesView()
	store.setWorkspaceOpen(false)
	await settle()
	store.setWorkspaceOpen(true)
	await settle()
	assert.equal(store.state.workspace.active, "/proj/a.txt")
	assert.equal(model("/proj/a.txt").getValue(), "v0AB edited")
	assert.equal(tab.dirty, true)

	// a tab closed behind a sub-agent's, or a chat left, still frees its model
	await store.openFile("/proj/b.txt")
	await settle()
	model("/proj/b.txt").setValue("v0 too")
	store.selectFile("c1")
	store.closeFile("/proj/b.txt")
	await settle()
	assert.equal(model("/proj/b.txt"), undefined)
	store.startNewChat()
	await settle()
	assert.equal(model("/proj/a.txt"), undefined)
})

test("the changed-files list stops polling once the panel closes", async (t) => {
	t.mock.timers.enable({ apis: ["setTimeout"] })
	let polls = 0
	const { el, store } = await editorPanel(t, {
		gitFileDiff: async (cwd, path) => ({ path, original: "old", modified: "new" }),
		gitChanges: async () => (polls++, { root: "/proj", files: [] }),
	})
	await store.openDiffFile("/proj/a.txt")
	await settle()
	el.querySelector("[title='Show files']").click()
	await settle()
	t.mock.timers.tick(3000)
	await settle()
	assert.equal(polls, 2)

	store.setWorkspaceOpen(false)
	await settle()
	for (let i = 0; i < 3; i++) {
		t.mock.timers.tick(3000)
		await settle()
	}
	assert.equal(polls, 2)
})

test("the files bar opens for a chat restored to its Files view, and only another chat's workspace closes it", async (t) => {
	const { el, store } = await editorPanel(t)
	await store.openFile("/proj/a.txt")
	await settle()
	const barOpen = () => el.querySelector("[title='Hide files']") !== null
	const workspace = (fields) => ({ open: false, maximized: false, tabs: [], active: null, view: null, ...fields })
	// the bar's search takes the caret two timeouts on, after a menu's own
	const searchFocused = async () => {
		await new Promise((resolve) => setTimeout(() => setTimeout(resolve)))
		return document.activeElement === el.querySelector("input[placeholder='Search files']")
	}
	assert.equal(barOpen(), false)

	// a chat switch, as the store does it: a fresh workspace, then the next chat's restored one
	store.state.workspace = workspace()
	store.state.sessionId = "s2"
	store.state.session = { config: { cwd: "/proj" } }
	store.state.workspace = workspace({ open: true, view: "files" })
	await nextTick()
	assert.equal(barOpen(), true)
	assert.equal(await searchFocused(), false) // a restored view leaves the caret where it was

	// a new chat's first send opens the chat on the workspace it was browsing
	store.startNewChat()
	await nextTick()
	store.showFilesView()
	await nextTick()
	assert.equal(await searchFocused(), true) // opened by hand, its search has the caret
	await store.openFile("/proj/c.txt") // picked from the bar, which stays open
	await settle()
	assert.equal(barOpen(), true)
	store.state.sessionId = "s3"
	store.state.session = { config: { cwd: "/proj" } }
	await nextTick()
	assert.equal(barOpen(), true)

	const tab = { kind: "editor", path: "/proj/b.txt", name: "b.txt", content: "b", original: null, error: null, loading: false, dirty: false, diff: false }
	store.state.workspace = workspace({ open: true, tabs: [tab], active: tab.path })
	store.state.sessionId = "s4"
	await nextTick()
	assert.equal(barOpen(), false)
})

test("each sub-agent's tab keeps its own place in its thread", async (t) => {
	const conversation = subagentConversation()
	applyEvent(conversation, {
		type: "assistant_message",
		seq: 6,
		ts: 12,
		content: [{ type: "tool_call", id: "c2", name: "subagent", arguments: { task: "weigh", description: "weigh beans" } }],
	})
	applyEvent(conversation, { type: "run_started", seq: 7, ts: 12, subagent_id: "c2" })
	applyEvent(conversation, { type: "user_message", seq: 8, ts: 12, content: "weigh", subagent_id: "c2" })
	const workspace = reactive({
		open: true, maximized: false, view: null, active: "c1",
		tabs: [{ kind: "subagent", path: "c1", name: "Sub-agent: count" }, { kind: "subagent", path: "c2", name: "Sub-agent: weigh" }],
	})
	const flow = { options: {}, state: reactive({ sessionId: "s1", loading: false, conversation, workspace, prefs: {} }) }
	const { el } = mount(t, WorkspacePanel, {}, flow)
	await nextTick()
	const list = el.querySelector(".flow-thread").parentElement
	let top = 1500
	Object.defineProperty(list, "clientHeight", { get: () => 500 })
	Object.defineProperty(list, "scrollHeight", { get: () => 2000 })
	Object.defineProperty(list, "scrollTop", { get: () => top, set: (value) => (top = value) })
	list.dispatchEvent(new window.Event("scroll"))
	list.scrollTop = 300 // read up the first thread
	list.dispatchEvent(new window.Event("scroll"))
	await nextTick()
	assert.ok(el.querySelector("button[title='Scroll to bottom']"))

	workspace.active = "c2"
	await nextTick()
	assert.ok(el.textContent.includes("weigh"))
	assert.equal(el.querySelector("button[title='Scroll to bottom']"), null) // follows its own live end
	assert.notEqual(el.querySelector(".flow-thread").parentElement, list)
})

// types into the files bar's search box, short of the debounce
async function typeQuery(el, query) {
	const input = el.querySelector("input")
	input.value = query
	input.dispatchEvent(new window.Event("input"))
	await nextTick()
}

// types a query and lets its debounced search land
async function typeSearch(t, el, query) {
	await typeQuery(el, query)
	t.mock.timers.tick(200) // the query's debounce
	await settle()
}

const press = (el, key) => el.dispatchEvent(new window.KeyboardEvent("keydown", { key }))

test("a folder in the file search results folds and unfolds, and stays folded until the search is cleared", async (t) => {
	t.mock.timers.enable({ apis: ["setTimeout"] })
	const results = {
		o: ["src/a/one.js", "src/two.js", "top.js"],
		on: ["src/a/one.js", "src/one.md"],
		a: ["src/a/", "src/a/a.js"],
	}
	const flow = {
		state: reactive({ workspace: { tabs: [], active: null }, prefs: {} }),
		explorerCwd: () => "/w",
		listFiles: async (path) => ({ path: path || "/w", entries: path ? [{ name: "a.js", type: "file" }, { name: "one.js", type: "file" }] : [] }),
		searchFiles: async (query) => ({ path: "/w", matches: results[query], truncated: false }),
	}
	const { el } = mount(t, FilesBar, { open: true, mode: "files" }, flow)
	const search = (query) => typeSearch(t, el, query)
	const row = (path) => el.querySelector(`[title='/w/${path}']`)
	const rows = () => [...el.querySelectorAll("[title^='/w/']")].map((r) => r.textContent.trim())
	const toggle = async (path) => {
		row(path).click()
		await nextTick()
	}

	await search("o")
	assert.deepEqual(rows(), ["src", "a", "one.js", "two.js", "top.js"])
	await toggle("src/a")
	assert.deepEqual(rows(), ["src", "a", "two.js", "top.js"])
	assert.ok(row("src/a").querySelector(".lucide-chevron-right"))
	// a screen reader hears whether a folder is open; a file has nothing to say
	assert.equal(row("src/a").getAttribute("aria-expanded"), "false")
	assert.equal(row("src").getAttribute("aria-expanded"), "true")
	assert.equal(row("top.js").hasAttribute("aria-expanded"), false)
	press(row("src"), "Enter")
	await nextTick()
	assert.deepEqual(rows(), ["src", "top.js"])
	press(row("src"), " ")
	await nextTick()
	assert.deepEqual(rows(), ["src", "a", "two.js", "top.js"]) // the inner fold outlives its parent's

	await search("on")
	assert.deepEqual(rows(), ["src", "a", "one.md"]) // refining the query keeps folds
	await search("")
	await search("on")
	assert.deepEqual(rows(), ["src", "a", "one.js", "one.md"]) // a new search starts open

	// emptied and retyped inside the debounce: the search never sees the empty box
	await toggle("src/a")
	await typeQuery(el, "")
	await search("o")
	assert.deepEqual(rows(), ["src", "a", "one.js", "two.js", "top.js"])

	// a folder found by its name starts shut, then opens onto all it holds
	await search("a")
	assert.deepEqual(rows(), ["src", "a"])
	assert.equal(row("src/a").getAttribute("aria-expanded"), "false")
	await toggle("src/a")
	await settle()
	assert.deepEqual(rows(), ["src", "a", "a.js", "one.js"])
})

test("a folder in the file tree opens with Space, says it's open, and stays open through a search", async (t) => {
	t.mock.timers.enable({ apis: ["setTimeout"] })
	const dirs = { "": [{ name: "src", type: "dir" }], "/w/src": [{ name: "a.js", type: "file" }] }
	const flow = {
		state: reactive({ workspace: { tabs: [], active: null }, prefs: {} }),
		explorerCwd: () => "/w",
		listFiles: async (path = "") => ({ path: path || "/w", entries: dirs[path] }),
		searchFiles: async () => ({ path: "/w", matches: ["src/a.js"], truncated: false }),
	}
	const { el } = mount(t, FilesBar, { open: true, mode: "files" }, flow)
	const shown = (path) =>
		[...el.querySelectorAll(`[title='${path}']`)].filter((r) => !r.closest("[style*='display: none']"))
	await settle()
	const folder = el.querySelector("[title='/w/src']")
	assert.equal(folder.getAttribute("aria-expanded"), "false")
	press(folder, " ")
	await settle()
	assert.equal(folder.getAttribute("aria-expanded"), "true")
	assert.equal(shown("/w/src/a.js").length, 1)

	await typeSearch(t, el, "a")
	assert.equal(shown("/w/src").length, 1) // the results only; the tree is out of sight
	await typeSearch(t, el, "")
	assert.equal(shown("/w/src/a.js").length, 1)
})

test("the transcript reads each step as text, a user message by its time, a tool by its name with its arguments and result folded, and each step's JSON a click away", async (t) => {
	const conversation = initialConversation()
	applyEvent(conversation, { type: "user_message", seq: 2, ts: 1700000000, content: "find the leak" })
	applyEvent(conversation, {
		type: "assistant_message",
		seq: 3,
		content: [{ type: "tool_call", id: "a", name: "read", arguments: { path: "server.py" } }],
	})
	applyEvent(conversation, {
		type: "usage",
		seq: 4,
		input_tokens: 1000,
		output_tokens: 40,
		cache_read_tokens: 900,
		context_window: 200000,
	})
	applyEvent(conversation, { type: "tool_result", seq: 5, tool_call_id: "a", name: "read", content: "leaky line" })

	const flow = {
		state: reactive({ transcriptOpen: true, conversation, session: null }),
		setTranscriptOpen(open) {
			flow.state.transcriptOpen = open
		},
	}
	mount(t, TranscriptDialog, {}, flow)
	await nextTick()

	const panel = document.querySelector("[role=dialog]")
	assert.match(panel.textContent, /Tokens1k.*Input1k.*Output40.*Model calls1.*Context1kof 200k/s)
	const row = (role) => [...panel.querySelectorAll("span.font-mono")].find((el) => el.textContent === role).parentElement
	assert.match(row("user").textContent, new RegExp(`^user\\s*find the leak\\s*${formatTime(1700000000).replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}\\s*JSON\\s*$`))
	assert.doesNotMatch(panel.textContent, /Turn/)
	assert.match(row("assistant").textContent, /Called read.*1k in · 40 out · 900 cached/s)
	// a tool reads as its name, its arguments and result unfolding on a click; no JSON until asked
	const tool = row("tool")
	assert.equal(tool.querySelector("code").textContent, "read")
	assert.equal(tool.querySelector("pre"), null)
	assert.doesNotMatch(panel.textContent, /"type"/)
	const buttons = () => [...tool.querySelectorAll("button[aria-expanded]")]
	assert.deepEqual(buttons().map((button) => button.textContent.trim()), ["Arguments", "Result", "JSON"])
	buttons()[0].click()
	buttons()[1].click()
	await nextTick()
	const pres = tool.querySelectorAll("pre")
	assert.match(pres[0].textContent, /"path": "server\.py"/)
	assert.equal(pres[1].textContent, "leaky line")
	buttons()[0].click()
	buttons()[1].click()
	const json = buttons()[2]
	json.click()
	await nextTick()
	assert.equal(json.getAttribute("aria-expanded"), "true")
	// the name above, then its input and output
	assert.match(tool.textContent, /^tool\s*read\s*Arguments\s*Result\s*input\s*\{\s*"type": "tool_call".*"path": "server\.py".*output\s*\{\s*"type": "tool_result".*"content": "leaky line"/s)
	assert.doesNotMatch(panel.textContent, /"seq"|"context_window"/) // Flow's own fields stay out
	// the system prompt's stand-in has no JSON
	assert.equal(row("system").querySelector("button"), null)

	// beside Close, the steps go out as JSON: copied, or downloaded as a file
	assert.ok(panel.querySelector("[data-stub=CopyButton]"))
	const saved = []
	t.mock.method(URL, "createObjectURL", (blob) => (saved.push(blob), "blob:transcript"))
	t.mock.method(URL, "revokeObjectURL", () => {})
	t.mock.method(window.HTMLAnchorElement.prototype, "click", function () {
		saved.push(this.download)
	})
	panel.querySelector("button[title='Download JSON']").click()
	assert.equal(saved[1], "transcript-chat.json")
	const file = JSON.parse(await saved[0].text())
	assert.deepEqual(file.rows.map((row) => row.kind), ["system", "user", "assistant", "tool"])
	assert.equal(file.rows[3].output.content, "leaky line")
	panel.querySelector("button[title=Close]").click()
	assert.equal(flow.state.transcriptOpen, false)
})

test("the transcript shows the real system prompt, folded, where the host sends it, and the stand-in where it does not", async (t) => {
	const conversation = initialConversation()
	applyEvent(conversation, { type: "user_message", seq: 2, content: "hi" })
	const asked = []
	const flow = {
		state: reactive({ transcriptOpen: true, sessionId: "s1", conversation, session: null }),
		systemPrompt: async (sid) => (asked.push(sid), sid === "s1" ? "Be brief." : null),
		setTranscriptOpen() {},
	}
	mount(t, TranscriptDialog, {}, flow)
	await new Promise((resolve) => setTimeout(resolve))
	await nextTick()
	const panel = document.querySelector("[role=dialog]")
	const fold = [...panel.querySelectorAll("button[aria-expanded]")].find((button) => button.textContent.trim() === "System prompt")
	assert.deepEqual(asked, ["s1"])
	assert.doesNotMatch(panel.textContent, /Be brief\./)
	fold.click()
	await nextTick()
	assert.match(panel.textContent, /Be brief\./)

	flow.state.sessionId = "s2"
	await new Promise((resolve) => setTimeout(resolve))
	await nextTick()
	assert.match(panel.textContent, /System prompt\./)
})

test("the sidebar's header menu names the account, and leads to the host's apps, settings and out", async (t) => {
	const done = []
	const flow = {
		state: reactive({ sessions: [], folders: null, sessionsLoading: false, sessionsMore: false, sessionId: null, prefs: { openFolders: [] } }),
		sessionTitle: (session) => session.title,
		folderName: (path) => path,
		setFolderOpen() {},
		setSidebarView() {},
		setSettingsOpen: (open) => done.push(["settings", open]),
	}
	const apps = [{ title: "Desk", route: "/desk", logo: "/desk.svg" }]
	const user = { full_name: "Jane Doe", email: "jane@example.com", user_image: null }
	const { el } = mount(t, SessionSidebar, { apps, logout: () => done.push(["logout"]), user }, flow)
	el.querySelector("[data-stub=Dropdown] button").click()
	await nextTick()
	const items = () => [...el.querySelectorAll("[role=menuitem]")]
	assert.deepEqual(items().map((item) => item.textContent), ["Jane Doe", "Apps", "Settings", "Log out"])
	assert.equal(items()[0].dataset.description, "jane@example.com")
	assert.equal(items()[0].disabled, true)
	items()[2].click()
	await new Promise((resolve) => setTimeout(() => setTimeout(resolve))) // once the menu has handed focus back
	items()[3].click()
	assert.deepEqual(done, [["settings", true], ["logout"]])
	// no footer: Settings lives in the menu
	assert.equal([...el.querySelectorAll("[data-stub=SidebarItem]")].some((row) => row.textContent.includes("Settings")), false)
})

test("a host with no apps or log out keeps Settings alone in the sidebar's menu", async (t) => {
	const flow = {
		state: reactive({ sessions: [], folders: null, sessionsLoading: false, sessionsMore: false, sessionId: null, prefs: { openFolders: [] } }),
		sessionTitle: (session) => session.title,
		folderName: (path) => path,
		setFolderOpen() {},
		setSidebarView() {},
	}
	const { el } = mount(t, SessionSidebar, {}, flow)
	el.querySelector("[data-stub=Dropdown] button").click()
	await nextTick()
	assert.deepEqual([...el.querySelectorAll("[role=menuitem]")].map((item) => item.textContent), ["Settings"])
})

test("the chat list groups chats by their folder, says it is loading, not that there are no chats, and stays as it is while the search finds chats of its own", async (t) => {
	t.mock.timers.enable({ apis: ["setTimeout"] })
	const opened = [] // what the rows' buttons asked for
	const flow = {
		options: {},
		state: reactive({
			sessions: [],
			sessionsLoading: true,
			sessionsMore: false,
			sessionId: null,
			prefs: { openFolders: [] },
		}),
		startNewChat({ cwd }) {
			opened.push(`new chat in ${cwd}`)
		},
		openSession(sid) {
			opened.push(sid)
		},
		sessionTitle: (session) => session.title,
		folderName: (path) => path.split("/").pop(),
		// past a full page, the search asks the host too
		findSessions: async (query) => (query === "old" ? [{ session_id: "o1", title: "Old plan" }] : []),
		setFolderOpen(cwd, open) {
			const others = flow.state.prefs.openFolders.filter((path) => path !== cwd)
			flow.state.prefs.openFolders = open ? [...others, cwd] : others
		},
		setSidebarView(view) {
			Object.assign(flow.state.prefs, view)
		},
	}
	const { el, unmount } = mount(t, SessionSidebar, {}, flow)
	assert.ok(el.textContent.includes("Loading"))
	assert.ok(!el.textContent.includes("No chats yet"))
	flow.state.sessionsLoading = false
	await nextTick()
	assert.ok(!el.textContent.includes("Loading"))
	assert.ok(el.textContent.includes("No chats yet"))

	// the search sits in the list's header
	const button = (title) => el.querySelector(`button[title='${title}']`)
	const search = () => [...el.querySelectorAll("[data-stub=SidebarItem]")].find((row) => row.textContent.trim() === "Search")
	flow.state.sessions = [{ session_id: "s1", title: "Alpha" }]
	await nextTick()
	search().querySelector("button").click()
	await nextTick()
	const rows = () => [...el.querySelectorAll("[data-stub=SidebarItem]")]
	const labels = () => rows().map((row) => row.textContent.trim())
	const found = () => [...el.querySelectorAll("[role=option]")].map((option) => option.textContent.trim())
	const click = async (label) => {
		rows().find((row) => row.textContent.trim() === label).querySelector("button").click()
		await nextTick()
	}
	assert.deepEqual(found(), ["New chat", "Alpha"])
	// a query that matches nothing leaves the list its chats
	await typeSearch(t, el, "beta")
	assert.deepEqual(found(), [])
	assert.deepEqual(labels(), ["New chat", "Search", "Alpha"])
	// a chat the host finds past the loaded page lists in the search alone, and opens from it
	await typeSearch(t, el, "old")
	assert.deepEqual(found(), ["Old plan"])
	assert.deepEqual(labels(), ["New chat", "Search", "Alpha"])
	el.querySelector("[role=option]").click()
	await settle()
	assert.deepEqual(opened.splice(0), ["o1"])

	// chats without a folder list flat
	button("Close search").click()
	await nextTick()
	assert.deepEqual(labels(), ["New chat", "Search", "Alpha"])
	assert.ok(el.textContent.includes("Chats") && !el.textContent.includes("Workspaces"))

	// with one, under its workspace, most recent first, the latest five and the open chat
	const app = Array.from({ length: 7 }, (_, i) => ({ session_id: `a${i}`, title: `App ${i}`, cwd: "/w/app" }))
	flow.state.sessions = [app[0], { session_id: "b", title: "Api work", cwd: "/w/api" }, ...app.slice(1)]
	flow.state.sessionId = "a6" // the chat on screen opens its workspace
	flow.state.session = { config: { cwd: "/w/app" } }
	await settle()
	const workspaces = ["app", "App 0", "App 1", "App 2", "App 3", "App 4", "App 6", "Show 1 more", "api"]
	assert.deepEqual(labels(), ["New chat", "Search", ...workspaces])
	assert.ok(el.textContent.includes("Workspaces"))

	// a hovered chat's card shows its whole title and its workspace
	const card = () => el.querySelector("[data-card]")
	const trigger = rows().find((row) => row.textContent.trim() === "App 1").querySelector("[data-stub=HoverCard]")
	trigger.dispatchEvent(new window.PointerEvent("pointerenter"))
	await nextTick()
	assert.deepEqual([...card().firstElementChild.children].map((line) => line.textContent.trim()), ["App 1", "app"])
	trigger.dispatchEvent(new window.PointerEvent("pointerleave"))
	await nextTick()
	assert.equal(card(), null)
	// a press on the row puts its card away, even one still in its hover dwell, until the pointer leaves
	const chatRow = trigger.closest("[data-stub=SidebarItem]")
	trigger.dispatchEvent(new window.PointerEvent("pointerenter"))
	await nextTick()
	chatRow.dispatchEvent(new window.PointerEvent("pointerdown", { bubbles: true }))
	await nextTick()
	assert.equal(card(), null)
	trigger.dispatchEvent(new window.PointerEvent("pointerenter"))
	await nextTick()
	assert.equal(card(), null)
	chatRow.dispatchEvent(new window.PointerEvent("pointerleave"))
	trigger.dispatchEvent(new window.PointerEvent("pointerenter"))
	await nextTick()
	assert.ok(card())
	trigger.dispatchEvent(new window.PointerEvent("pointerleave"))
	await nextTick()
	// and a workspace's, its name and folder
	const folderTrigger = rows().find((row) => row.textContent.trim() === "app").querySelector("[data-stub=HoverCard]")
	folderTrigger.dispatchEvent(new window.PointerEvent("pointerenter"))
	await nextTick()
	assert.deepEqual([...card().firstElementChild.children].map((line) => line.textContent.trim()), ["app", "/w/app"])
	folderTrigger.dispatchEvent(new window.PointerEvent("pointerleave"))
	await nextTick()
	await click("Show 1 more")
	assert.deepEqual(labels().slice(8, 11), ["App 5", "App 6", "Show less"])
	await click("api")
	await click("app")
	t.mock.timers.runAll() // the folded rows leave once their animation's frames pass
	assert.deepEqual(labels(), ["New chat", "Search", "app", "api", "Api work"])
	assert.deepEqual(flow.state.prefs.openFolders, ["/w/api"])

	// a search lists its matches itself: the workspaces stay folded as they were
	search().querySelector("button").click()
	await nextTick()
	await typeSearch(t, el, "app 5")
	assert.deepEqual(found(), ["App 5"])
	assert.deepEqual(labels(), ["New chat", "Search", "app", "api", "Api work"])
	assert.equal(el.querySelector("input").getAttribute("aria-label"), "Search chats") // not its close button's title

	// closing the search clears it
	button("Close search").click()
	await nextTick()
	assert.ok(search() && !el.querySelector("input"))
	search().querySelector("button").click()
	await nextTick()
	assert.equal(el.querySelector("input").value, "")
	button("Close search").click()
	await nextTick()

	// the filters menu lists the chats in one list; a drag puts a chat where it's dropped and
	// switches to manual order, where each keeps its place and a new chat lands on top
	const pickView = async (label) => {
		const item = () => [...el.querySelectorAll("[role=menuitem]")].find((option) => option.textContent === label)
		if (!item()) button("Group and sort").click()
		await nextTick()
		item().click()
		await nextTick()
	}
	await pickView("In one list")
	assert.deepEqual(labels().slice(2, 5), ["App 0", "Api work", "App 1"])
	const row = (label) => rows().find((item) => item.textContent.trim() === label)
	const pointer = (type, target, init = {}) => {
		// Vue skips the row's drag listener for a press in the millisecond the row was made, once its
		// card-hold listener has seen it; a person's press always comes later
		if (type === "pointerdown") for (const at = Date.now(); Date.now() === at; );
		target.dispatchEvent(
			new window.PointerEvent(type, {
				pointerType: "mouse",
				clientY: type === "pointerdown" ? 100 : 0,
				buttons: type === "pointerup" ? 0 : 1,
				bubbles: true,
				...init,
			}),
		)
	}
	t.after(() => delete document.elementFromPoint)
	const drag = async (from, to) => {
		document.elementFromPoint = () => row(to).querySelector("button") // jsdom has no layout: the pointer is over `to`, above its middle
		pointer("pointerdown", row(from))
		pointer("pointermove", window)
		await nextTick()
		assert.ok(row(to).classList.contains("drop-before"))
		pointer("pointerup", window)
		await nextTick()
	}
	// a press whose release never comes drops nothing: a move with no button held ends it, and
	// a ctrl-click (a Mac's right click) never starts one
	document.elementFromPoint = () => row("App 0").querySelector("button")
	pointer("pointerdown", row("App 1"))
	pointer("pointermove", window)
	await nextTick()
	assert.ok(row("App 0").classList.contains("drop-before"))
	pointer("pointermove", window, { buttons: 0 })
	await nextTick()
	assert.ok(!row("App 0").classList.contains("drop-before"))
	pointer("pointerdown", row("App 1"), { ctrlKey: true })
	pointer("pointermove", window)
	await nextTick()
	assert.ok(!row("App 0").classList.contains("drop-before"))
	pointer("pointerup", window)
	assert.equal(flow.state.prefs.sidebarOrder, undefined)
	flow.state.prefs.chatOrder = ["b"] // an older manual order gives way to the one on screen
	await drag("App 6", "App 0")
	assert.deepEqual(labels().slice(2, 5), ["App 6", "App 0", "Api work"])
	assert.equal(flow.state.prefs.sidebarOrder, "manual")
	await pickView("Workspace")
	await drag("api", "app")
	assert.deepEqual(labels(), ["New chat", "Search", "api", "Api work", "app"])

	// a list with pages still to load can't be reordered: a drop saves every chat's place
	flow.state.sessionsMore = true
	await nextTick()
	assert.equal(row("Api work").querySelector("button").getAttribute("data-reorder"), null)
	flow.state.sessionsMore = false
	await nextTick()

	// a row's own buttons act alone and start no drag: the new-chat button leaves its workspace
	// folded, and a chat's ••• doesn't open the chat
	for (const [label, title] of [["app", "New chat in app"], ["Api work", "Chat options"]]) {
		const own = row(label).querySelector(`button[title='${title}']`)
		pointer("pointerdown", own)
		pointer("pointermove", window)
		await nextTick()
		assert.ok(!el.querySelector("aside").classList.contains("flow-reordering"))
		pointer("pointerup", window)
		own.click()
		await nextTick()
	}
	assert.deepEqual(opened, ["new chat in /w/app"])
	assert.deepEqual(labels(), ["New chat", "Search", "api", "Api work", "app"])
	flow.state.sessions = [{ session_id: "n", title: "New one", cwd: "/w/api" }, ...flow.state.sessions]
	await settle()
	assert.deepEqual(labels(), ["New chat", "Search", "api", "New one", "Api work", "app"])
	assert.equal(flow.state.prefs.chatOrder[0], "n")

	// a new chat on screen opens its folded workspace
	flow.state.sessions = [{ session_id: "a7", title: "App 7", cwd: "/w/app" }, ...flow.state.sessions]
	flow.state.sessionId = "a7"
	await settle()
	const appChats = () => labels().slice(labels().indexOf("app") + 1)
	assert.deepEqual(appChats(), ["App 7", "App 6", "App 0", "App 1", "App 2", "App 3", "App 4", "App 5", "Show less"])

	// a chat dropped beside the open chat shown past the first five stays in view
	await click("Show less")
	flow.state.sessionId = "a5"
	await settle()
	assert.deepEqual(appChats(), ["App 7", "App 6", "App 0", "App 1", "App 2", "App 5", "Show 2 more"])
	await drag("App 7", "App 5")
	assert.deepEqual(appChats(), ["App 6", "App 0", "App 1", "App 2", "App 3", "App 4", "App 7", "App 5", "Show less"])

	// a phone's workspace shows no new-chat button: a long press opens its menu, as a chat's does.
	// The open drawer's backdrop comes once the script knows the frame is narrow
	const backdrop = () => el.querySelector("button[aria-label='Close sidebar']")
	assert.equal(backdrop(), null)
	layout.phone = layout.narrow = true
	t.after(() => (layout.phone = layout.narrow = false))
	await nextTick()
	assert.ok(backdrop())
	assert.equal(el.querySelector("button[title='New chat in app']"), null)
	// a row's open menu joins its text: each row is held from before its press
	const [workspace, chat] = [row("app"), row("App 6")]
	const press = (target) => target.dispatchEvent(new window.PointerEvent("pointerdown", { pointerType: "touch", bubbles: true }))
	const menu = (target) => [...target.querySelectorAll("[role=menuitem]")].map((item) => item.textContent)
	press(workspace)
	t.mock.timers.tick(500)
	await nextTick()
	assert.deepEqual(menu(workspace), ["New chat"])
	workspace.querySelector("[role=menuitem]").click()
	await nextTick()
	assert.equal(opened.at(-1), "new chat in /w/app")
	press(chat)
	t.mock.timers.tick(500)
	await nextTick()
	assert.deepEqual(menu(chat), ["Rename", "Delete"])
	layout.phone = layout.narrow = false
	await nextTick()

	// a drag in flight when the sidebar goes ends there, dropping nothing
	const order = [...flow.state.prefs.chatOrder]
	document.elementFromPoint = () => row("App 6").querySelector("button")
	pointer("pointerdown", row("App 0"))
	pointer("pointermove", window)
	await nextTick()
	unmount()
	pointer("pointerup", window)
	assert.deepEqual(flow.state.prefs.chatOrder, order)

	// a host showing a page in the chat's place has its say first: a chat changes once it lets go
	const asks = []
	const host = mount(t, SessionSidebar, { beforeSwitch: () => new Promise((resolve) => asks.push(resolve)) }, flow)
	const hostRow = (label) => [...host.el.querySelectorAll("[data-stub=SidebarItem]")].find((item) => item.textContent.trim() === label)
	opened.length = 0
	hostRow("New chat").querySelector("button").click()
	hostRow("Api work").querySelector("button").click()
	await settle()
	assert.deepEqual(opened, [])
	asks[0](false)
	asks[1](true)
	await settle()
	assert.deepEqual(opened, ["b"])
})

test("a daemon's workspaces list by their own names, a new or empty one on top, chats in none last; a new one opens with a chat, and a workspace's menu renames or deletes it", async (t) => {
	t.mock.timers.enable({ apis: ["setTimeout"] })
	const asked = []
	dialog.prompt = dialog.confirm = (options) => asked.push(options)
	t.after(() => {
		delete dialog.prompt
		delete dialog.confirm
	})
	const done = []
	const flow = {
		options: {},
		state: reactive({
			sessions: [
				// started through a link to the workspace's folder
				{ session_id: "a", title: "Fix the cart", cwd: "/w/shop-link", workspace: "/w/shop" },
				{ session_id: "b", title: "Old notes", cwd: "/w/gone", workspace: null },
			],
			sessionsLoading: false,
			sessionsMore: false,
			sessionId: null,
			folders: [
				{ path: "/w/shop", name: "Shop" },
				{ path: "/w/empty", name: "empty" },
			],
			prefs: { openFolders: ["/w/shop"] },
		}),
		sessionTitle: (session) => session.title,
		folderName: (path) => flow.state.folders.find((folder) => folder.path === path)?.name ?? path.split("/").pop(),
		setFolderOpen() {},
		setSidebarView(view) {
			Object.assign(flow.state.prefs, view)
		},
		startNewChat: ({ cwd }) => done.push(["new chat", cwd]),
		pickFolder: async () => "/w/new",
		async addFolder(path) {
			flow.state.folders = [...flow.state.folders, { path, name: "new" }]
			return flow.state.folders.at(-1)
		},
		renameFolder: (path, name) => done.push(["rename", path, name]),
		removeFolder: (path) => done.push(["delete", path]),
	}
	const { el } = mount(t, SessionSidebar, {}, flow)
	const rows = () => [...el.querySelectorAll("[data-stub=SidebarItem]")]
	const labels = () => rows().map((row) => row.textContent.trim())
	const row = (label) => rows().find((item) => item.textContent.trim() === label)
	const button = (title) => el.querySelector(`button[title='${title}']`)
	const search = () => [...el.querySelectorAll("[data-stub=SidebarItem]")].find((row) => row.textContent.trim() === "Search")
	assert.deepEqual(labels(), ["New chat", "Search", "empty", "Shop", "Fix the cart", "Old notes"])
	assert.ok(el.textContent.includes("Ungrouped"))
	assert.ok(row("Shop").querySelector("button[title='Workspace options']"))

	// a folder picked for a new one becomes a workspace at once, on top, with a chat in it
	button("New workspace").click()
	await settle()
	assert.deepEqual(done, [["new chat", "/w/new"]])
	assert.deepEqual(labels().slice(2, 4), ["new", "empty"])

	// a manual order starts from the order on screen
	const shown = labels()
	button("Group and sort").click()
	await nextTick()
	;[...el.querySelectorAll("[role=menuitem]")].find((item) => item.textContent === "Manual").click()
	await nextTick()
	assert.equal(flow.state.prefs.sidebarOrder, "manual")
	assert.deepEqual(labels(), shown)

	// each dialog keeps the workspace it was opened for
	layout.phone = layout.narrow = true
	t.after(() => (layout.phone = layout.narrow = false))
	await nextTick()
	const shop = row("Shop") // held: its open menu joins its text
	shop.dispatchEvent(new window.PointerEvent("pointerdown", { pointerType: "touch", bubbles: true }))
	t.mock.timers.tick(500)
	await nextTick()
	const items = [...shop.querySelectorAll("[role=menuitem]")]
	assert.deepEqual(items.map((item) => item.textContent), ["New chat", "Rename", "Delete"])
	items[1].click()
	items[2].click()
	assert.equal(asked[0].fields[0].defaultValue, "Shop")
	assert.ok(asked[1].message.includes("Shop") && asked[1].message.includes("Ungrouped"))
	asked[0].onConfirm({ values: { name: " Store " } })
	asked[1].actions.at(-1).onClick()
	assert.deepEqual(done.slice(1), [["rename", "/w/shop", "Store"], ["delete", "/w/shop"]])
})

test("the model list says it is loading, not that no provider is connected, then names each provider's models under it", async (t) => {
	const flow = { state: reactive({ models: [], modelsLoading: true, conversation: {}, prefs: {} }) }
	const { el } = mount(t, ModelPalette, {}, flow)
	assert.ok(el.textContent.includes("Loading"))
	assert.ok(!el.textContent.includes("No models yet"))
	flow.state.modelsLoading = false
	await nextTick()
	assert.ok(!el.textContent.includes("Loading"))
	assert.ok(el.textContent.includes("No models yet"))

	// a provider's own name, else the id spelled out; the current one ticked
	flow.state.models = [
		{ name: "codex/gpt-6-sol", provider: "codex" },
		{ name: "openrouter/anthropic/claude-opus-4.5", provider: "openrouter", display_name: "Anthropic: Claude Opus 4.5" },
		{ name: "openrouter/deepseek/deepseek-v4-flash", provider: "openrouter", display_name: "DeepSeek: DeepSeek V4 Flash" },
	]
	flow.state.prefs.lastModel = "openrouter/deepseek/deepseek-v4-flash"
	await nextTick()
	const lines = (root) => [...root.querySelectorAll(".flow-palette-list > *")].map((node) => node.textContent.trim())
	assert.deepEqual(lines(el), ["codex", "GPT-6 Sol", "openrouter", "Anthropic: Claude Opus 4.5", "DeepSeek: DeepSeek V4 Flash"])
	assert.equal(el.querySelector("[aria-current=true]").textContent.trim(), "DeepSeek: DeepSeek V4 Flash")

	// hung from the model button it searches with a field of its own, by each word of a name or id
	t.mock.timers.enable({ apis: ["setTimeout"] })
	const dropdown = mount(t, ModelPalette, { dropdown: true }, flow)
	const field = dropdown.el.querySelector("input")
	assert.equal(document.activeElement, field)
	for (const [typed, shown] of [
		["opus 4.5", ["openrouter", "Anthropic: Claude Opus 4.5"]],
		["gpt-6", ["codex", "GPT-6 Sol"]],
		["zzz", ["No matching models"]],
		["acme/x-1", ['Use "acme/x-1"']],
	]) {
		field.value = typed
		field.dispatchEvent(new window.Event("input"))
		await nextTick() // the search's watcher sets its timer
		t.mock.timers.tick(150)
		await nextTick()
		assert.deepEqual(lines(dropdown.el), shown, typed)
	}
})

test("the file picker says it is loading until its first listing arrives, and opens a folder its search finds", async (t) => {
	let answer
	const flow = {
		explorerCwd: () => "/w",
		listFiles: () => new Promise((resolve) => (answer = resolve)),
	}
	const { el } = mount(t, FileMentionPalette, {}, flow)
	assert.ok(el.textContent.includes("Loading"))
	answer({ path: "/w", entries: [] })
	await settle()
	assert.ok(!el.textContent.includes("Loading"))
	assert.ok(el.textContent.includes("No files here"))

	// the composer drops the "@"'s query when the list opens a folder
	t.mock.timers.enable({ apis: ["setTimeout"] })
	const draft = reactive({ query: "chat" })
	const listed = []
	const finder = {
		explorerCwd: () => "/w",
		searchFiles: async () => ({ path: "/w", matches: ["src/chat/", "src/chat/chat.js"], truncated: false }),
		listFiles: async (path) => {
			listed.push(path)
			return { path: `/w/${path}`, entries: [{ name: "send.js", type: "file" }] }
		},
	}
	const host = { render: () => h(FileMentionPalette, { query: draft.query, onBrowse: () => (draft.query = "") }) }
	const picker = mount(t, host, {}, finder)
	await settle()
	const rows = () =>
		[...picker.el.querySelectorAll("[data-palette-item]")].map((row) => [
			[...row.querySelector("[aria-hidden]").classList].find((name) => name.startsWith("lucide-")),
			row.textContent.trim(),
		])
	assert.deepEqual(rows(), [["lucide-folder", "src/chat"], ["lucide-file-text", "src/chat/chat.js"]])
	picker.el.querySelector("[data-palette-item]").click()
	await nextTick()
	assert.equal(draft.query, "")
	t.mock.timers.tick(150)
	await settle()
	assert.deepEqual(listed, ["src/chat"])
	assert.deepEqual(rows(), [["lucide-corner-left-up", ".."], ["lucide-file-text", "send.js"]])
	assert.ok(picker.el.textContent.includes("src/chat")) // its title
})

test("the files panel says it is loading until its tree, change list or search results arrive", async (t) => {
	t.mock.timers.enable({ apis: ["setTimeout"] })
	let list, changes
	const flow = {
		state: reactive({ workspace: { tabs: [], active: null }, prefs: {} }),
		explorerCwd: () => "/w",
		listFiles: () => new Promise((resolve) => (list = resolve)),
		gitChanges: () => new Promise((resolve) => (changes = resolve)),
		searchFiles: () => new Promise(() => {}),
	}
	const tree = mount(t, FilesBar, { open: true, mode: "files" }, flow)
	assert.ok(tree.el.textContent.includes("Loading"))
	list({ path: "/w", entries: [] })
	await settle()
	assert.ok(!tree.el.textContent.includes("Loading"))
	assert.ok(tree.el.textContent.includes("Empty folder"))
	// a search in flight shows the spinner with its own word
	await typeSearch(t, tree.el, "app")
	assert.ok(tree.el.textContent.includes("Searching…"))
	assert.ok(tree.el.querySelector("[data-stub=Spinner]"))

	const diff = mount(t, FilesBar, { open: true, mode: "diff" }, flow)
	assert.ok(diff.el.textContent.includes("Loading"))
	changes({ root: "/w", files: [] })
	await settle()
	assert.ok(!diff.el.textContent.includes("Loading"))
	assert.ok(diff.el.textContent.includes("No uncommitted changes"))

	// no folder to list, or a failed call: nothing keeps spinning
	const none = { ...flow, listFiles: async () => null, gitChanges: async () => null }
	const bare = mount(t, FilesBar, { open: true, mode: "files" }, none)
	const bareDiff = mount(t, FilesBar, { open: true, mode: "diff" }, none)
	await settle()
	assert.ok(!bare.el.textContent.includes("Loading"))
	assert.ok(!bareDiff.el.textContent.includes("Loading"))
})

test("the providers list says it is loading, and a sign-in check still in flight never lands on the provider opened next", async (t) => {
	t.mock.timers.enable({ apis: ["setInterval"] })
	t.mock.method(window, "open", () => null)
	let list
	const listed = new Promise((resolve) => (list = resolve))
	let answer
	const oauth = (id, name) => ({ id, name, auth_methods: ["oauth"], configured: false })
	const flow = {
		client: {
			providers: () => listed,
			oauthStart: async () => ({ authorize_url: "https://sign.in", status: "pending" }),
			oauthStatus: () => new Promise((resolve) => (answer = resolve)),
		},
	}
	const { el } = mount(t, ProvidersDialog, {}, flow)
	assert.ok(el.textContent.includes("Loading"))
	list({ providers: [oauth("alpha", "Alpha"), oauth("beta", "Beta")] })
	await settle()
	assert.ok(!el.textContent.includes("Loading"))
	const button = (label) => [...el.querySelectorAll("button")].find((b) => b.textContent.trim() === label)
	button("Alpha").click()
	await nextTick()
	button("Sign in").click()
	await settle()
	assert.ok(el.textContent.includes("Waiting for sign-in"))
	t.mock.timers.tick(1500) // the poll asks about Alpha

	el.querySelector("[data-stub='PalettePanel']").dispatchEvent(new window.Event("back"))
	await nextTick()
	button("Beta").click()
	await nextTick()
	answer({ status: "pending" })
	await settle()
	assert.ok(button("Sign in"))
	assert.ok(!el.textContent.includes("Waiting for sign-in"))
})

test("a custom endpoint is saved with the API its server speaks and opens again with it, and a new one starts on chat completions", async (t) => {
	const box = { id: "custom-box", name: "Box", custom: true, configured: true, source: "http://box/v1", models: ["box/m"], api: "gemini" }
	const saved = []
	const flow = {
		client: {
			providers: async () => ({ providers: [box] }),
			updateCustomProvider: async (id, payload) => (saved.push(payload), { provider: box }),
			saveCustomProvider: async (payload) => {
				saved.push(payload)
				return { provider: { ...box, id: "custom-studio", name: payload.name, source: payload.base_url, models: payload.models, api: payload.api } }
			},
		},
		notify() {},
		refreshModels() {},
	}
	const { el } = mount(t, ProvidersDialog, {}, flow)
	await settle()
	const row = (text) => [...el.querySelectorAll("button")].find((b) => b.textContent.includes(text))
	const type = (field, value) => {
		field.value = value
		field.dispatchEvent(new window.Event("input"))
	}
	const submit = async () => {
		el.querySelector("form").dispatchEvent(new window.Event("submit"))
		await settle()
	}

	row("Box").click()
	await nextTick()
	await submit()
	assert.equal(saved.pop().api, "gemini")

	el.querySelector("[data-stub='PalettePanel']").dispatchEvent(new window.Event("back"))
	await nextTick()
	row("Add custom endpoint").click()
	await nextTick()
	type(el.querySelector("input"), "Studio")
	type(el.querySelector("textarea"), "studio/qwen3")
	await nextTick()
	await submit()
	assert.equal(saved.pop().api, "chat_completions")

	// the saved one stays open, and another API can be picked for it
	const api = el.querySelector("select")
	api.value = "anthropic_messages"
	api.dispatchEvent(new window.Event("change"))
	await nextTick()
	await submit()
	assert.deepEqual(saved.pop(), {
		name: "Studio",
		api: "anthropic_messages",
		base_url: "http://localhost:11434/v1",
		models: ["studio/qwen3"],
		api_key: null,
	})
})

test("the skills settings say they are loading until the folders are read, and a new skill can't take a name already in its folder, listed or not", async (t) => {
	let list
	const listed = new Promise((resolve) => (list = resolve))
	const writes = []
	const flow = {
		state: reactive({ settingsOpen: true, sessionId: null, session: null, sessions: [], prefs: {} }),
		client: {
			skillFiles: () => listed,
			async readSkill(path) {
				// "triage" was made after the list loaded (another tab, the agent), so it isn't listed
				if (path === "/g/triage/SKILL.md") return { path, content: "---\nname: triage\n---\n" }
				throw new FlowAPIError(404, "file not found")
			},
			async writeSkill(path) {
				writes.push(path)
				return { path }
			},
		},
		notify() {},
	}
	const { el } = mount(t, SettingsSkills, {}, flow)
	assert.ok(el.textContent.includes("Loading"))
	assert.ok(!el.textContent.includes("No global skills yet"))
	list({
		skills: [{ scope: "global", path: "/g/review/SKILL.md", name: "review", description: "Review", error: null }],
		roots: { global: "/g" },
	})
	await settle()
	assert.ok(!el.textContent.includes("Loading"))
	const button = (label) => [...el.querySelectorAll("button")].find((b) => b.textContent === label)
	const saveAs = async (name) => {
		const input = el.querySelector("input")
		input.value = name
		input.dispatchEvent(new window.Event("input"))
		await nextTick()
		button("Save").click()
		await settle()
	}
	button("New skill").click()
	await nextTick()
	await saveAs("review")
	assert.ok(el.textContent.includes("A global skill named “review” already exists."))
	await saveAs("triage")
	assert.ok(el.textContent.includes("A global skill named “triage” already exists."))
	assert.deepEqual(writes, [])
	await saveAs("fresh")
	assert.deepEqual(writes, ["/g/fresh/SKILL.md"])
})

test("the header says nothing in a new chat until its first message goes out, nor while a chat loads, and its menu or a double click on the title renames the open chat in place, and its menu deletes it, under the host's own items", async (t) => {
	const asked = []
	dialog.prompt = dialog.confirm = (options) => asked.push(options)
	t.after(() => {
		delete dialog.prompt
		delete dialog.confirm
	})
	const done = []
	const flow = {
		state: reactive({
			loading: false, sessionId: null, session: null, sessions: [], conversation: initialConversation(), prefs: {}, workspace: {},
		}),
		renameSession: (sid, title) => done.push(["rename", sid, title]),
		deleteSession: (sid) => done.push(["delete", sid]),
		folderName: (path) => ({ "/w/expenses": "Expenses app" })[path],
	}
	const { el } = mount(t, ChatHeader, {}, flow)
	const line = () => !el.querySelector("header").classList.contains("border-transparent")
	assert.ok(el.querySelector("button[title='Open panel']"))
	assert.ok(!el.textContent.includes("New chat"))
	assert.equal(line(), false)
	assert.equal(el.querySelector("button[title='Chat options']"), null, "a new chat has nothing to act on")
	// its first message names it and draws the line
	flow.state.conversation.sending = [{ key: "sending:1", entry: { type: "user_message", content: [{ type: "text", text: "count the todos" }], ts: 10 } }]
	await nextTick()
	assert.ok(el.textContent.includes("count the todos"))
	assert.equal(line(), true)
	// its folder before the title, or the host's own crumb in its place
	flow.state.prefs.cwd = "/w/expenses"
	await nextTick()
	assert.equal(el.querySelector("header div[title]").title, "/w/expenses / count the todos")
	assert.ok(el.textContent.includes("Expenses app")) // by its workspace's name
	const named = mount(t, ChatHeader, { crumb: { icon: "bot", label: "Reviewer" } }, flow).el
	assert.equal(named.querySelector("header div[title]").title, "Reviewer / count the todos")
	assert.ok(!named.textContent.includes("expenses"))
	flow.state.conversation.sending = []

	// a chat opened from its link: no title to seed until it arrives
	flow.state.sessionId = "s1"
	flow.state.loading = true
	await nextTick()
	assert.ok(!el.textContent.includes("New chat"))
	assert.equal(line(), true)
	flow.state.session = { title: "Quarterly report" }
	flow.state.loading = false
	await nextTick()
	assert.ok(el.textContent.includes("Quarterly report"))
	// one started through a link to its workspace's folder goes by the workspace's name
	flow.state.session.config = { cwd: "/w/expenses-link" }
	flow.state.sessions = [{ session_id: "s1", workspace: "/w/expenses" }]
	await nextTick()
	assert.ok(el.textContent.includes("Expenses app"))

	const host = mount(t, ChatHeader, { actions: [{ label: "Share" }] }, flow)
	const menu = () => host.el.querySelector("button[title='Chat options']")
	const items = () => [...host.el.querySelectorAll("[role=menuitem]")]
	menu().click()
	await nextTick()
	assert.deepEqual(items().map((item) => item.textContent), ["Share", "Rename", "Delete"])
	// Rename turns the title into a field: Enter saves the trimmed name
	items()[1].click()
	for (let i = 0; i < 2; i++) await new Promise((resolve) => setTimeout(resolve))
	await nextTick()
	const field = () => host.el.querySelector("input[aria-label='Chat name']")
	assert.equal(field().value, "Quarterly report")
	field().value = " Q3 report "
	field().dispatchEvent(new window.Event("input"))
	field().dispatchEvent(new window.KeyboardEvent("keydown", { key: "Enter", bubbles: true }))
	await nextTick()
	assert.equal(field(), null)
	// so does a double click on the title; Escape keeps the old name
	const titleText = () => [...host.el.querySelectorAll("header span")].find((span) => span.textContent === "Quarterly report")
	titleText().dispatchEvent(new window.MouseEvent("dblclick", { bubbles: true }))
	await nextTick()
	field().dispatchEvent(new window.KeyboardEvent("keydown", { key: "Escape", bubbles: true }))
	await nextTick()
	assert.equal(field(), null)
	// another chat opening ends the edit
	titleText().dispatchEvent(new window.MouseEvent("dblclick", { bubbles: true }))
	await nextTick()
	assert.ok(field())
	// Delete asks once the menu has handed the focus back
	items()[2].click()
	for (let i = 0; i < 2; i++) await new Promise((resolve) => setTimeout(resolve))
	assert.ok(asked[0].message.includes("Quarterly report"))
	// another chat opening meanwhile: the dialog still acts on the chat it was opened for
	flow.state.sessionId = "s2"
	flow.state.session = { title: "Notes" }
	await nextTick()
	assert.equal(field(), null)
	asked[0].actions.at(-1).onClick()
	assert.deepEqual(done, [["rename", "s1", "Q3 report"], ["delete", "s1"]])

	// a chat the user may only view has no Rename or Delete: its menu holds the host's items alone
	flow.state.session = { title: "Their report", read_only: true }
	await nextTick()
	assert.deepEqual(items().map((item) => item.textContent), ["Share"])
})

test("a header with its sidebar hidden leads with its button alone, New chat floating out with the sidebar; with none at all, a clock lists the chats beside New chat, and a gear, not the chat's menu, leads to the host's pages and Settings", async (t) => {
	const done = []
	const flow = {
		state: reactive({
			loading: false, sessionId: null, session: null, conversation: initialConversation(), prefs: {}, workspace: {},
			sessions: [{ session_id: "s1", title: "Quarterly report" }, { session_id: "s2", title: "Expense claims" }],
			sessionsMore: false, sessionsLoading: false,
		}),
		sessionTitle: (session) => session.title,
		searchSessions: () => {},
		openSession: (sid) => done.push(sid),
		startNewChat: () => done.push("new"),
		setSettingsOpen: (open) => done.push(`settings:${open}`),
	}
	const buttons = (el) => [...el.querySelectorAll("header button[title]")].map((button) => button.title)
	const hidden = mount(t, ChatHeader, { sidebarOpen: false, workspace: false }, flow).el
	assert.deepEqual(buttons(hidden), ["Show sidebar"])

	const nav = [{ label: "Agents", onClick: () => done.push("agents") }]
	const { el } = mount(t, ChatHeader, { sidebarOpen: false, workspace: false, history: true, nav }, flow)
	assert.deepEqual(buttons(el), ["Recent chats", "Manage"])
	const items = () => [...el.querySelectorAll("[role=menuitem]")]
	el.querySelector("button[title=Manage]").click()
	await nextTick()
	assert.deepEqual(items().map((item) => item.textContent), ["Agents", "Settings"])
	items()[1].click()
	el.querySelector("button[title=Manage]").click()
	await nextTick()

	// the clock's list, put away, hands the keyboard back to the clock
	const clock = () => el.querySelector("button[title='Recent chats']")
	clock().click()
	await nextTick()
	clock().click()
	await nextTick()
	assert.equal(document.activeElement, clock())

	// the clock's list narrows as a search is typed, and a pick opens that chat and puts the list away
	clock().click()
	await nextTick()
	const rows = () => [...el.querySelectorAll("[data-palette-item]")].map((row) => row.textContent.trim())
	assert.deepEqual(rows(), ["Quarterly report", "Expense claims"])
	const field = el.querySelector("input[aria-label='Search chats']")
	field.value = "exp"
	field.dispatchEvent(new window.Event("input"))
	await nextTick()
	assert.deepEqual(rows(), ["Expense claims"])
	el.querySelector("[data-palette-item]").click()
	await nextTick()
	assert.deepEqual([rows(), done], [[], ["settings:true", "s2"]])

	// an open chat's menu ends a wide frame's header and sits by the title in a narrow one; it holds
	// its own items alone
	flow.state.sessionId = "s2"
	flow.state.session = { title: "Expense claims" }
	await nextTick()
	assert.deepEqual(buttons(hidden), ["Show sidebar", "Chat options"])
	assert.deepEqual(buttons(el), ["Recent chats", "New chat", "Manage", "Chat options"])
	layout.narrow = true
	t.after(() => (layout.narrow = false))
	await nextTick()
	assert.deepEqual(buttons(el), ["Chat options", "Recent chats", "New chat", "Manage"])
	layout.narrow = false
	await nextTick()
	el.querySelector("button[title='Chat options']").click()
	await nextTick()
	assert.deepEqual(items().map((item) => item.textContent), ["Rename", "Delete"])
})

test("the model button names the chat's own model and thinking level, never the last one picked while a chat loads", async (t) => {
	const conversation = reactive(initialConversation())
	const flow = {
		state: reactive({ loading: true, sessionId: "s1", conversation, models: [], prefs: { lastModel: "openai/gpt-old", lastEffort: "high" } }),
	}
	const { el } = mount(t, ModelButton, {}, flow)
	assert.ok(!el.textContent.includes("Old"))
	assert.ok(!el.textContent.includes("Choose Model"))
	conversation.model = "openai/gpt-6" // the chat's own, from the list or the loaded session
	flow.state.loading = false
	await nextTick()
	// its id spelled out, until the list gives its provider's own name
	assert.equal(el.querySelector("button").textContent.trim(), "GPT-6")
	flow.state.models = [{ name: "openai/gpt-6", provider: "openai", display_name: "OpenAI: GPT-6" }]
	await nextTick()
	assert.equal(el.querySelector("button").textContent.trim(), "OpenAI: GPT-6")
	// an open chat runs at its own thinking level (none: the provider's default); a new chat at the last one picked
	assert.ok(!el.textContent.includes("High"))
	flow.state.sessionId = null
	await nextTick()
	assert.ok(el.textContent.includes("High"))
})

test("the built-in commands keep the model button's thinking level; a host whose commands name no thinking gets no level, and the models alone from it", async (t) => {
	const flow = composerFlow()
	// a new chat, in a browser that picked a level before
	Object.assign(flow.state, { sessionId: null, conversation: { sending: [] }, prefs: { mode: "ask", lastModel: "openai/gpt-6", lastEffort: "high" } })
	const builtin = mount(t, Composer, { mentions: false }, flow).el.querySelector("button[title='openai/gpt-6 · thinking High']")
	builtin.click()
	await nextTick()
	assert.deepEqual([...builtin.parentElement.querySelectorAll("[data-palette-item]")].map((row) => row.textContent.trim()), ["Model", "Thinking"])

	const { el } = mount(t, Composer, { commands: ["model"], mentions: false }, flow)
	const button = el.querySelector("button[title='openai/gpt-6']")
	assert.equal(button.textContent.trim(), "GPT-6")
	// no menu of a row each: the models open in its place
	button.click()
	await nextTick()
	const picker = button.parentElement
	assert.ok(picker.querySelector("[data-stub=ModelPalette]"))
	assert.equal(picker.querySelector("[data-palette-item]"), null)
	picker.querySelector("[data-stub=ModelPalette]").dispatchEvent(new window.Event("close"))
	await nextTick()
	assert.equal(picker.querySelector("[data-stub=ModelPalette]"), null)
})

function composerFlow(over = {}) {
	return {
		options: { requireCwd: false, maxAttachments: 10, skillsEnabled: false },
		state: reactive({
			prefs: { mode: "ask" }, sessionId: "s1", session: null, models: [], codeRefs: [], quotes: [], queued: [],
			skills: [], conversation: { running: true }, draft: null,
		}),
		clearCodeRefs() {},
		clearQuotes() {},
		notify() {},
		folderName: (path) => path.split("/").pop(),
		...over,
	}
}

const keydown = (target, init) =>
	target.dispatchEvent(new window.KeyboardEvent("keydown", { bubbles: true, cancelable: true, ...init }))

// performance.now() by hand, which mock timers leave alone: returns what moves it on
const clock = (t) => {
	let now = 1000
	t.mock.method(performance, "now", () => now)
	return (ms) => (now += ms)
}

test("no key stops a running turn, only a press on Stop; a bare Escape is left to the host, one that closes a list is not; an IME's Enter and Escape stay with it", async (t) => {
	const pass = clock(t)
	let sends = 0
	let aborts = 0
	const flow = composerFlow({ send: async () => !!++sends, abort: () => aborts++ })
	const { el, vm } = mount(t, Composer, { commands: ["new"], mentions: false }, flow)
	vm.prefill("今日は")
	await nextTick()
	const box = el.querySelector("textarea")

	keydown(box, { key: "Enter", isComposing: true })
	keydown(box, { key: "Enter", keyCode: 229 }) // Safari's, after compositionend
	keydown(box, { key: "Escape", isComposing: true })
	await settle()
	assert.equal(sends, 0)
	assert.equal(aborts, 0)
	assert.equal(box.value, "今日は")
	// a phone's return key starts a new line; its send button sends
	layout.phone = true
	t.after(() => (layout.phone = false))
	assert.equal(keydown(box, { key: "Enter" }), true)
	await settle()
	assert.equal(sends, 0)
	layout.phone = false
	keydown(box, { key: "Enter" })
	await settle()
	assert.equal(sends, 1)

	let heard = 0
	const host = (event) => event.key === "Escape" && heard++
	window.addEventListener("keydown", host)
	t.after(() => window.removeEventListener("keydown", host))

	// the open list is the top layer: Escape closes it and keeps what was typed
	vm.prefill("/")
	await nextTick()
	assert.ok(el.querySelector("[data-palette-item]"))
	keydown(box, { key: "Escape" })
	await nextTick()
	assert.ok(!el.querySelector("[data-palette-item]"))
	assert.equal(box.value, "/")
	assert.equal(heard, 0)

	// with nothing open, in the box and on the page
	for (const target of [box, document.body])
		for (const repeat of [false, true]) keydown(target, { key: "Escape", repeat })
	assert.equal(aborts, 0)
	assert.equal(heard, 4)

	vm.prefill("")
	await nextTick()
	pass(500)
	el.querySelector("button[aria-label='Stop']").click()
	assert.equal(aborts, 1)
})

const sendButton = (el) => {
	const found = el.querySelectorAll("button:is([aria-label=Send], [aria-label=Stop], [aria-label=Queue])")
	assert.equal(found.length, 1)
	return found[0]
}
const shown = (el) => {
	const button = sendButton(el)
	const icon = button.querySelector("span").className.match(/lucide-[\w-]+/)?.[0]
	return [button.getAttribute("aria-label"), icon ?? "square", !button.disabled]
}

test("one button: Send when nothing runs, Stop while a turn runs with nothing to send, Queue with words, a quote or a code reference", async (t) => {
	const pass = clock(t)
	const sends = []
	let aborts = 0
	const flow = composerFlow({ send: async (text, attachments, mode) => sends.push([text, mode]) > 0, abort: () => aborts++ })
	flow.state.conversation.running = false
	const { el, vm } = mount(t, Composer, { commands: [], mentions: false }, flow)
	const box = el.querySelector("textarea")
	const type = async (text) => {
		vm.prefill(text)
		await nextTick()
	}
	const enter = async (text, keys = {}) => {
		await type(text)
		keydown(box, { key: "Enter", ...keys })
		await settle()
	}

	assert.deepEqual(shown(el), ["Send", "lucide-arrow-up", false])
	await type("zero")
	assert.deepEqual(shown(el), ["Send", "lucide-arrow-up", true])

	flow.state.conversation.running = true
	await type("")
	assert.deepEqual(shown(el), ["Stop", "square", true])
	for (const [part, value] of [["quotes", "as quoted"], ["codeRefs", { rel: "a.py", path: "a.py", start: 1, end: 2 }]]) {
		flow.state[part] = [value]
		await nextTick()
		assert.deepEqual(shown(el), ["Queue", "lucide-list-plus", true])
		flow.state[part] = []
		await nextTick()
	}

	await type("one")
	assert.deepEqual(shown(el), ["Queue", "lucide-list-plus", true])
	sendButton(el).click()
	await settle()
	await enter("two")
	await enter("three", { metaKey: true })
	await enter("four", { ctrlKey: true })
	await type("five")
	assert.equal(keydown(box, { key: "Enter", shiftKey: true }), true) // a new line
	assert.deepEqual(sends.splice(0), [["one", "queue"], ["two", "queue"], ["three", "steer"], ["four", "steer"]])

	// a compaction takes no steering
	flow.state.conversation.compacting = true
	await enter("six", { ctrlKey: true })
	assert.deepEqual(sends.splice(0), [["six", "queue"]])
	assert.equal(aborts, 0)

	// Stop stops, and sends nothing
	pass(500)
	sendButton(el).click()
	assert.equal(aborts, 1)
	assert.deepEqual(sends, [])
})

test("the button a send turns into Stop does not stop at once, so a double click stops nothing", async (t) => {
	const pass = clock(t)
	let aborts = 0
	const flow = composerFlow({ send: async () => true, abort: () => aborts++ })
	const { el, vm } = mount(t, Composer, { commands: [], mentions: false }, flow)
	const press = async () => {
		sendButton(el).click()
		await settle()
	}
	const type = async (text) => {
		vm.prefill(text)
		await nextTick()
	}
	const stopsAfter = async (ms) => {
		pass(ms)
		const before = aborts
		await press()
		return aborts > before
	}
	pass(1000)

	// sent by press, into a turn that runs; a press that is ignored starts the moment again
	await type("one")
	await press()
	assert.deepEqual(shown(el), ["Stop", "square", true])
	assert.equal(await stopsAfter(0), false)
	assert.equal(await stopsAfter(499), false)
	assert.equal(await stopsAfter(499), false)
	assert.equal(await stopsAfter(500), true)

	// sent by key: no click came before this one, so it is meant
	await type("two")
	keydown(el.querySelector("textarea"), { key: "Enter" })
	await settle()
	assert.equal(await stopsAfter(0), true)

	// the send that starts a turn, whose Stop comes only when the run does: the second click of a double click is held off, a later press is meant
	for (const [wait, stops] of [[200, false], [2000, true]]) {
		flow.state.conversation.running = false
		await type("three")
		await press()
		pass(wait)
		flow.state.conversation.running = true
		await nextTick()
		assert.equal(await stopsAfter(0), stops)
	}
	assert.equal(aborts, 3)
})

test("Stop stops at once when the turn began without a click, or the draft is cleared", async (t) => {
	const pass = clock(t)
	let aborts = 0
	const flow = composerFlow({ abort: () => aborts++ })
	flow.state.conversation.running = false
	const { el, vm } = mount(t, Composer, { commands: [], mentions: false }, flow)
	pass(1000)
	flow.state.conversation.running = true
	await nextTick()
	sendButton(el).click()
	await settle()
	assert.equal(aborts, 1)

	vm.prefill("words")
	await nextTick()
	assert.equal(sendButton(el).getAttribute("aria-label"), "Queue")
	vm.prefill("")
	await nextTick()
	assert.deepEqual(shown(el), ["Stop", "square", true])
	sendButton(el).click()
	await settle()
	assert.equal(aborts, 2)
})

test("Stop shows from the send on, before a turn runs, where the host keeps the queue", async (t) => {
	for (const [queue, label] of [[{}, "Stop"], [undefined, "Send"]]) {
		const flow = composerFlow({ options: { requireCwd: false, maxAttachments: 10, skillsEnabled: false, queue } })
		Object.assign(flow.state.conversation, { running: false, sending: [{ key: 1, text: "hi" }] })
		const { el } = mount(t, Composer, { commands: [], mentions: false }, flow)
		assert.equal(sendButton(el).getAttribute("aria-label"), label)
		flow.state.conversation.sending = [{ key: 1, text: "hi", waits: true }]
		await nextTick()
		assert.equal(sendButton(el).getAttribute("aria-label"), "Send") // it waits: nothing is on its way
	}
})

test("a Stop that hands the words back does not send them again at once, so a double click sends nothing", async (t) => {
	const pass = clock(t)
	const sends = []
	let handBack
	const flow = composerFlow({
		send: async (text) => sends.push(text) > 0,
		abort: () => handBack(),
		setDraft: (draft) => (flow.state.draft = draft),
	})
	const { el } = mount(t, Composer, { commands: [], mentions: false }, flow)
	const press = async (ms = 0) => {
		pass(ms)
		sendButton(el).click()
		await settle()
	}
	const stop = async (back) => {
		flow.state.draft = null
		flow.state.conversation.running = true
		await settle()
		assert.equal(sendButton(el).getAttribute("aria-label"), "Stop")
		handBack = back
		await press(500)
	}
	const refill = () => (flow.state.draft = { text: "again" })

	// the turn has ended by the time the words are back
	await stop(() => ((flow.state.conversation.running = false), refill()))
	assert.deepEqual(shown(el), ["Send", "lucide-arrow-up", true])
	await press(100)
	await press(499)
	await press(499)
	assert.deepEqual(sends, [])
	await press(500)
	assert.deepEqual(sends.splice(0), ["again"])

	// they come before it has, so the button is Queue
	await stop(refill)
	assert.deepEqual(shown(el), ["Queue", "lucide-list-plus", true])
	await press(100)
	assert.deepEqual(sends, [])
	await press(500)
	assert.deepEqual(sends.splice(0), ["again"])

	// the turn ends first and the words come well after the press
	let answer
	await stop(() => ((flow.state.conversation.running = false), new Promise((resolve) => (answer = resolve))))
	pass(2000)
	refill()
	answer()
	await settle()
	await press()
	assert.deepEqual(sends, [])
})

test("a Stop that handed nothing back holds nothing off once it is over", async (t) => {
	const pass = clock(t)
	const sends = []
	const flow = composerFlow({
		send: async (text) => sends.push(text) > 0,
		abort: async () => (flow.state.conversation.running = false),
	})
	const { el, vm } = mount(t, Composer, { commands: [], mentions: false }, flow)
	pass(500)
	sendButton(el).click()
	await settle()
	pass(10000)
	vm.prefill("typed later")
	await nextTick()
	pass(100)
	sendButton(el).click()
	await settle()
	assert.deepEqual(sends, ["typed later"])
})

test("a send with no turn running says no mode, by key or by press", async (t) => {
	const sends = []
	const flow = composerFlow({ send: async (text, attachments, mode) => sends.push([text, mode]) > 0 })
	// the first message is still on its way
	flow.state.conversation = { running: false, sending: [{ key: "sending:1" }] }
	const { el, vm } = mount(t, Composer, { commands: [], mentions: false }, flow)
	const type = async (text) => {
		vm.prefill(text)
		await nextTick()
	}
	for (const [text, keys] of [["one", {}], ["two", { ctrlKey: true }], ["three", { metaKey: true }]]) {
		await type(text)
		keydown(el.querySelector("textarea"), { key: "Enter", ...keys })
		await settle()
	}
	await type("four")
	sendButton(el).click()
	await settle()
	assert.deepEqual(sends, ["one", "two", "three", "four"].map((text) => [text, undefined]))
})

test("a command sent with the button leaves the focus in the box, and a held key never presses the button", async (t) => {
	let started = 0
	const flow = composerFlow({ startNewChat: () => started++ })
	const { el, vm } = mount(t, Composer, { commands: ["new"], mentions: false }, flow)
	const box = el.querySelector("textarea")
	vm.prefill("/new")
	await settle()
	sendButton(el).focus()
	assert.equal(document.activeElement, sendButton(el))
	sendButton(el).click()
	await settle()
	assert.equal(started, 1)
	assert.equal(sendButton(el).getAttribute("aria-label"), "Stop")
	assert.equal(document.activeElement, box)

	// a held key's repeats are cancelled before they click; the first press of it is not
	assert.equal(keydown(sendButton(el), { key: "Enter", repeat: true }), false)
	assert.equal(keydown(sendButton(el), { key: "Enter" }), true)
})

test("a key still held sends nothing from the box, where words a Stop hands back take the cursor", async (t) => {
	const sends = []
	const flow = composerFlow({ send: async (text) => sends.push(text) > 0 })
	const { el, vm } = mount(t, Composer, { commands: [], mentions: false }, flow)
	const box = el.querySelector("textarea")
	vm.prefill("again")
	await nextTick()
	assert.equal(keydown(box, { key: "Enter", repeat: true }), false) // no new line either
	await settle()
	assert.deepEqual(sends, [])
	keydown(box, { key: "Enter" })
	await settle()
	assert.deepEqual(sends, ["again"])
})

test("Stop still stops after the computer's clock is set back", async (t) => {
	const pass = clock(t)
	t.mock.timers.enable({ apis: ["Date"], now: 10_000_000 })
	let aborts = 0
	const flow = composerFlow({ abort: () => aborts++ })
	const { el } = mount(t, Composer, { commands: [], mentions: false }, flow)
	t.mock.timers.setTime(0)
	pass(500)
	sendButton(el).click()
	assert.equal(aborts, 1)
})

const stopLine = (el) => el.querySelector("[data-stop-line]")

test("while the button is not Stop a line over the box says Working with a Stop, which keeps what is typed", async (t) => {
	const pass = clock(t)
	const sends = []
	let aborts = 0
	let handBack = () => {}
	const flow = composerFlow({
		send: async (text) => sends.push(text) > 0,
		abort: () => (aborts++, handBack()),
		setDraft: (draft) => (flow.state.draft = draft),
		addQuote: (quote) => flow.state.quotes.push(quote),
	})
	const { el, vm } = mount(t, Composer, { commands: [], mentions: false }, flow)
	const box = el.querySelector("textarea")
	const type = async (text) => {
		vm.prefill(text)
		await nextTick()
	}
	const stops = () => [...el.querySelectorAll("button")].filter((b) => b.textContent.trim() === "Stop" || b.getAttribute("aria-label") === "Stop")

	// one Stop at any time: the button's with the box empty, else the line's
	assert.equal(stopLine(el), null)
	assert.equal(stops().length, 1)
	await type("typed meanwhile")
	assert.deepEqual([...stopLine(el).closest("div").children].map((part) => part.textContent.trim()), ["Working", "Stop"])
	assert.equal(stops().length, 1)
	flow.state.quotes = ["as quoted"]
	await type("")
	assert.ok(stopLine(el))
	flow.state.quotes = []
	flow.state.conversation.running = false
	await type("typed meanwhile")
	assert.equal(stopLine(el), null)
	flow.state.conversation.running = true
	await nextTick()
	pass(500)

	// the words stay, after the ones the Stop hands back, and nothing is sent: not by a second press either
	handBack = () => {
		flow.state.conversation.running = false
		flow.state.draft = { text: "the stopped one", attachments: [{ id: "f1", name: "a.pdf", kind: "file" }], keep: true }
	}
	const mousedown = new window.MouseEvent("mousedown", { bubbles: true, cancelable: true })
	assert.equal(stopLine(el).dispatchEvent(mousedown), false) // the box keeps the focus
	stopLine(el).click()
	await settle()
	assert.equal(aborts, 1)
	assert.equal(box.value, "the stopped one\n\ntyped meanwhile")
	assert.ok(el.textContent.includes("a.pdf"))
	assert.equal(stopLine(el), null)
	pass(100)
	sendButton(el).click()
	await settle()
	assert.deepEqual(sends, [])
	pass(500)
	sendButton(el).click()
	await settle()
	assert.deepEqual(sends, ["the stopped one\n\ntyped meanwhile"])
})

test("the line's Stop holds off the button and a second press of itself, also before the turn has ended", async (t) => {
	const pass = clock(t)
	const sends = []
	let aborts = 0
	const flow = composerFlow({ send: async (text) => sends.push(text) > 0, abort: () => aborts++ })
	const { el, vm } = mount(t, Composer, { commands: [], mentions: false }, flow)
	vm.prefill("typed")
	await nextTick()
	pass(500)
	stopLine(el).click()
	pass(100)
	stopLine(el).click()
	sendButton(el).click()
	await settle()
	assert.equal(aborts, 1)
	assert.deepEqual(sends, [])
	// a held key does not press it again
	assert.equal(keydown(stopLine(el), { key: "Enter", repeat: true }), false)
})

test("Steering rows stand first, a queued one keeps to a line, and rows that move under the pointer wait", async (t) => {
	const pass = clock(t)
	const calls = []
	const flow = composerFlow({
		sendQueued: (item) => (calls.push(["steer", item.key]), (item.steering = true)),
		removeQueued: (item) => calls.push(["remove", item.key]),
		abort: () => (flow.state.conversation.running = false),
	})
	flow.state.queued = [
		{ key: "q1", label: "A short one" },
		{ key: "q2", label: "Two\nlines" },
		{ key: "q3", label: "Much too long for its row" },
		{ key: "s1", label: "Going in", steering: true },
	].map((item) => ({ ...item, message: item.label }))
	const { el, vm } = mount(t, Composer, { commands: [], mentions: false }, flow)
	const rows = () => [...el.querySelectorAll("button[title='Take it back']")].map((x) => x.parentElement)
	const order = () => rows().map((row) => row.children[1].textContent.trim())
	const words = (label) => [...el.querySelectorAll("button[title]")].find((b) => b.title === label)

	const lines = [...rows()[0].parentElement.children]
	assert.deepEqual(lines.map((row) => row.firstElementChild.textContent.trim()), ["Steering", "Queued", "Queued", "Queued"])
	assert.equal(lines[0].children[1].textContent.trim(), "Going in")
	assert.deepEqual(order(), ["A short one", "Two\nlines", "Much too long for its row"])
	for (const { label } of flow.state.queued) assert.ok(words(label).classList.contains("truncate"), label)
	// a Steering row's cut words open on a press and close on the next: they are not to be changed
	Object.defineProperty(words("Going in"), "scrollWidth", { value: 300 })
	Object.defineProperty(words("Going in"), "clientWidth", { value: 100 })
	for (const cut of [false, true]) {
		words("Going in").click()
		await nextTick()
		assert.equal(words("Going in").classList.contains("truncate"), cut)
		assert.equal(el.querySelector("textarea[aria-label='Change the queued message']"), null)
	}

	// cut words open on a press, and the next one changes them
	Object.defineProperty(words("Much too long for its row"), "scrollWidth", { value: 300 })
	Object.defineProperty(words("Much too long for its row"), "clientWidth", { value: 100 })
	for (const label of ["Much too long for its row", "Two\nlines"]) {
		words(label).click()
		await nextTick()
		assert.ok(words(label).classList.contains("whitespace-pre-wrap"), label)
		assert.equal(el.querySelector("textarea[aria-label='Change the queued message']"), null)
	}
	words("Two\nlines").click()
	await nextTick()
	assert.equal(el.querySelector("textarea[aria-label='Change the queued message']").value, "Two\nlines")
	keydown(el.querySelector("textarea[aria-label='Change the queued message']"), { key: "Escape" })
	await nextTick()
	// words that fit are changed at the first press
	words("A short one").click()
	await nextTick()
	assert.equal(el.querySelector("textarea[aria-label='Change the queued message']").value, "A short one")
	keydown(el.querySelector("textarea[aria-label='Change the queued message']"), { key: "Escape" })
	await nextTick()

	// a Steer moves its row to the top, so another row lands under the pointer
	const steer = (row) => [...row.querySelectorAll("button")].find((b) => b.textContent.trim() === "Steer")
	steer(rows()[2]).click()
	await nextTick()
	pass(100)
	steer(rows()[1]).click()
	rows()[1].querySelector("[title='Take it back']").click()
	assert.deepEqual(calls.splice(0), [["steer", "q3"]])
	pass(500)

	// so do the rows that take the place of the line, once its Stop is pressed
	vm.prefill("typed")
	await nextTick()
	pass(500)
	stopLine(el).click()
	await settle()
	flow.state.conversation.running = false
	await nextTick()
	pass(100)
	rows().at(-1).querySelector("[title='Take it back']").click()
	assert.deepEqual(calls, [])
	pass(500)
	rows().at(-1).querySelector("[title='Take it back']").click()
	assert.deepEqual(calls, [["remove", "q2"]])
})

test("what comes into another's place as a turn starts or ends by itself takes no press for a moment", async (t) => {
	const pass = clock(t)
	let aborts = 0
	const removed = []
	const flow = composerFlow({ abort: () => aborts++, removeQueued: (item) => removed.push(item.key) })
	flow.state.conversation.running = false
	flow.state.queued = [{ key: "q1", label: "Then this", message: "Then this" }]
	const { el, vm } = mount(t, Composer, { commands: [], mentions: false }, flow)
	vm.prefill("typed")
	await nextTick()
	const takeBack = () => el.querySelector("button[title='Take it back']").click()

	// the line comes up where the row's buttons were
	flow.state.conversation.running = true
	await nextTick()
	pass(100)
	stopLine(el).click()
	takeBack()
	assert.equal(aborts, 0)
	assert.deepEqual(removed, [])
	pass(500)
	stopLine(el).click()
	assert.equal(aborts, 1)

	// the row drops into the line's place
	pass(500)
	flow.state.conversation.running = false
	await nextTick()
	pass(100)
	takeBack()
	assert.deepEqual(removed, [])
	pass(500)
	takeBack()
	assert.deepEqual(removed, ["q1"])
})

// on the button, where a press that opens the menu lands: true when it was taken from the browser
const pointer = async (el, type, init = {}, pointerType = "mouse") => {
	const event = new window.MouseEvent(type, { bubbles: true, cancelable: true, ...init })
	Object.defineProperty(event, "pointerType", { value: pointerType })
	const taken = !sendButton(el).dispatchEvent(event)
	await settle()
	return taken
}
const choices = (el) => [...el.querySelectorAll("[role=menuitem]")].map((item) => item.textContent)
const pick = async (el, label) => {
	;[...el.querySelectorAll("[role=menuitem]")].find((item) => item.textContent === label).click()
	await settle()
}

test("while the button says Queue a right click or long press on it offers Queue and Steer above it, each sent once", async (t) => {
	t.mock.timers.enable({ apis: ["setTimeout"] })
	const sends = []
	let aborts = 0
	const flow = composerFlow({ send: async (text, attachments, mode) => sends.push([text, mode]) > 0, abort: () => aborts++ })
	const { el, vm } = mount(t, Composer, { commands: [], mentions: false }, flow)
	const box = el.querySelector("textarea")
	const type = async (text) => {
		vm.prefill(text)
		await nextTick()
	}
	const fire = (type, init, pointerType) => pointer(el, type, init, pointerType)
	const touch = (type, at) => fire(type, at, "touch")
	const wait = async (ms) => {
		t.mock.timers.tick(ms)
		await settle()
	}
	const click = async () => {
		sendButton(el).click()
		await settle()
	}
	const both = ["Queue", "Steer"]
	const menu = el.querySelector("[data-stub=Dropdown]")
	assert.deepEqual([menu.getAttribute("side"), menu.getAttribute("align")], ["top", "end"])

	// a right click where the menu event comes with the press: the menu waits for the release, so a
	// hand that drifts onto where Steer would be picks nothing
	await type("drifted")
	await fire("pointerdown", { button: 2, clientX: 100, clientY: 100 })
	sendButton(el).focus() // as the press leaves it
	assert.equal(await fire("contextmenu", { buttons: 2 }), true)
	await fire("pointermove", { buttons: 2, clientX: 80, clientY: 90 })
	assert.deepEqual(choices(el), [])
	await fire("pointerup", { button: 2 })
	assert.deepEqual(choices(el), both)
	assert.deepEqual(sends, [])
	await pick(el, "Queue")
	assert.deepEqual(sends.splice(0), [["drifted", "queue"]])
	assert.deepEqual(choices(el), [])
	assert.equal(document.activeElement, box)
	await fire("pointerup")
	assert.deepEqual(choices(el), []) // it waited for one release only

	// where it comes after the release, and from the keyboard's menu key
	await type("clicked")
	assert.equal(await fire("contextmenu"), true)
	await pick(el, "Steer")
	assert.deepEqual(sends.splice(0), [["clicked", "steer"]])

	// a long press, by a finger that trembles
	await type("held")
	await touch("pointerdown", { clientX: 100, clientY: 100 })
	await touch("pointermove", { clientX: 104, clientY: 103 })
	await wait(499)
	assert.deepEqual(choices(el), [])
	await wait(1)
	assert.deepEqual(choices(el), both)
	await touch("pointerup")
	await click() // the release of the press that opened it
	assert.deepEqual(sends, [])
	await pick(el, "Steer")
	assert.deepEqual(sends.splice(0), [["held", "steer"]])

	// a press on the button while the menu is open only closes it
	await type("kept")
	await fire("contextmenu")
	await fire("pointerdown")
	await click()
	assert.deepEqual(choices(el), [])
	assert.deepEqual(sends, [])

	// a finger that goes elsewhere, or lifts early, asked for no menu; the next press is a press again
	await touch("pointerdown", { clientX: 100, clientY: 100 })
	await touch("pointermove", { clientX: 130, clientY: 100 })
	await wait(600)
	assert.deepEqual(choices(el), [])
	await touch("pointerdown")
	await wait(200)
	await touch("pointerup")
	await click()
	await wait(600)
	assert.deepEqual(choices(el), [])
	assert.deepEqual(sends.splice(0), [["kept", "queue"]])

	// a compaction takes no steering
	flow.state.conversation.compacting = true
	await type("meanwhile")
	await fire("contextmenu")
	assert.deepEqual(choices(el), ["Queue"])
	flow.state.conversation.compacting = false

	// the turn ends with the menu open
	flow.state.conversation.running = false
	await settle()
	assert.deepEqual(choices(el), [])

	// no menu when the button says Send or Stop, or takes no press
	for (const [running, text] of [[false, "idle"], [false, ""], [true, ""]]) {
		flow.state.conversation.running = running
		await type(text)
		await touch("pointerdown")
		await wait(600)
		assert.equal(await touch("contextmenu"), false)
		assert.deepEqual(choices(el), [])
	}
	assert.deepEqual(sends, [])
	assert.equal(aborts, 0)
})

test("the menu stands above the Working line where it would hide the line's Stop, and on the button where it would not", async (t) => {
	const flow = composerFlow()
	const { el, vm } = mount(t, Composer, { commands: [], mentions: false }, flow)
	vm.prefill("typed")
	await nextTick()
	// jsdom lays nothing out: where the line and the button are
	const at = (part, top, height) => (part.getBoundingClientRect = () => ({ top, bottom: top + height }))
	const line = stopLine(el).parentElement
	const mark = sendButton(el).closest(".relative")
	const gap = async (buttonTop) => {
		at(line, 100, 40)
		at(mark, buttonTop, 28)
		await pointer(el, "contextmenu")
		const offset = el.querySelector("[data-stub=Dropdown]").getAttribute("offset")
		await pointer(el, "pointerdown")
		return Number(offset)
	}
	assert.equal(await gap(155), 59) // 55 up to the line's top, and the menu's own 4
	assert.equal(await gap(400), 4) // a box grown tall: the line is out of reach
})

test("a disabled composer offers no menu, and drops the one that is open", async (t) => {
	const sends = []
	const disabled = ref(false)
	const composer = ref(null)
	const flow = composerFlow({ send: async (text) => sends.push(text) > 0 })
	const Host = { render: () => h(Composer, { ref: composer, commands: [], mentions: false, disabled: disabled.value }) }
	const { el } = mount(t, Host, {}, flow)
	composer.value.prefill("typed")
	await nextTick()
	await pointer(el, "contextmenu")
	assert.deepEqual(choices(el), ["Queue", "Steer"])
	disabled.value = true
	await settle()
	assert.deepEqual(choices(el), [])
	await pointer(el, "contextmenu")
	assert.deepEqual(choices(el), [])
	assert.deepEqual(sends, [])
})

test("in a shadow root, as in the desk, the menu hands the focus to the box, not back to a button that says Stop", async (t) => {
	globalThis.ShadowRoot = window.ShadowRoot // Vue asks for it where the focus is in one
	t.after(() => delete globalThis.ShadowRoot)
	const host = document.body.appendChild(document.createElement("div"))
	const shadow = host.attachShadow({ mode: "open" })
	const el = shadow.appendChild(document.createElement("div"))
	const app = createApp(Composer, { commands: [], mentions: false })
	app.provide("flow", composerFlow())
	const vm = app.mount(el)
	t.after(() => (app.unmount(), host.remove()))
	vm.prefill("typed")
	await nextTick()
	await settle()
	const openAndPutAway = async () => {
		await pointer(el, "contextmenu")
		assert.deepEqual(choices(el), ["Queue", "Steer"])
		await pointer(el, "pointerdown")
		assert.deepEqual(choices(el), [])
	}
	sendButton(el).focus() // as a right click or the menu key leaves it
	await openAndPutAway()
	assert.equal(shadow.activeElement, el.querySelector("textarea"))

	// the focus was nowhere, as with a phone's keyboard down: it is not pulled to the box
	shadow.activeElement.blur()
	await openAndPutAway()
	assert.equal(shadow.activeElement, null)
})

test("words a Stop hands back while a file goes up stay in the box once the message has gone", async (t) => {
	const { el, flow, requests, sent } = preparingComposer(t)
	flow.setDraft = (draft) => (flow.state.draft = draft)
	flow.state.conversation.running = true
	await nextTick()
	el.querySelector("button[aria-label='Queue']").click()
	await nextTick()
	flow.state.draft = { text: "the stopped one", keep: true }
	await nextTick()
	requests[0].resolve({ id: "F1", name: "notes.pdf", kind: "file" })
	await settle()
	assert.deepEqual(sent, [{ text: "Read this", ids: ["F1"] }])
	assert.equal(el.querySelector("textarea").value, "the stopped one")
})

test("a message steered into the turn is a row with nothing left to do, and a waiting one is sent now only where the turn waits on a card", async (t) => {
	const sent = []
	const flow = composerFlow({
		options: { requireCwd: false, maxAttachments: 10, skillsEnabled: false, queue: {} },
		sendQueued: (item) => sent.push(item.key),
	})
	flow.state.queued = [
		{ key: "s", label: "Skip the closed ones", steering: true },
		{ key: "q", label: "Then list the old ones" },
	]
	const { el } = mount(t, Composer, { commands: [], mentions: false }, flow)
	const row = (text) => [...el.querySelectorAll("div")].find((d) => d.firstElementChild?.textContent === text)
	const buttons = (text) => [...row(text).querySelectorAll("button")].map((b) => b.textContent.trim() || b.title)
	assert.match(row("Steering").textContent, /Skip the closed ones/)
	assert.deepEqual(buttons("Steering"), ["Skip the closed ones"]) // its words, to read
	assert.deepEqual(buttons("Queued"), ["Then list the old ones", "Steer", "Take it back"])

	// the host ends a turn that waits on a card to send it, so the button says as much
	flow.state.conversation.pendingApproval = { seq: 1, calls: [] }
	await nextTick()
	assert.deepEqual(buttons("Queued"), ["Then list the old ones", "Send now", "Take it back"])

	// a sub-agent's card leaves the turn running, and the host steers into it
	flow.state.conversation.pendingApproval = null
	flow.state.conversation.subagents = { c1: { pendingApproval: { seq: 2, calls: [{ id: "a1" }], answers: {} } } }
	await nextTick()
	assert.deepEqual(buttons("Queued"), ["Then list the old ones", "Steer", "Take it back"])

	Object.assign(flow.state.conversation, { running: false, subagents: {} })
	await nextTick()
	assert.deepEqual(buttons("Queued"), ["Then list the old ones", "Send", "Take it back"])
	;[...row("Queued").querySelectorAll("button")].find((b) => b.textContent.trim() === "Send").click()
	assert.deepEqual(sent, ["q"])
})

test("the ask-for-changes field takes focus and leaves an IME's Enter and Escape to it", async (t) => {
	const answers = []
	const flow = { options: {}, answerApproval: (...answer) => answers.push(answer) }
	const { el } = mount(t, ApprovalCard, { call: { id: "c1", name: "bash", args: { command: "pwd" } } }, flow)
	;[...el.querySelectorAll("button")].find((b) => b.textContent === "Ask for changes").click()
	await nextTick()
	await nextTick()
	const field = el.querySelector("textarea")
	assert.equal(document.activeElement, field)
	field.value = "use 日本"
	field.dispatchEvent(new window.Event("input"))

	keydown(field, { key: "Enter", isComposing: true })
	keydown(field, { key: "Escape", keyCode: 229 })
	await nextTick()
	assert.deepEqual(answers, [])
	assert.ok(el.querySelector("textarea"))
	keydown(field, { key: "Enter" })
	assert.deepEqual(answers, [["c1", "use 日本"]])

	// Escape puts the field away and hands the keyboard back to the button that opened it
	const ask = () => [...el.querySelectorAll("button")].find((b) => b.textContent === "Ask for changes")
	await nextTick()
	ask().click()
	await nextTick()
	await nextTick()
	keydown(el.querySelector("textarea"), { key: "Escape" })
	await nextTick()
	await nextTick()
	assert.equal(document.activeElement, ask())
})

test("a new chat's box is roomier only while it sits mid-page: at the foot, as in a panel, its first message leaves its size alone", async (t) => {
	// jsdom lays nothing out: a textarea's content height is its floor
	const proto = window.HTMLTextAreaElement.prototype
	Object.defineProperty(proto, "scrollHeight", { configurable: true, get() { return this.className.includes("min-h-[50px]") ? 50 : 62 } })
	t.after(() => delete proto.scrollHeight)
	const flow = composerFlow()
	Object.assign(flow.state, { sessionId: null, conversation: { running: false, sending: [] } })
	const lift = ref(0)
	const el = document.createElement("div")
	document.body.append(el)
	const app = createApp(Composer, { commands: [], mentions: false })
	app.provide("flow", flow)
	app.provide("composerLift", lift)
	app.mount(el)
	t.after(() => {
		app.unmount()
		el.remove()
	})
	const size = () => [el.querySelector("fieldset").className.includes("p-2.5"), el.querySelector('[aria-label="Send"]').className.includes("h-8")]

	assert.deepEqual(size(), [false, false])
	flow.state.conversation.sending.push({ text: "hi" })
	await nextTick()
	assert.deepEqual(size(), [false, false])

	// mid-page, as on the /flow page, a new chat's box is the roomier one
	flow.state.conversation.sending.length = 0
	lift.value = 200
	await nextTick()
	assert.deepEqual(size(), [true, true])
	// the textarea fits the roomier box's floor, not the one it had at the foot
	await nextTick()
	assert.equal(el.querySelector("textarea").style.height, "50px")
})

test("a letter typed and deleted leaves the box as it was: it changes its layout only when the words wrap, and back when it is empty", async (t) => {
	// jsdom lays nothing out: a line of words is 24 px high, and each break adds a line
	const proto = window.HTMLTextAreaElement.prototype
	Object.defineProperty(proto, "scrollHeight", { configurable: true, get() { return 24 * (this.value.split("\n").length) } })
	const style = window.getComputedStyle
	window.getComputedStyle = () => ({ lineHeight: "24px" })
	t.after(() => {
		delete proto.scrollHeight
		window.getComputedStyle = style
	})
	const { el } = mount(t, Composer, { commands: [], mentions: false }, composerFlow())
	const oneLine = () => el.querySelector("fieldset").className.includes("items-center")
	const type = async (value) => {
		const box = el.querySelector("textarea")
		box.value = value
		box.dispatchEvent(new window.Event("input", { bubbles: true }))
		await nextTick()
		await nextTick()
	}

	assert.equal(oneLine(), true)
	await type("a")
	assert.equal(oneLine(), true)
	await type("")
	assert.equal(oneLine(), true)
	await type("a\nb")
	assert.equal(oneLine(), false)
	await type("a")
	assert.equal(oneLine(), false, "it does not go back and forth while there are words")
	await type("")
	assert.equal(oneLine(), true)
})

function mountHostEditor(t, flow) {
	const editor = {
		props: ["modelValue", "disabled", "placeholder"],
		emits: ["update:modelValue", "select"],
		methods: { focus() { this.$el.focus() } },
		render() {
			return h("div", {
				tabindex: 0,
				contenteditable: !this.disabled,
				onInput: () => this.$emit("update:modelValue", this.$el.textContent),
			}, this.modelValue)
		},
	}
	const composer = ref(null)
	const { el } = mount(t, {
		setup() {
			provide("flowComposerInput", editor)
			return () => h(Composer, { ref: composer, commands: [], mentions: false, imagesOnly: false })
		},
	}, {}, flow)
	const box = el.querySelector("[data-flow-box]")
	return { el, box, composer: composer.value }
}

test("a host editor edits the exposed Markdown draft and Enter sends it before the editor handles the key", async (t) => {
	const sent = []
	const flow = composerFlow({
		send: async (text, files, mode, literal) => sent.push([text, literal]) > 0,
	})
	const { box, composer } = mountHostEditor(t, flow)
	assert.equal(document.activeElement, box)
	composer.text = "    code\n\n> **quoted**"
	await nextTick()
	assert.equal(box.textContent, "    code\n\n> **quoted**")
	box.textContent += "\n\n_reply_  \n\n"
	box.dispatchEvent(new window.Event("input", { bubbles: true }))
	await nextTick()
	assert.equal(composer.text, "    code\n\n> **quoted**\n\n_reply_  \n\n")
	let received = false
	box.addEventListener("keydown", () => (received = true))
	keydown(box, { key: "Enter", shiftKey: true })
	assert.ok(received)
	received = false
	keydown(box, { key: "Enter" })
	await settle()
	assert.equal(received, false)
	assert.deepEqual(sent, [["    code\n\n> **quoted**\n\n_reply_  \n\n", true]])
	assert.equal(box.textContent, "")
})

test("a host editor restores literal quote and reference endings even during an upload", async (t) => {
	let uploaded
	const flow = composerFlow({
		setDraft: (draft) => (flow.state.draft = draft),
		prepareAttachment: () => new Promise((resolve) => (uploaded = resolve)),
		send: async () => true,
	})
	const { box, composer } = mountHostEditor(t, flow)
	for (const text of ["    code\n\n> end", "> end  \n\n", "@file:42"]) {
		flow.state.draft = { text, keep: false }
		await settle()
		assert.equal(box.textContent, text)
	}
	composer.addFiles([new window.File(["document"], "notes.pdf", { type: "application/pdf" })])
	await nextTick()
	keydown(box, { key: "Enter" })
	await nextTick()
	const text = "    code\n\n> end  \n\n"
	flow.state.draft = { text, keep: true }
	await nextTick()
	uploaded({ id: "F1" })
	await settle()
	assert.equal(box.textContent, text)
})

test("a host editor keeps whitespace when a queued edit is saved or overtaken", async (t) => {
	const saved = []
	const flow = composerFlow({ changeQueued: (item, text, literal) => saved.push([text, literal]) })
	const { el, box } = mountHostEditor(t, flow)
	flow.state.queued = [{ key: "q1", message: "before", label: "before" }]
	await nextTick()
	el.querySelector('button[title="before"]').click()
	await nextTick()
	const first = el.querySelector("textarea")
	first.value = "    edit  \n"
	first.dispatchEvent(new window.Event("input"))
	keydown(first, { key: "Enter" })
	await settle()
	assert.deepEqual(saved, [["    edit  \n", true]])
	el.querySelector('button[title="before"]').click()
	await nextTick()
	const field = el.querySelector("textarea")
	field.value = "    changed\n\n"
	field.dispatchEvent(new window.Event("input"))
	flow.state.queued = []
	await settle()
	assert.equal(box.textContent, "    changed\n\n")
})

test("a spreadsheet range pastes as its text, a screenshot as a picture", async (t) => {
	const createObjectURL = URL.createObjectURL
	URL.createObjectURL = () => "blob:shot"
	t.after(() => (URL.createObjectURL = createObjectURL))
	const { el } = mount(t, Composer, { commands: [], mentions: false }, composerFlow())
	const paste = (data) => {
		const event = new window.Event("paste", { bubbles: true, cancelable: true })
		const png = new window.File(["png"], "image.png", { type: "image/png" })
		event.clipboardData = {
			items: [{ kind: "file", type: "image/png", getAsFile: () => png }],
			getData: (type) => data[type] ?? "",
		}
		el.querySelector("textarea").dispatchEvent(event)
		return event.defaultPrevented
	}

	// Excel and LibreOffice put a picture of the cells beside their text and HTML
	assert.equal(paste({ "text/plain": "Item\tQty\nA\t2", "text/html": "<table><tr><td>Item</td></tr></table>" }), false)
	await nextTick()
	assert.equal(el.querySelector("img"), null)
	// a screenshot, or an image copied from a page, has no text of its own
	assert.equal(paste({}), true)
	assert.equal(paste({ "text/plain": "https://e.x/a.png", "text/html": '<meta charset="utf-8"><img src="https://e.x/a.png">' }), true)
})

test("a palette's Enter picks from the rows that answer its search, whose top row takes the highlight, the keyboard's row keeps it under a resting pointer, and a click on the list leaves the focus in the composer; inside a view its host hides, it takes no keys", async (t) => {
	const PalettePanel = await loadComponent("PalettePanel")
	globalThis.MutationObserver = dom.window.MutationObserver
	t.after(() => delete globalThis.MutationObserver)
	const picked = []
	const list = reactive({ query: "", busy: false, rows: ["openai/gpt-5"] })
	const row = (name) => h("button", { key: name, "data-palette-item": "", onClick: () => picked.push(name) }, name)
	const Host = {
		// a provider's page puts a form field in the panel
		render: () => h(PalettePanel, { title: "Models", query: list.query, busy: list.busy }, () => [...list.rows.map(row), h("input")]),
	}
	const { el } = mount(t, Host, {}, {})
	await settle()

	keydown(document.body, { key: "Enter", isComposing: true }) // an IME's, picking its candidate
	list.busy = true // "opus" typed, its rows not in yet
	await nextTick()
	keydown(document.body, { key: "Enter" })
	assert.deepEqual(picked, [])
	list.rows = ["anthropic/claude-opus"]
	list.busy = false
	await settle()
	assert.deepEqual(picked, ["anthropic/claude-opus"])
	// inside a view its host hides (inert), as /flow's chat under a page, Enter picks nothing
	el.setAttribute("inert", "")
	keydown(document.body, { key: "Enter" })
	el.removeAttribute("inert")
	assert.deepEqual(picked, ["anthropic/claude-opus"])

	// the keyboard walks past the list's edge, scrolling another row under the resting pointer
	list.rows = ["a", "b", "c"]
	await settle()
	const pointer = (type, name, clientX) =>
		[...el.querySelectorAll("[data-palette-item]")]
			.find((item) => item.textContent === name)
			.dispatchEvent(new window.PointerEvent(type, { bubbles: true, clientX, clientY: 10 }))
	const active = () => el.querySelector("[data-palette-active]").textContent
	pointer("pointermove", "a", 5)
	keydown(document.body, { key: "ArrowDown" })
	pointer("pointerover", "c", 5)
	pointer("pointermove", "c", 5)
	assert.equal(active(), "b")
	pointer("pointermove", "c", 6)
	assert.equal(active(), "c")

	// a new search hands the highlight to its top row, though the old row still answers it
	list.query = "b"
	list.busy = true
	await nextTick()
	list.rows = ["b", "c"]
	list.busy = false
	await settle()
	assert.equal(active(), "b")

	// a press on a row keeps the composer focused; a form field still takes the focus
	const press = (target) => {
		const event = new window.MouseEvent("mousedown", { bubbles: true, cancelable: true })
		target.dispatchEvent(event)
		return event.defaultPrevented
	}
	assert.equal(press(el.querySelector("[data-palette-item]")), true)
	assert.equal(press(el.querySelector("input")), false)
})

test("a message that overflows once the thread narrows gets its Show more", async (t) => {
	const UserBubble = await loadComponent("UserBubble")
	let resized = null
	globalThis.ResizeObserver = class {
		constructor(callback) {
			resized = callback
		}
		observe() {}
		disconnect() {}
	}
	t.after(() => delete globalThis.ResizeObserver)
	// jsdom has no layout: the text's full height against the 12-line clamp's
	let full = 200
	const proto = dom.window.HTMLElement.prototype
	Object.defineProperty(proto, "scrollHeight", { configurable: true, get: () => full })
	Object.defineProperty(proto, "clientHeight", { configurable: true, get: () => 240 })
	t.after(() => {
		delete proto.scrollHeight
		delete proto.clientHeight
	})
	const flow = { options: {}, capabilities: {}, state: reactive({ sessionId: "s1", skills: [] }) }
	const { el } = mount(t, UserBubble, { entry: { type: "user_message", seq: 1, content: "a long message" } }, flow)
	assert.ok(!el.textContent.includes("Show more"))

	full = 300 // a panel opened beside the thread
	resized()
	await nextTick()
	assert.ok(el.textContent.includes("Show more"))
})

test("Copy says Copied only once the text reached the clipboard, in a host's own label too", async (t) => {
	const CopyButton = await loadComponent("CopyButton")
	const { el } = mount(t, CopyButton, { text: "hello" }, {})
	const button = el.querySelector("button")
	// plain http has no Clipboard API, and the copy command can fail too
	document.execCommand = () => false
	t.after(() => delete document.execCommand)
	button.click()
	await settle()
	assert.equal(button.title, "Copy")
	document.execCommand = (command) => command === "copy"
	button.click()
	await settle()
	assert.equal(button.title, "Copied")

	// a host's label and icon, and the label it shows once copied
	const label = ({ copied }) => (copied ? "Copied" : "Copy link")
	const host = mount(t, { render: () => h(CopyButton, { text: "http://site/flow/s/1", icon: "lucide-link" }, label) }, {}, {})
	const link = host.el.querySelector("button")
	assert.equal(link.textContent.trim(), "Copy link")
	assert.ok(host.el.querySelector(".lucide-link"))
	link.click()
	await settle()
	assert.equal(link.textContent.trim(), "Copied")
})

test("the web app shows its connect form when the daemon refuses the token, and connects with the right one", async (t) => {
	const App = await loadComponent("App", new URL("../../app/src/App.vue", import.meta.url))
	const saved = { "flow.ui.connection": JSON.stringify({ baseUrl: "", token: "rotated" }) }
	globalThis.localStorage = { getItem: (key) => saved[key] ?? null, setItem: (key, value) => (saved[key] = value) }
	t.after(() => delete globalThis.localStorage)
	// like a daemon run with FLOW_AUTH_TOKEN: /healthz answers anyone, the API only the token
	t.mock.method(globalThis, "fetch", async (url, init) => {
		if (new URL(url).pathname === "/healthz") return Response.json({ ok: true })
		if (init.headers.Authorization !== "Bearer s3cret") return Response.json({ detail: "unauthorized" }, { status: 401 })
		return Response.json({ sessions: [] })
	})
	const { el } = mount(t, App, {}, null)
	await settle()
	assert.equal(el.querySelector("[data-stub='FlowChat']"), null)
	assert.ok(el.textContent.includes("The daemon refused the auth token."))

	const token = el.querySelector("input[type='password']")
	token.value = "s3cret"
	token.dispatchEvent(new window.Event("input"))
	el.querySelector("form").dispatchEvent(new window.Event("submit"))
	await settle()
	assert.ok(el.querySelector("[data-stub='FlowChat']"))
	assert.equal(JSON.parse(saved["flow.ui.connection"]).token, "s3cret")
})

test("a saved key shows as a filled field that typing or pasting replaces whole", async (t) => {
	const saved = []
	const { el } = mount(t, KeyButton, { label: "Exa API key", saved: true, onSave: (key) => saved.push(key) })
	el.querySelector("button[title='Change the Exa API key']").click()
	await nextTick()
	const input = el.querySelector("[role=dialog] input")
	const save = [...el.querySelectorAll("button")].find((b) => b.textContent === "Save")
	assert.equal(input.value, "•".repeat(16))
	assert.ok(save.disabled)
	const type = async (value) => {
		input.value = value
		input.dispatchEvent(new window.Event("input"))
		await nextTick()
		await nextTick()
	}
	// a key typed after it, or a bullet taken off, starts the field afresh
	await type("•".repeat(16) + "e")
	assert.equal(input.value, "e")
	await type("")
	await type("•".repeat(16))
	await type("•".repeat(15))
	assert.equal(input.value, "")
	await type("exa-new-key")
	el.querySelector("form").dispatchEvent(new window.Event("submit"))
	await nextTick()
	assert.deepEqual(saved, ["exa-new-key"])
})

test("with no key saved, the key's field asks for one on its own and starts empty", async (t) => {
	const { el } = mount(t, KeyButton, { label: "Exa API key", saved: false })
	await nextTick()
	assert.equal(el.querySelector("[role=dialog] input").value, "")
})

test("a press outside a palette closes it, where its backdrop doesn't reach too; one in it, in a list beside it or on its backdrop doesn't", async (t) => {
	const PalettePanel = await loadComponent("PalettePanel")
	globalThis.MutationObserver = dom.window.MutationObserver
	t.after(() => delete globalThis.MutationObserver)
	let closed = 0
	const state = reactive({ passive: false })
	const Host = {
		render: () =>
			h(PalettePanel, { title: "Models", passive: state.passive, onClose: () => closed++ }, () => [
				h("button", { "data-palette-item": "" }, "a"),
			]),
	}
	const { el } = mount(t, Host, {}, {})
	await settle()
	const sidebar = document.createElement("aside")
	const beside = document.createElement("section")
	beside.className = "flow-palette-panel"
	document.body.append(sidebar, beside)
	t.after(() => (sidebar.remove(), beside.remove()))
	const press = (target) => target.dispatchEvent(new window.PointerEvent("pointerdown", { bubbles: true }))

	press(el.querySelector("[data-palette-item]"))
	press(beside)
	press(el.querySelector(".fixed.inset-0")) // the backdrop closes on its click
	assert.equal(closed, 0)
	// a list put away under the one beside it leaves the closing to that one
	state.passive = true
	await nextTick()
	press(sidebar)
	assert.equal(closed, 0)
	state.passive = false
	await nextTick()
	press(sidebar)
	assert.equal(closed, 1)
})

test("opening a turn's steps or another small line with Enter or Space leaves the end, as a press does; the default layout's rows keep following", (t) => {
	let scroll
	const Host = {
		setup() {
			const scroller = ref(null)
			scroll = useThreadScroll({ scroller, thread: ref(null), conversation: initialConversation() })
			const fold = () => h("button", { "data-turn-fold": "turn:1" })
			return () => h("div", { ref: scroller, onKeydown: scroll.onReaderKey }, [h("div", { class: "flow-reading" }, [fold(), h("a")]), h("div", [fold()]), h("button", { "data-fold-line": "" })])
		},
	}
	const { el } = mount(t, Host, {}, { state: {} })
	const [read, other, line] = el.querySelectorAll("button")
	const follows = (target, key) => {
		scroll.follow()
		target.dispatchEvent(new window.KeyboardEvent("keydown", { key, bubbles: true }))
		return scroll.stick.value
	}
	assert.deepEqual([follows(read, "Enter"), follows(read, " ")], [false, false])
	assert.deepEqual([follows(line, "Enter"), follows(line, " ")], [false, false])
	assert.deepEqual([follows(read, "Tab"), follows(el.querySelector("a"), "Enter"), follows(other, "Enter"), follows(other, " ")], [true, true, true, true])
})

test("older turns that come leave the reader where they are then, not where they were when the turns were asked for", async (t) => {
	// a scroller whose rows stand 200 apart, and a scroll that moves them
	const scroller = document.createElement("div")
	scroller.getBoundingClientRect = () => box(0, 0, 700, 800)
	const rows = []
	const put = (key, at) => {
		const row = Object.assign(document.createElement("div"), { getBoundingClientRect: () => box(0, rows.indexOf(row) * 200 - scroller.scrollTop, 700, rows.indexOf(row) * 200 - scroller.scrollTop + 100) })
		row.dataset.item = key
		rows.splice(at, 0, row)
		scroller.insertBefore(row, scroller.children[at] ?? null)
	}
	for (let n = 0; n < 12; n++) put(`u:${n + 10}`, n)
	scroller.scrollTop = 600
	let come
	const flow = {
		state: reactive({ sessionId: "s1", loading: false, earlier: { more: true, loading: false } }),
		async loadEarlier({ arrives }) {
			await new Promise((resolve) => (come = resolve))
			arrives()
			for (let n = 0; n < 5; n++) put(`u:${n + 1}`, n)
			return true
		},
	}
	const observer = globalThis.IntersectionObserver
	globalThis.IntersectionObserver = class {
		observe() {}
		disconnect() {}
	}
	t.after(() => (globalThis.IntersectionObserver = observer))
	const { el } = mount(t, EarlierRows, { scroller }, flow)
	const topOf = (key) => rows.find((row) => row.dataset.item === key).getBoundingClientRect().top
	el.querySelector("button").click()
	await nextTick()
	scroller.scrollTop = 120 // they read on upwards while the turns are on their way
	const before = topOf("u:11")
	come()
	await new Promise((resolve) => setTimeout(resolve, 20))
	assert.equal(rows.length, 17)
	assert.equal(topOf("u:11"), before)
})

test("reading steps keep their icons with a trailing chevron, compact steps still swap", async (t) => {
	const flow = { options: {}, state: reactive({ sessionId: "s1", prefs: { separateToolCalls: true } }) }
	const block = { thinking: "A note" }
	const steps = [
		{ call: { id: "a", name: "bash", arguments: { command: "pwd" } }, result: { content: "/example" } },
		{ id: "b", thought: block },
	]
	const items = [{ kind: "group", key: "g", steps }, { kind: "thinking", key: "c", block }]
	for (const reading of [true, false]) {
		const { el } = mount(t, ThreadRows, { items, conversation: initialConversation(), reading }, flow)
		await nextTick()
		const buttons = el.querySelectorAll("button.flow-row")
		assert.equal(buttons.length, 3)
		for (const button of buttons) {
			const icon = button.querySelector(".flow-step-icon")
			assert.equal(!!icon.querySelector(".lucide-chevron-right"), !reading)
			assert.equal(!!button.querySelector(".flow-step-text + .flow-trail"), reading)
			button.click()
			await nextTick()
			assert.equal(icon.firstElementChild.classList.contains("opacity-0"), !reading)
			assert.ok(button.querySelector(".lucide-chevron-right.rotate-90"))
		}
	}
})

test("a step's row is a native button in an app that registers Button for all its pages", async (t) => {
	const el = document.createElement("div")
	document.body.append(el)
	const app = createApp(ThoughtStep, { id: "thought", block: { type: "thinking", thinking: "I should list them" } })
	// as CRM does with frappe-ui's Button
	app.component("Button", { render: () => h("span", { "data-app-button": "" }) })
	app.provide("flow", {})
	app.mount(el)
	t.after(() => (app.unmount(), el.remove()))
	await settle()

	assert.equal(el.querySelector("[data-app-button]"), null)
	const row = el.querySelector("button")
	assert.ok(row.classList.contains("cursor-pointer"))
	// and its click still opens the thought
	row.click()
	await settle()
	assert.ok(el.querySelector(".lucide-chevron-right").classList.contains("rotate-90"))
})

const narrowFrame = (t) => {
	layout.narrow = true
	t.after(() => (layout.narrow = false))
}
// a phone's box with the host's "+" and pickers; `scope` holds what the "+" was last given
function roundBox(t, flow, props = {}) {
	narrowFrame(t)
	const given = {}
	const host = reactive({ round: true, plus: true, ...props })
	const { el } = mount(t, {
		render: () => h(Composer, { ref: "composer", commands: [], mentions: false, imagesOnly: false, round: host.round }, {
			toolbar: () => h("button", { "data-test": "picker" }, "Agent"),
			...(host.plus ? { plus: (scope) => (Object.assign(given, scope), h("div", { "data-test": "sheet" }, String(scope.open))) } : {}),
		}),
	}, {}, flow)
	return { el, host, given, box: el.querySelector("fieldset textarea") }
}
const picture = (name) => new dom.window.File(["pixels"], name, { type: "image/png" })
const giveFiles = async (input, files) => {
	Object.defineProperty(input, "files", { configurable: true, value: files })
	input.dispatchEvent(new dom.window.Event("change", { bubbles: true }))
	await settle()
}
function pictureURLs(t) {
	const { createObjectURL, revokeObjectURL } = URL
	URL.createObjectURL = (file) => `blob:${file.name}`
	URL.revokeObjectURL = () => {}
	t.after(() => Object.assign(URL, { createObjectURL, revokeObjectURL }))
}

test("the box is round only where the host asks and the frame is narrow, where a host's + takes its pickers' place and is given what opens and closes it", async (t) => {
	const { el, host, given } = roundBox(t, composerFlow())
	const round = () => !!el.querySelector(".flow-round-box")
	const picker = () => !!el.querySelector("[data-test=picker]")
	const sheet = () => el.querySelector("[data-test=sheet]")?.textContent
	assert.deepEqual([round(), picker(), sheet()], [true, false, "false"])

	el.querySelector("button[aria-label=Add]").click()
	await nextTick()
	assert.equal(sheet(), "true")
	given.close()
	await nextTick()
	assert.equal(sheet(), "false")
	given.insert("today")
	await settle()
	assert.equal(el.querySelector("fieldset textarea").value, "today")
	given.openPalette("models")
	await settle()
	assert.ok(el.querySelector("[data-stub=ModelPalette]"))

	// without a host's + the pickers stay in the round row
	host.plus = false
	await settle()
	assert.deepEqual([round(), picker(), sheet()], [true, true, undefined])

	host.plus = true
	layout.narrow = false
	await settle()
	assert.deepEqual([round(), picker(), sheet()], [false, true, undefined])
	layout.narrow = true
	host.round = false
	await settle()
	assert.deepEqual([round(), picker(), sheet()], [false, true, undefined])
})

test("camera, photos and files of a host's + each open a picker of their own, and what it gives is attached", async (t) => {
	pictureURLs(t)
	const { el, given } = roundBox(t, composerFlow())
	const opened = []
	t.mock.method(dom.window.HTMLInputElement.prototype, "click", function () { opened.push(this) })
	for (const source of ["camera", "photos", "files"]) {
		given[source]()
		await giveFiles(opened.at(-1), [picture(`${source}.png`)])
		assert.ok(el.querySelector(`button[aria-label='Remove ${source}.png']`), source)
	}
	assert.deepEqual(
		opened.map((input) => [input.getAttribute("capture"), input.accept.includes("image/"), input.multiple]),
		[["environment", true, false], [null, true, true], [null, false, true]],
	)
})

test("a host is asked at each press on a picture, in the box and in a message, to show them all; its false, or no such host, leaves it to Flow's viewer", async (t) => {
	pictureURLs(t)
	const UserBubble = await loadComponent("UserBubble")
	const asked = []
	let answer
	const openPictures = (pictures, index) => (asked.push([pictures, index]), answer)
	const viewer = () => document.querySelector("[data-stub=ImageViewer], [role=dialog][aria-modal=true]")
	const names = ["one.png", "two.png"]
	const press = async (el) => {
		el.querySelector("button:has(img[alt='two.png'])").click()
		await nextTick()
		return !!viewer()
	}
	for (const given of [openPictures, undefined]) {
		const options = { ...composerFlow().options, openPictures: given }
		const { el: box, unmount: closeBox } = mount(t, Composer, { commands: [], mentions: false }, composerFlow({ options }))
		await giveFiles(box.querySelector("input[type=file]"), names.map(picture))
		const content = names.map((name) => ({ type: "attachment", id: name, name, kind: "image" }))
		const flow = composerFlow({ options, sentPreview: (id) => `blob:${id}` })
		const { el: message, unmount: closeMessage } = mount(t, UserBubble, { entry: { type: "user_message", seq: 1, content } }, flow)
		for (const [el, close] of [[box, closeBox], [message, closeMessage]]) {
			asked.length = 0
			answer = undefined
			assert.equal(await press(el), !given)
			answer = false // the same page, now in a wide frame
			assert.equal(await press(el), true)
			const all = [names.map((name) => ({ src: `blob:${name}`, name })), 1]
			assert.deepEqual(asked, given ? [all, all] : [])
			close()
			assert.equal(viewer(), null)
		}
	}
})

test("in a round box a touch gives the focus back only where the box had it, a key on a button always, and a field that loses it never", async (t) => {
	pictureURLs(t)
	const flow = composerFlow({
		abort: async () => {},
		send: async () => true,
		sendQueued() {},
		removeQueued() {},
		changeQueued: async () => {},
		removeQuote: () => (flow.state.quotes = []),
	})
	const { el, host, box } = roundBox(t, flow)
	const titled = (name) => [...el.querySelectorAll("button")].find((b) => [b.ariaLabel, b.getAttribute("aria-label"), b.title, b.textContent.trim()].includes(name))
	const acts = {
		"Remove a.png": () => giveFiles(el.querySelector("input[type=file]"), [picture("a.png")]),
		"Remove quote": () => (flow.state.quotes = ["Two rows"]),
		"Take it back": () => (flow.state.queued = [{ key: "q", label: "Next", message: "Next" }]),
		Steer: () => (flow.state.queued = [{ key: "q", label: "Next", message: "Next" }]),
		Stop: () => {},
	}
	const focused = async (name, how, inUse) => {
		await acts[name]()
		await settle()
		inUse ? box.focus() : document.activeElement.blur()
		const button = titled(name)
		if (how === "key") {
			button.focus()
			keydown(button, { key: "Enter" })
		} else {
			button.dispatchEvent(new window.MouseEvent("pointerdown", { bubbles: true }))
			document.activeElement.blur()
		}
		button.click()
		await settle()
		const there = document.activeElement === box
		flow.state.queued = []
		await settle()
		return there
	}
	const pass = clock(t)
	for (const name of Object.keys(acts)) {
		for (const [how, inUse, expected] of [["touch", false, false], ["touch", true, true], ["key", false, true], ["touch", false, false]]) {
			pass(1000) // past the guard against a second press
			assert.equal(await focused(name, how, inUse), expected, `${name} by ${how}, box ${inUse ? "" : "not "}in use`)
		}
	}
	assert.equal(document.activeElement, document.body)

	// a waiting message's own field: a phone's keyboard put away ends it with no press, Enter goes on in the box
	const change = async (end, typed = true) => {
		flow.state.queued = [{ key: "q", label: "Next", message: "Next" }]
		await nextTick()
		box.focus()
		const words = titled("Next")
		words.dispatchEvent(new window.MouseEvent("pointerdown", { bubbles: true }))
		words.click()
		await nextTick()
		const field = el.querySelector("textarea[aria-label='Change the queued message']")
		assert.equal(document.activeElement, field)
		if (typed) keydown(field, { key: "x" })
		end(field)
		await settle()
		return document.activeElement === box
	}
	assert.equal(await change((field) => field.blur()), false)
	assert.equal(await change((field) => field.blur(), false), false)
	assert.equal(await change((field) => keydown(field, { key: "Enter" })), true)

	// no other box asks whether it had the focus
	host.round = false
	await settle()
	pass(1000)
	assert.equal(await focused("Take it back", "touch", false), true)
})
