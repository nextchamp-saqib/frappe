import { reactive, ref, watch } from "vue"

import { FlowAPIError } from "./client.js"
import { CHAT_FONT_SIZE, CHAT_FONT_WEIGHT, chatFontWeight, layout } from "./layout.js"
import {
	applyEvent,
	approvalConfig,
	approvalToAnswer,
	conversationTitle,
	initialConversation,
	modelTitle,
	normalizeSkillCommand,
	skillCommand,
	subagentTitle,
	waitingApprovals,
} from "./transcript.js"
import { __ } from "./translate.js"

// mirrors MAX_ATTACHMENTS_PER_MESSAGE on the daemon; the client has no endpoint to
// learn it from, so it is restated here and enforced before anything is staged
export const MAX_ATTACHMENTS = 10

function sameArray(left, right) {
	return left.length === right.length && left.every((value, index) => value === right[index])
}

// the same files in any order: a host's echo can list inlined files after the rest
function sameFiles(left, right) {
	return sameArray([...left].sort(), [...right].sort())
}

function attachmentNames(content) {
	const blocks = Array.isArray(content) ? content : []
	return blocks.filter((block) => block.type === "attachment").map((block) => block.name)
}

// A run that ended on its own hands the queue its next turn; a pause, a stop, a failure
// or a denied tool call leaves the queue waiting for the user.
function ranItsCourse(reason) {
	return !!reason && !["paused", "aborted", "error", "denied"].includes(reason)
}

function readJSON(key, fallback, storage = globalThis.localStorage) {
	try {
		return JSON.parse(storage.getItem(key)) ?? fallback
	} catch {
		return fallback
	}
}

const isPreset = (preset) => preset && typeof preset.id === "string" && Array.isArray(preset.tools)
const same = (left, right) => JSON.stringify(left) === JSON.stringify(right)
const copy = (value) => JSON.parse(JSON.stringify(value))

// The prefs a daemon that keeps settings (client.settings) saves with the presets and the
// theme, so they outlive the browser's storage and follow the user to another browser. The
// rest (panel sizes, open folders, the folder for new chats) belong to this browser.
const SYNCED_PREFS = [
	"mode",
	"customInstructions",
	"activePreset",
	"defaultPreset",
	"lastModel",
	"lastEffort",
	"smallModel",
	"webSearch",
	"sidebarGroup",
	"sidebarOrder",
	"chatOrder",
	"folderOrder",
	"chatFontSize",
	"chatFontWeight",
	"separateToolCalls",
]
const COLOR_SCHEMES = ["system", "light", "dark"]

// One store per connected daemon. `client` implements the DaemonClient surface;
// Flow's Frappe shell passes a proxy-backed client instead.
//
// Host options:
//   requireCwd     false lets a host without a filesystem send without a folder
//   storageKey     localStorage prefix, so a host can scope saved state per user
//   maxAttachments per-message cap enforced by the host's upload path
//   skillsEnabled  false disables skill catalog requests and composer suggestions
//   workspace      false when the host mounts no workspace panel: a sub-agent's row then
//                  expands in place instead of opening the child's thread in a tab
//   presentTool    (name, args, result) => { icon, label, subject, stat, expandable, title,
//                  body, argsComponent, resultComponent }, any subset, describing the host's
//                  own tools in rows, approvals and expanded output. Both components fill
//                  their panel and carry their own padding; resultComponent takes the panel
//                  over from the text dump, and expandable: false drops the dropdown.
//                  An argsComponent that declares a `call` prop is given the call.
//                  ownAnswers: the argsComponent answers the card itself
//   turnActions    a component rendered after each finished turn's copy button, with
//                  the turn's key, response text and timestamp as props
//   listedModel    true when a session-list row's `model` is the chat's current one, so a
//                  chat being opened shows it before it loads (the daemon's can lag)
//   steers         true when a message sent during a run joins it, instead of waiting in the queue
//   queue          a host that keeps the queue on its server, where every tab and a restart see it:
//                  { send(sid, message, attachmentIds, mode) → { status: "started" | "queued" | "steered", key },
//                  change(key, message), remove(key), sendNow(key, mode), stop(sid, turn) → { draft } }.
//                  Every message then goes through `send`, `mode` being "queue" (for the turn's end) or
//                  "steer" (into the turn going). `sendNow` takes a waiting one, `mode` being what its button
//                  said: "steer" (into the turn going, or a turn of its own when none is; it stays waiting
//                  where a card is open after all) or "now" (end the turn that waits on a card and send it).
//                  The host says when a waiting one goes, and `stop` may hand back the words of the turn it
//                  ended: `turn` names it, as { run }, the daemon's id of the run going, or as { message }, the `key`
//                  that `send` gave a message whose turn has not begun in the thread. No other turn is to end.
//                  "started" may come before the turn begins: the message then stays in the thread until the
//                  turn has it, or until the host lists it with `waits`. `reads()`, if given, is a reactive count of its reads of `queued`, for a host that keeps
//                  the same array when a read brings nothing new
//   queued         with `queue`: a ref of the host's waiting messages, [{ key, message, attachments,
//                  steering, waits }]; `steering` for one handed to the running turn, shown until it reads it;
//                  `waits` false for one on its way to start a turn, true for one that is not, or not any more
//   single         true where the page keeps one conversation: one that fails to open stays, with
//                  state.unopened set, and no message ever starts another
//   thingView      a component that draws a thing of the host's in the thread, from `thing`
//   timeZone       a time zone name ("Asia/Kolkata"): the times in the thread are read in it, not in the browser's
//   openSource     (source) => opens what sent a message that is not the user's
//   sourceLine     (source, ts) => the one line over words a host wrote for the agent (a source with `text`),
//                  saying what they are and when; the source's own `line` when it answers nothing.
//                  It also words the plain line of a source with no text, so a host can leave out
//                  what the page around it says already
//   openPictures   (pictures, index) => shows pictures in the host's own viewer, and Flow's stays shut: those of the
//                  message (or of the box) in which one was pressed, as { src, name }, and which one. The addresses
//                  are for <img>, and hold while that message is in the thread, or the picture in the box. Asked at
//                  each press: `false` opens Flow's viewer after all
//   sourceOpens    (source) => true where the host's `openSource` can open what a source with `text` is about: its
//                  line then opens that, and a chevron beside it opens the words
//   reading        compact rows, each with its own box. A host can pass arrange(items, { open, going, last, unseen, replaced, folded })
//                  to useThreadItems and draw a kind with ThreadRows' row-<kind> slot ({ item, active }).
//                  A thing with `lead` opens the thread; one with `joins` belongs to the turn above it and
//                  stands close. A host with a list of its own gives `ThreadRows` the rows of `useThreadItems` laid out its way,
//                  each with `turn` (what it belongs to: rows of one stand close, else the gap between turns), `inset` (inside an open
//                  line, smaller and indented) and `ended` (nothing goes on in that turn: the live line below stands apart from it).
//                  An `earlier` row may have its own `label`. An `overlay` takes no space.
//   drawsThing     (thing) => false for one the host can no longer draw: its call is then an ordinary step
//   sourceHidden   (source) => true for a line the host says elsewhere
//                  With `reading`, `sourceLine` may return { text, link, ext, icon, tone, hover, stands, lead,
//                  gist, words }: `link` is the part that opens, under `sourceOpens`; `hover` is the title of
//                  `link` or `lead`; `stands` keeps the line a row of its own. `lead` is a link before the
//                  text that calls `openSource`, whatever `sourceOpens` says. `gist` follows the text as
//                  ": gist", cut off with the line, and goes while the line is open. `words` is Markdown the
//                  line opens to: all of the line but `lead` is then that press, and `link` is only text in it
//                  A message's source may carry `also`, further sources of its shape: each with a `line` is a line of
//                  its own, without `text` and `more`, so it opens only to `words`
//   rewind         false where the agent cannot take a conversation back
//   colorScheme    frappe-ui's useColorScheme(), for a host whose daemon keeps the theme
//                  with the other settings
export function createFlowStore(client, options = {}) {
	const capabilities = { rewind: typeof client.rewind === "function" && options.rewind !== false }
	options = {
		requireCwd: true,
		storageKey: "flow.ui",
		maxAttachments: MAX_ATTACHMENTS,
		skillsEnabled: true,
		workspace: true,
		presentTool: null,
		...options,
	}
	const keys = {
		prefs: `${options.storageKey}.prefs`,
		titles: `${options.storageKey}.titles`,
		workspace: `${options.storageKey}.workspace`,
		presets: `${options.storageKey}.presets`,
		queue: `${options.storageKey}.queue`,
		steering: `${options.storageKey}.steering`,
		synced: `${options.storageKey}.synced`,
	}
	// theme lives in frappe-ui's useColorScheme (localStorage "theme"), not here; a host whose
	// daemon keeps settings passes it in (options.colorScheme) to save and restore it with them
	const defaults = {
		mode: "auto", // "auto" | "ask" | "auto_approve" — applied at session create, patched on the current one
		customInstructions: "", // sent as system_suffix at session create
		activePreset: null, // id of the agent preset applied to new chats
		defaultPreset: null, // { tools, extensionTools } ticked for the Default preset on top of the core tools
		lastModel: null,
		lastEffort: null,
		smallModel: null, // titles new chats; null uses the chat's own model
		webSearch: null, // { provider, api_key } for new chats; null uses DuckDuckGo
		cwd: null,
		sidebarOpen: true,
		sidebarWidth: 256,
		openFolders: [], // the sidebar's expanded workspace folders
		sidebarGroup: "workspace", // "workspace" | "list": the sidebar's chats under their folders, or in one list
		sidebarOrder: "updated", // "updated" | "manual": newest activity first, or as dragged
		chatOrder: [], // session ids in their manual order
		folderOrder: [], // workspace folders in their manual order
		workspaceWidth: 460,
		explorerWidth: 220,
		chatFontSize: CHAT_FONT_SIZE.default,
		chatFontWeight: CHAT_FONT_WEIGHT.default,
		separateToolCalls: false, // true lists every tool call on its own row; else a run of them folds into one line
	}
	// only what differs from these is saved, so a setting left alone follows a new default
	const prefs = { ...copy(defaults), ...readJSON(keys.prefs, {}) }
	if (typeof prefs.customInstructions !== "string") prefs.customInstructions = ""
	prefs.chatFontWeight = chatFontWeight(prefs.chatFontWeight)

	// the docked sidebar follows the saved preference; a drawer starts closed and is never saved
	const sidebarFromPrefs = () => !layout.narrow && prefs.sidebarOpen !== false

	const state = reactive({
		sessions: [],
		sessionsMore: false, // the host has pages past the last row
		sessionsLoading: false,
		sessionQuery: "", // the title search the list was loaded under
		// the daemon's workspaces, { path, name }: named folders the sidebar groups chats under, a
		// list row's `workspace` being one's path; null when the daemon keeps none
		folders: null,
		sessionId: null,
		session: null, // GET /sessions/{sid} payload
		conversation: initialConversation(),
		queued: [], // the composer's queue: messages waiting for the run to end
		models: [],
		modelsLoading: false,
		modelErrors: [],
		tools: [], // what the daemon lets a session enable: { name, description, extension }
		skills: [],
		loading: false,
		unopened: false, // the one conversation of a `single` page could not be opened
		// a chat opened by pages (`options.page` runs a page): whether runs before the ones held remain, and a page is on its way
		earlier: { more: false, loading: false },
		jump: null, // { turn, seq, n, ready }: the turn a find or a link asks the thread to show; `ready` once its rows are held
		toast: null,
		draft: null, // { text, attachments } handed to the composer; with `keep`, it joins what the box holds
		codeRefs: [], // { path, rel, start, end } selections queued for the next message
		quotes: [], // thread selections ("Add to chat") quoted under the next message
		// right panel; tabs are typed, keyed by `path` (browser/terminal later) —
		// editor tabs: { kind, path, name, content, error, loading, dirty }, content
		// being the last server-confirmed text (the editor owns unsaved edits);
		// sub-agent tabs: { kind: "subagent", path: the child's id, name: its description }
		workspace: { open: false, maximized: false, tabs: [], active: null, view: null },
		sidebarOpen: sidebarFromPrefs(),
		settingsOpen: false,
		settingsTab: null, // the settings dialog's tab, for a host that binds it; null is its first
		transcriptOpen: false,
		prefs,
		// agent presets: { id, name, tools, extensionTools, promptMode, prompt }
		presets: [].concat(readJSON(keys.presets, [])).filter(isPreset),
		titles: readJSON(keys.titles, {}),
	})

	watch(() => layout.narrow, () => (state.sidebarOpen = sidebarFromPrefs()))

	let stream = null
	let streamTask = null
	const modelChanges = new Map()
	let opening = 0 // keys the newest openSession: an older load of the same chat gives way
	let creating = null // { blank, session }: in-flight lazy session creation; a double-send shares it
	let sendCount = 0 // keys the bubbles waiting for the server to echo them
	// a sent picture's own file, by each id its bubble goes by (the composer's, then the stored copy's),
	// so the bubble shows it from the start rather than a chip while the stored copy loads. Only for a
	// client that can load that copy later, and dropped when the chat is left
	const sentPreviews = new Map()
	let queueCount = 0 // keys the queue's rows
	let lastRunEnd = null // the open session's latest run_ended reason
	// waiting messages, as { message, attachments, afterSeq }; a host's queue is on its server
	const queueKept = keptInTab(keys.queue, () => (options.queue ? [] : state.queued.map(waitingRecord)))
	// Flow's own steering the running turn has yet to read, kept like the queue: the daemon logs a steered
	// message only once it is read, so a reload would otherwise lose sight of it
	const steeringKept = keptInTab(keys.steering, () => (options.queue ? [] : state.conversation.steering.map(steeredRecord)))
	const answering = new Set() // keys of the steers whose call has not answered
	let lastRunEndSeq = 0 // of a run that did not pause
	// A host's own queue is the one shown, whichever session it is for: its list, less the steered messages the
	// running turn has read, then those it has not listed yet, so that nothing sent is out of sight on the way
	let hosted = [] // the host's list, as rows
	const onTheWay = reactive([]) // rows for messages sent from here that the host's list does not hold yet
	const since = new Map() // a listed key → the chat's latest seq when it was first seen waiting or steered from here
	const asBubbles = [] // sent from here into a turn of their own, so in the thread: { message, attachments, pending, key, answered, lists }, their listed key once known
	const readByTurn = new Set()
	const pressed = new Map() // a listed key Steer was pressed on → { answered, lists }, counted as for onTheWay
	if (options.queue) {
		watch(
			() => [options.queued?.value ?? [], options.queue.reads?.()],
			([items], [before] = []) => {
				if (items !== before) readHostQueue(items)
				else if (countList()) showHostQueue()
			},
			{ immediate: true },
		)
		watch(
			() => [
				state.sessionId,
				state.conversation.entries.length,
				state.conversation.steeredSeqs.length,
				state.conversation.pendingApproval,
			],
			showHostQueue,
		)
	}
	let loadingSkills = null // { key, promise }
	let loadedSkillsFor = null // key of the list in state.skills
	let toolsLoading = null // the /tools fetch in flight; a first send waits for it

	// The daemon's settings: the page starts from this browser's copy, then takes the daemon's,
	// except for a setting changed here since the two last agreed, which goes to the daemon
	// instead. A change is saved here at once and there a moment later.
	let agreed = readJSON(keys.synced, null) // what the daemon was last known to hold
	let settingsLoaded = false
	let settingsTimer = null
	let settingsSaving = Promise.resolve()

	function savePrefs() {
		localStorage.setItem(keys.prefs, JSON.stringify(changedPrefs()))
		queueSettings()
	}

	function changedPrefs() {
		return Object.fromEntries(Object.entries(state.prefs).filter(([key, value]) => !same(value, defaults[key])))
	}

	// a setting at its default goes as null, so every browser keeps following the default
	function currentSettings() {
		const current = Object.fromEntries(
			SYNCED_PREFS.map((key) => [key, same(state.prefs[key], defaults[key]) ? null : state.prefs[key]]),
		)
		current.presets = state.presets
		if (options.colorScheme) current.theme = options.colorScheme.colorScheme.value
		return current
	}

	async function loadSettings() {
		let saved
		try {
			saved = (await client.settings()).settings ?? {}
		} catch {
			return // an older daemon, or one whose policy keeps settings off: this browser's copy stands
		}
		const current = currentSettings()
		for (const [key, value] of Object.entries(saved)) {
			if (!(key in current) || (agreed && !same(current[key], agreed[key]))) continue
			if (key === "theme") {
				if (COLOR_SCHEMES.includes(value)) options.colorScheme.setColorScheme(value)
			} else if (key === "presets") {
				// a browser's first sync keeps its own presets beside the daemon's
				const theirs = [].concat(copy(value)).filter(isPreset)
				const mine = agreed ? [] : state.presets.filter((preset) => !theirs.some((their) => their.id === preset.id))
				state.presets = [...theirs, ...mine]
			} else state.prefs[key] = copy(value ?? defaults[key])
		}
		if (typeof state.prefs.customInstructions !== "string") state.prefs.customInstructions = ""
		state.prefs.chatFontWeight = chatFontWeight(state.prefs.chatFontWeight)
		agreed = saved
		settingsLoaded = true
		localStorage.setItem(keys.prefs, JSON.stringify(changedPrefs()))
		localStorage.setItem(keys.presets, JSON.stringify(state.presets))
		localStorage.setItem(keys.synced, JSON.stringify(agreed))
		saveSettings()
	}

	// a moment after a change; before the first load, the load sends it
	function queueSettings() {
		if (!settingsLoaded) return
		clearTimeout(settingsTimer)
		settingsTimer = setTimeout(saveSettings, 500)
	}

	// one save at a time, of what the daemon lacks; a failed one is sent again with the next
	// change, or by the next load
	function saveSettings() {
		settingsSaving = settingsSaving.then(async () => {
			const changed = Object.entries(currentSettings()).filter(([key, value]) => !same(value, agreed[key]))
			if (!changed.length) return
			const sent = copy(Object.fromEntries(changed))
			try {
				await client.updateSettings(sent)
			} catch {
				return
			}
			agreed = { ...agreed, ...sent }
			localStorage.setItem(keys.synced, JSON.stringify(agreed))
		})
	}

	// the theme used to live in prefs; frappe-ui's useColorScheme keeps it under "theme"
	if ("theme" in state.prefs) {
		if (!localStorage.getItem("theme")) localStorage.setItem("theme", state.prefs.theme)
		delete state.prefs.theme
		savePrefs()
	}

	function notify(message, kind = "info") {
		state.toast = { message, kind, at: Date.now() }
	}

	async function guard(work, { rethrow = false, quiet = false } = {}) {
		try {
			return await work()
		} catch (error) {
			if (!quiet) report(error)
			if (rethrow) throw error
			return null
		}
	}

	function report(error) {
		if (error instanceof FlowAPIError) notify(error.message, "error")
		else notify(String(error?.message ?? error), "error")
	}

	function rememberTitle(sid) {
		if (state.titles[sid]) return
		const title = conversationTitle(state.conversation)
		if (!title) return
		state.titles[sid] = title
		localStorage.setItem(keys.titles, JSON.stringify(state.titles))
	}

	function sessionTitle(info) {
		return (
			info.title ??
			state.titles[info.session_id] ??
			`${(info.cwd ?? "").split("/").filter(Boolean).pop() ?? __("session")} · ${info.session_id.slice(0, 8)}`
		)
	}

	// The list comes a page at a time: a refresh reloads the first page under the current
	// query, `more` appends the page past the last row shown, a new query starts over. A
	// host that lists everything at once reports no more. Only the newest request lands.
	let listRequest = 0
	let listQuery = "" // the newest request's query: the box's, even before its answer lands
	async function refreshSessions({ query = listQuery, more = false } = {}) {
		const own = ++listRequest
		listQuery = query
		const before = more ? state.sessions.at(-1)?.modified : undefined
		state.sessionsLoading = true
		const folders = more ? null : refreshFolders()
		let data
		try {
			if (!state.folders) await folders // the daemon makes them as it first lists them
			data = await guard(() => client.sessions({ query, before }))
			await folders // a row lands with the workspace it names
		} finally {
			if (own === listRequest) state.sessionsLoading = false
		}
		if (!data || own !== listRequest) return
		state.sessionQuery = query
		state.sessionsMore = !!data.more
		state.sessions = more ? [...state.sessions, ...data.sessions] : data.sessions
		// a new chat with no folder yet starts in the latest workspace
		const latest = latestFolder()
		if (!state.sessionId && !state.prefs.cwd && latest) setCwd(latest)
		// the open session's row mirrors its loaded detail: the live stream keeps that
		// newer than a list served before an event landed
		const open = state.sessions.find((info) => info.session_id === state.session?.session_id)
		if (open) {
			if (state.session.title != null) open.title = state.session.title
			if (state.session.state != null) open.state = state.session.state
		}
		// drop stored panel state for sessions deleted outside this UI — a session missing
		// from a partial list may just be on a later page
		if (query || state.sessionsMore) return
		const known = new Set(state.sessions.map((info) => info.session_id))
		const stale = Object.keys(workspaceBySession).filter((sid) => !known.has(sid))
		if (stale.length) {
			for (const sid of stale) delete workspaceBySession[sid]
			localStorage.setItem(keys.workspace, JSON.stringify(workspaceBySession))
		}
	}

	function loadMoreSessions() {
		if (state.sessionsMore && !state.sessionsLoading) return refreshSessions({ more: true })
	}

	// silent: an older daemon, or one whose policy keeps them off, leaves chats grouped by folder
	let foldersRequest = 0 // a change drops the lists still on their way: they may predate it
	async function refreshFolders() {
		if (typeof client.workspaces !== "function") return
		const own = ++foldersRequest
		let data
		try {
			data = await client.workspaces()
		} catch {
			return
		}
		if (own !== foldersRequest) return
		state.folders = data.workspaces
	}

	const isFolder = (path) => !!path && !!state.folders?.some((folder) => folder.path === path)

	// the workspace of the latest chat, else the one added last
	function latestFolder() {
		const latest = state.sessions.find((session) => isFolder(session.workspace))
		return latest?.workspace ?? state.folders?.at(-1)?.path ?? null
	}

	// a folder's name in the sidebar: its workspace's, else its own
	function folderName(path) {
		const name = state.folders?.find((folder) => folder.path === path)?.name
		return name ?? path.split(/[\\/]/).filter(Boolean).pop() ?? path
	}

	// an existing folder's workspace, added at once, with no chats yet; null where the daemon keeps none
	async function addFolder(path) {
		if (!state.folders) return null
		const data = await guard(() => client.addWorkspace(path))
		if (!data) return null
		foldersRequest++
		if (!isFolder(data.workspace.path)) state.folders = [...state.folders, data.workspace]
		return data.workspace
	}

	async function renameFolder(path, name) {
		const data = await guard(() => client.renameWorkspace(path, name))
		if (!data) return
		foldersRequest++
		state.folders = state.folders.map((folder) => (folder.path === path ? data.workspace : folder))
		notify(__("Workspace renamed"))
	}

	// it leaves the sidebar, its folder and chats stay: the chats are in no workspace now, and a new
	// chat about to start there moves to another
	async function removeFolder(path) {
		const ok = await guard(() => client.removeWorkspace(path))
		if (ok === null) return
		foldersRequest++
		state.folders = state.folders.filter((folder) => folder.path !== path)
		for (const session of state.sessions) if (session.workspace === path) session.workspace = null
		if (!state.sessionId && state.prefs.cwd === path) setCwd(latestFolder())
		notify(__("Workspace deleted"))
	}

	// Typing filters the loaded rows, which is exact only while every session is loaded;
	// past a full page the host searches instead, and clearing the box reloads the list.
	function searchSessions(query) {
		if (query === listQuery) return
		if (!listQuery && !state.sessionsMore) return
		return refreshSessions({ query })
	}

	// The palette's search past a full page: the host's matches by title, for a list of its
	// own, so the sidebar keeps the chats it shows. None while every chat is loaded.
	async function findSessions(query) {
		if (!state.sessionsMore) return []
		const data = await guard(() => client.sessions({ query }))
		return data?.sessions ?? []
	}

	// only the newest request lands, so an older answer can't end its loading or replace its list
	let modelsRequest = 0
	async function refreshModels() {
		const own = ++modelsRequest
		state.modelsLoading = true
		const data = await guard(() => client.models())
		if (own !== modelsRequest) return
		state.modelsLoading = false
		if (data) {
			state.models = data.models
			state.modelErrors = data.errors ?? []
		}
	}

	function refreshTools() {
		toolsLoading = loadTools()
		return toolsLoading
	}

	// silent: an older daemon has no /tools route, and the list is optional
	async function loadTools() {
		try {
			state.tools = (await client.tools()).tools
		} catch {
			state.tools = []
		}
	}

	function closeStream() {
		stream?.close()
		stream = null
		streamTask = null
	}

	function resetWorkspace() {
		state.workspace = { open: false, maximized: false, tabs: [], active: null, view: null }
	}

	// Open tabs and panel visibility survive refreshes and session switches:
	// persisted per session (paths only — unsaved edits are not kept).
	let workspaceBySession = readJSON(keys.workspace, {})

	function persistWorkspace() {
		const sid = state.sessionId
		if (!sid) return
		const ws = state.workspace
		if (ws.tabs.length || ws.open) {
			workspaceBySession[sid] = {
				open: ws.open,
				maximized: ws.maximized,
				active: ws.active,
				view: ws.view ?? null,
				tabs: ws.tabs
					// an ask opens again from its line
					.filter((t) => t.kind !== "ask")
					.map((t) => ({ kind: t.kind, path: t.path, diff: !!t.diff, since: t.since ?? null })),
			}
		} else {
			delete workspaceBySession[sid]
		}
		localStorage.setItem(keys.workspace, JSON.stringify(workspaceBySession))
	}

	function restoreWorkspace(sid) {
		const saved = workspaceBySession[sid]
		// corrupt storage must never break opening the session itself; tabs were
		// stored as plain paths before the diff flag existed
		const stored = (Array.isArray(saved?.tabs) ? saved.tabs : [])
			.map((tab) => (typeof tab === "string" ? { path: tab } : tab))
			.filter((tab) => tab && typeof tab.path === "string" && tab.path)
		if (!stored.length && !saved?.open) return
		const paths = stored.map((tab) => tab.path)
		// a narrow frame's panel covers the chat, so a chat opens on itself, with its tabs kept
		const open = !layout.narrow && (saved.open ?? true)
		state.workspace = {
			open,
			maximized: open && !!saved.maximized,
			view: ["files", "diff"].includes(saved.view) ? saved.view : null,
			tabs: stored.map(({ kind, path, diff, since }) =>
				kind === "subagent"
					? { kind, path, name: __("Sub-agent") } // named once the thread is loaded
					: {
							kind: "editor",
							path,
							name: path.split(/[\\/]/).filter(Boolean).pop() ?? path,
							content: null,
							original: null,
							error: null,
							loading: false,
							dirty: false,
							diff: !!diff,
							since: Number.isInteger(since) ? since : null,
						},
			),
			active: saved.active == null ? null : paths.includes(saved.active) ? saved.active : (paths[0] ?? null),
		}
	}

	// What this tab keeps of each session across a reload, `current` being the open one's; sessionStorage, so
	// other tabs don't send it too (a duplicated tab starts with a copy, though). The chats a page holds share
	// the key, so each replaces only what it took or wrote itself
	function keptInTab(key, current) {
		const left = reactive(new Map()) // session → records, of those not open
		const takes = ref(0)
		let touched = new Set()
		const stored = () => readJSON(key, {}, globalThis.sessionStorage)
		watch(
			() => JSON.stringify([state.sessionId, current(), [...left], takes.value]),
			() => {
				const all = stored()
				for (const sid of touched) delete all[sid]
				touched = new Set()
				for (const [sid, records] of [...left, [state.sessionId, current()]]) {
					if (!sid || !records.length) continue
					all[sid] = records
					touched.add(sid)
				}
				try {
					sessionStorage.setItem(key, JSON.stringify(all))
				} catch {
					// storage blocked: it still lasts until the page goes
				}
			},
		)
		const of = (sid) => left.get(sid) ?? stored()[sid] ?? []
		return {
			of,
			leave(sid, records) {
				touched.add(sid)
				left.set(sid, records)
			},
			take(sid) {
				const records = of(sid)
				touched.add(sid)
				takes.value++
				left.delete(sid)
				return records
			},
		}
	}

	// `quiet`: a chat the page reopened by itself, not one the user asked for, starts a new chat
	// without a word when it is gone
	async function openSession(sid, { sending = null, config = null, quiet = false } = {}) {
		// the chat that is open loads again, as after a rewind: a message sent since is still on its way
		sending ??= state.sessionId === sid ? state.conversation.sending.filter((item) => asBubbles.some((one) => one.pending.key === item.key)) : []
		const own = ++opening
		closeStream()
		// a same-session reload (rewind) keeps the open file tabs as they are, and a chat
		// just created (`config`) keeps the ones opened before its first message
		const switching = state.sessionId !== sid && !config
		if (switching) {
			resetWorkspace()
			dropSentPreviews()
		}
		swapQueue(sid)
		state.sessionId = sid
		if (switching) restoreWorkspace(sid)
		else if (config) persistWorkspace()
		// seed cwd/title from the session list so the header doesn't flash empty
		// while the full session loads; no session_id, so a list refresh doesn't take
		// the seed's display title for the session's own
		const listed = state.sessions.find((s) => s.session_id === sid)
		const known = listed ?? (config && { title: config.title, cwd: config.cwd })
		state.session = known
			? { title: known.title ?? state.titles[sid] ?? null, config: { cwd: known.cwd } }
			: null
		state.skills = []
		loadedSkillsFor = null
		state.conversation = initialConversation()
		leavePages()
		// a chat just created knows its model, and a list row's when the host vouches for it;
		// anything else waits for the load
		const changing = modelChanges.get(sid)
		state.conversation.model = changing?.model ?? config?.model ?? (options.listedModel ? listed?.model : null) ?? null
		state.conversation.reasoningEffort = changing?.reasoning_effort ?? null
		lastRunEnd = null
		// a message sent before this session existed is still in flight: its bubble
		// stays up instead of blinking out while the transcript loads
		state.conversation.sending = sending
		state.unopened = false
		state.loading = true
		while (modelChanges.has(sid)) await modelChanges.get(sid).promise
		if (state.sessionId !== sid || own !== opening) return
		const [info, catalog] = await Promise.all([
			guard(() => client.session(sid), { quiet }),
			options.skillsEnabled && typeof client.skills === "function"
				? client.skills(sid).catch((error) => ({ error }))
				: Promise.resolve({ skills: [] }),
		])
		if (state.sessionId !== sid || own !== opening) return
		// a chat that failed to load (gone, or not this user's) leaves a blank chat, not one
		// that can't send; its skills failed for the same reason, said once already
		if (!info) return notOpened()
		if (catalog.error) report(catalog.error)
		// Seed from the active branch, not a raw-log replay: the log also holds
		// rewind markers and abandoned rows, which must never enter the
		// transcript (a replayed rewind would trigger an endless reload loop).
		const seed = await guard(() => (paged() ? client.entriesPage(sid, Math.max(options.page, keptRuns.get(sid) ?? 0)) : client.entries(sid)))
		if (state.sessionId !== sid || own !== opening) return
		if (!seed) return notOpened()
		held = { from: seed.entries[0]?.seq ?? 0, runs: runsOf(seed.entries) }
		state.earlier = { more: Boolean(seed.earlier), loading: false }
		if (seed.skipped) addSkipped(state.conversation.usage, seed.skipped.usage, 1)
		if (seed.latest_seq > info.latest_seq) info.latest_seq = seed.latest_seq
		state.session = info
		// hydrate the restored active tab now that the session's cwd is known
		if (switching && state.workspace.open && state.workspace.active)
			selectFile(state.workspace.active)
		state.skills = catalog?.skills ?? []
		loadedSkillsFor = skillsKey()
		state.conversation.model = info.model
		state.conversation.reasoningEffort = info.reasoning_effort ?? null
		state.conversation.contextTokens = info.context_tokens ?? 0
		state.conversation.contextAt = info.context_at ?? null
		// the log's messages take down the bubbles they echo, never one that waits for this load
		const waiting = state.conversation.sending.filter((item) => item.waits)
		state.conversation.sending = state.conversation.sending.filter((item) => !item.waits)
		for (const entry of seed.entries) applyEvent(state.conversation, entry)
		state.conversation.sending.push(...waiting)
		// an older message of a rewound chat echoes none sent since: those stay up until the log has their own
		for (const one of asBubbles) {
			const held = (item) => item.key === one.pending.key
			if (!sending.some(held) || state.conversation.sending.some(held) || turnRead(one, one.after, new Map())) continue
			state.conversation.sending.push(one.pending)
		}
		const lastEnded = seed.entries.findLast((entry) => entry.type === "run_ended" && !entry.subagent_id)
		lastRunEnd = lastEnded?.reason ?? null
		lastRunEndSeq =
			seed.entries.findLast((entry) => entry.type === "run_ended" && !entry.subagent_id && entry.reason !== "paused")
				?.seq ?? 0
		restoreSteering(sid)
		syncSubagentTabs()
		// A trailing model_changed has no usage yet, so fall back to the selected
		// model's static limit from the session detail response.
		state.conversation.contextWindow ??= info.context_window ?? null
		state.prefs.lastSession = sid // restored on the next page load
		savePrefs()
		state.loading = false
		startStream(sid, seed.latest_seq)
		// a run that ran its course after the next waiting message was queued, while this chat
		// was closed or the page reloaded, still hands it a turn
		const next = !options.queue && state.queued[0]
		if (next && !state.conversation.running && ranItsCourse(lastRunEnd) && lastEnded.seq > next.afterSeq)
			void sendWaiting(next)
	}

	// ---- a chat opened by pages: the last runs first, the ones before on request (`options.page` is a page's runs)
	const paged = () => options.page > 0 && typeof client.entriesPage === "function"
	let held = { from: 0, runs: 0 } // the first row held, and the runs held
	// the pages of the chat left behind: no earlier turns to offer, no turn to show
	function leavePages() {
		held = { from: 0, runs: 0 }
		state.earlier = { more: false, loading: false }
		state.jump = null
	}
	const runsOf = (rows) => rows.filter((row) => row.type === "run_started" && !row.subagent_id).length
	const keptRuns = new Map() // chat → runs held while the reader was away from its end, so that coming back finds the place
	const addSkipped = (usage, spent, sign) => {
		usage.input += sign * (spent.input_tokens ?? 0)
		usage.output += sign * (spent.output_tokens ?? 0)
		usage.cacheRead += sign * (spent.cache_read_tokens ?? 0)
		usage.cacheWrite += sign * (spent.cache_write_tokens ?? 0)
		usage.cost += sign * (spent.cost ?? 0)
	}
	// Loads the runs before the ones held (`reach`: back to the run holding that row), as one change to the conversation, so
	// the thread is built again once. `arrives` is called just before they go in, while the thread still stands as the reader has
	// it: they may have scrolled since the rows were asked for. Resolves to whether rows came.
	async function loadEarlier({ reach = null, arrives = null } = {}) {
		const sid = state.sessionId
		if (!sid || !paged() || !state.earlier.more || state.earlier.loading || state.loading) return false
		state.earlier.loading = true
		const own = opening
		try {
			const page = await guard(() => client.entriesPage(sid, options.page, held.from, reach))
			if (!page || state.sessionId !== sid || own !== opening) return false
			const older = initialConversation()
			for (const entry of page.entries) applyEvent(older, entry)
			arrives?.()
			const now = state.conversation
			now.entries = [...older.entries, ...now.entries]
			now.runStart += older.entries.length
			now.requests = [...older.requests, ...now.requests]
			now.runOf = { ...older.runOf, ...now.runOf }
			now.approvalWaits = { ...older.approvalWaits, ...now.approvalWaits }
			now.endedRunOf = { ...older.endedRunOf, ...now.endedRunOf }
			now.steeredSeqs = [...older.steeredSeqs, ...now.steeredSeqs]
			for (const [id, child] of Object.entries(older.subagents)) {
				const there = now.subagents[id]
				if (!there) now.subagents[id] = child
				else {
					there.entries = [...child.entries, ...there.entries]
					there.requests = [...child.requests, ...there.requests]
				}
			}
			// the totals are of the whole chat, so they stay: what these rows hold was counted for them as left out
			held = { from: page.entries[0]?.seq ?? held.from, runs: held.runs + runsOf(page.entries) }
			state.earlier.more = Boolean(page.earlier)
			return page.entries.length > 0
		} finally {
			if (state.sessionId === sid) state.earlier.loading = false
		}
	}
	// Asks the thread to show a turn (`turn:<seq of its message>`): the thread lets go of its end at once, the turn's rows are loaded if
	// they are not held, and then the thread opens the turn and goes to it (`jump.ready`).
	async function showTurn(seq, { words = "" } = {}) {
		const sid = state.sessionId
		const n = (state.jump?.n ?? 0) + 1
		state.jump = { turn: `turn:${seq}`, seq, n, ready: false, words }
		while (sid === state.sessionId && state.earlier.more && seq < held.from) {
			// a page already coming (the reader's own scroll, the chat opening) is waited for, not skipped
			while (sid === state.sessionId && (state.earlier.loading || state.loading)) await new Promise((resolve) => setTimeout(resolve, 50))
			if (!(seq < held.from)) break
			const from = held.from
			await loadEarlier({ reach: seq })
			if (held.from === from) break
		}
		if (sid === state.sessionId && state.jump?.n === n) state.jump = { turn: `turn:${seq}`, seq, n, ready: true, words }
	}
	// Goes to the start of the chat: everything before what is held comes in one request, and the thread shows its first message
	async function showStart() {
		const sid = state.sessionId
		while (sid === state.sessionId && state.earlier.more) {
			while (sid === state.sessionId && (state.earlier.loading || state.loading)) await new Promise((resolve) => setTimeout(resolve, 50))
			const from = held.from
			await loadEarlier({ reach: 1 })
			if (held.from === from) break
		}
		const first = state.conversation.entries.find((entry) => entry.type === "user_message")
		if (first && sid === state.sessionId) await showTurn(first.seq)
	}
	// the thread says how far back it is held while its reader is away from the end
	const keepRuns = (sid, kept) => {
		if (sid !== state.sessionId) return
		if (kept) keptRuns.set(sid, held.runs)
		else keptRuns.delete(sid)
	}

	function notOpened() {
		if (!options.single) return startNewChat()
		state.unopened = true
		state.loading = false
	}

	// Resolves once the session has loaded: false when it could not be opened, or was left.
	function opened(sid) {
		return new Promise((resolve) => {
			const stop = watch(
				() => state.sessionId === sid && state.loading,
				(loading) => {
					if (loading) return
					resolve(state.sessionId === sid && !state.unopened)
					queueMicrotask(() => stop())
				},
				{ immediate: true, flush: "sync" },
			)
		})
	}

	function startStream(sid, since) {
		const own = (stream = client.stream(sid, since))
		streamTask = (async () => {
			try {
				for await (const event of own) {
					if (stream !== own || state.sessionId !== sid) return
					handleEvent(sid, event)
					if (state.conversation.needsReload) {
						// a live rewind retracted rows: re-seed from the new branch
						await openSession(sid)
						return
					}
				}
			} catch (error) {
				if (stream === own) notify(error.message, "error")
			} finally {
				// a stream closed by a reload of this same chat must not end that reload's loading
				if (stream === own && state.sessionId === sid) state.loading = false
			}
		})()
	}

	function handleEvent(sid, event) {
		if (event.type === "title_changed") {
			if (state.session) state.session.title = event.title
			const listed = state.sessions.find((info) => info.session_id === sid)
			if (listed) listed.title = event.title
			return
		}
		applyEvent(state.conversation, event)
		// an error witnessed live shows in full, in the thread it belongs to
		if (event.type === "run_error" && event.seq > (state.session?.latest_seq ?? 0)) {
			const thread = event.subagent_id ? state.conversation.subagents[event.subagent_id] : state.conversation
			thread.liveErrorSeqs.push(event.seq)
		}
		if (event.subagent_id) return // a sub-agent's rows change nothing below
		const changing = modelChanges.get(sid)
		if (event.type === "model_changed" && changing) {
			state.conversation.model = changing.model
			state.conversation.reasoningEffort = changing.reasoning_effort
		}
		if (event.type === "user_message") {
			const steered = state.conversation.steering.findIndex((item) => echoes(event, item))
			if (steered !== -1) state.conversation.steering.splice(steered, 1)
			rememberTitle(sid)
		}
		if (event.type === "run_ended") lastRunEnd = event.reason
		// the server discards steering it never consumed, and no echo will clear it: it waits in the queue
		// instead. One still on its way there is settled when its call answers
		if (event.type === "run_ended" && event.reason !== "paused") {
			lastRunEndSeq = event.seq
			requeueSteering(state.conversation.steering.filter((item) => item.accepted))
		}
		// a run that ran its course hands the next waiting message a turn of its own
		if (
			event.type === "run_ended" &&
			ranItsCourse(event.reason) &&
			event.seq > (state.session?.latest_seq ?? 0)
		) {
			if (state.queued.length && !options.queue) void sendWaiting(state.queued[0])
		}
		// only a live run boundary is picker activity, not replayed history
		if (
			(event.type === "run_started" || event.type === "run_ended") &&
			event.seq > (state.session?.latest_seq ?? 0)
		) {
			let sessionState = "running"
			if (event.type === "run_ended") sessionState = event.reason === "paused" ? "paused" : "idle"
			recordRunBoundary(sid, sessionState)
		}
	}

	// A run boundary is the open session's newest activity: its row takes the new state
	// and the top of the picker. A session the picker doesn't list yet (the daemon lists
	// one from its first durable row) is fetched instead.
	function recordRunBoundary(sid, sessionState) {
		if (state.session) state.session.state = sessionState
		const row = state.sessions.find((info) => info.session_id === sid)
		if (!row) {
			refreshSessions()
			return
		}
		row.state = sessionState
		state.sessions = [row, ...state.sessions.filter((info) => info.session_id !== sid)]
	}

	// Reset to the blank "new chat" state, in the caller's folder or newChatCwd's.
	// No server call — send() creates it lazily.
	function keepPreviews(items, ids = items.map((item) => item.id ?? item.key)) {
		if (typeof client.attachmentBlob !== "function") return
		items.forEach((item, i) => {
			if (item.kind === "image" && item.file && ids[i] && !sentPreviews.has(ids[i]))
				sentPreviews.set(ids[i], URL.createObjectURL(item.file))
		})
	}

	function dropSentPreviews() {
		for (const url of sentPreviews.values()) URL.revokeObjectURL(url)
		sentPreviews.clear()
	}

	function startNewChat({ cwd = null } = {}) {
		const nextCwd = cwd ?? newChatCwd()
		closeStream()
		resetWorkspace()
		dropSentPreviews()
		swapQueue(null)
		state.sessionId = null
		state.session = null
		state.loading = false // a session still opening is dropped
		state.skills = []
		state.conversation = initialConversation()
		leavePages()
		loadedSkillsFor = null
		state.prefs.lastSession = null
		state.prefs.cwd = nextCwd
		savePrefs()
	}

	// a new chat keeps its folder; else the open chat's, and where the daemon keeps workspaces
	// only one of theirs: the open chat's, the last one used, else the latest
	function newChatCwd() {
		if (!state.sessionId && state.prefs.cwd) return state.prefs.cwd
		const listed = state.sessions.find((session) => session.session_id === state.sessionId)
		const open = state.session?.config?.cwd ?? listed?.cwd
		if (!state.folders) return open ?? state.prefs.cwd
		return [listed?.workspace, open, state.prefs.cwd].find(isFolder) ?? latestFolder()
	}

	async function newSession({ cwd = null, model = null, sending = [] } = {}) {
		const blank = state.conversation // the chat this one is created from
		await toolsLoading // the Default preset's picks need the tool list to build on
		const preset = activePreset()
		const picked = preset ?? defaultPreset()
		const config = {
			...approvalConfig(state.prefs.mode),
			suggest_replies: true,
		}
		if (state.prefs.smallModel) config.small_model = { model: state.prefs.smallModel }
		if (state.prefs.webSearch) config.web_search = state.prefs.webSearch
		if (picked?.tools) config.tools = picked.tools
		if (picked?.extensionTools) config.extension_tools = picked.extensionTools
		if (preset) config.preset = preset.id // the chat keeps it, for the settings tab
		const prompt = preset?.prompt?.trim() ?? ""
		if (prompt && preset.promptMode === "replace") config.system_preamble = prompt
		const suffix = [preset?.promptMode === "append" ? prompt : "", state.prefs.customInstructions.trim()]
			.filter(Boolean)
			.join("\n\n")
		if (suffix) config.system_suffix = suffix
		const useCwd = cwd ?? state.prefs.cwd
		if (useCwd) config.cwd = useCwd
		const useModel = model ?? state.prefs.lastModel
		if (useModel) config.model = useModel
		const data = await guard(() => client.createSession(config), { rethrow: false })
		if (!data) return null
		const effort = state.prefs.lastEffort
		if (effort) {
			await guard(() =>
				client.setModel(data.session_id, {
					// the model the chat was made with: a host may refuse one it no longer offers
					model: data.config.model ?? useModel,
					reasoning_effort: effort === "default" ? null : effort,
				}),
			)
		}
		await refreshSessions()
		// a user who opened another chat meanwhile stays there
		if (state.conversation === blank) await openSession(data.session_id, { sending, config: data.config })
		return data.session_id
	}

	// state.skills belongs to a live session, or to the folder a new chat would use
	function skillsKey() {
		return state.sessionId ? `session:${state.sessionId}` : `cwd:${state.prefs.cwd ?? ""}`
	}

	// `force` refetches after a skill is written or deleted.
	async function loadSkills({ force = false } = {}) {
		if (!options.skillsEnabled) return
		const sid = state.sessionId
		// a chat still opening loads its own, and says once why it can't open; a forced
		// refetch still runs, for a skill that changed meanwhile
		if (sid && state.loading && !force) return
		const cwd = state.prefs.cwd
		// a live session reports what it can invoke; before one exists, preview the folder
		const fetcher = sid ? client.skills : client.previewSkills
		if (typeof fetcher !== "function") return
		const fetchSkills = sid
			? () => client.skills(sid)
			: () => client.previewSkills(cwd ? { cwd } : {})
		const key = skillsKey()
		if (force) loadedSkillsFor = null
		else if (loadedSkillsFor === key) return
		const pending =
			!force && loadingSkills?.key === key ? loadingSkills.promise : guard(fetchSkills)
		loadingSkills = { key, promise: pending }
		try {
			const catalog = await pending
			// a forced refetch supersedes an older request for the same key
			if (loadingSkills?.promise === pending && skillsKey() === key && catalog) {
				state.skills = catalog.skills ?? []
				loadedSkillsFor = key
			}
		} finally {
			if (loadingSkills?.promise === pending) loadingSkills = null
			// the session or folder changed while this was in flight; load the new one
			if (skillsKey() !== key) void loadSkills()
		}
	}

	// what the composer says of its model when the host runs only the models it lists
	// (options.onlyListedModels) and this one isn't among them
	function modelWarning() {
		const model = state.conversation.model ?? (state.loading ? null : state.prefs.lastModel)
		if (!options.onlyListedModels || !model || !state.models.length) return null
		if (state.models.some((item) => item.name === model)) return null
		return __("{0} isn't available to you. Pick a different model.", [modelTitle(model, state.models)])
	}

	// `mode`, for words sent during a turn: "queue" or "steer"; without one, as the host's `steers` says
	async function send(text, attachments = [], mode = null, literal = false) {
		const message = literal ? text : text.trim()
		if (!message.trim() && !attachments.length) return false
		// uploads and @-mentions stage through separate endpoints that each cap at
		// MAX_ATTACHMENTS; only their sum rides the run, so check it before staging
		// anything — otherwise both succeed and the run is rejected as oversized.
		if (attachments.length > options.maxAttachments) {
			notify(__("A message can carry at most {0} attachments.", [options.maxAttachments]), "error")
			return false
		}
		// the one conversation is still opening, or could not be: the message waits for it, its bubble
		// up, since only the loaded chat says whether a run or an ask is going on. It goes back to the
		// box if the chat does not open, or opens on an ask the user had not seen
		if (options.single && state.sessionId && (state.loading || state.unopened)) {
			const sid = state.sessionId
			if (state.unopened) void openSession(sid, { quiet: true })
			const pending = { key: `sending:${++sendCount}`, entry: userEntry(message, attachments), waits: true }
			state.conversation.sending.push(pending)
			const ready = await opened(sid)
			state.conversation.sending = state.conversation.sending.filter((item) => item.key !== pending.key)
			if (!ready || state.conversation.pendingApproval) return false
		}
		// a paused run refuses every message until its approval is answered, so say that
		// here instead of sending one and handing the text back with an error
		if (state.conversation.pendingApproval) {
			notify(__("Answer the approval before sending another message."), "error")
			return false
		}
		// A run going, or about to start with a message still on its way, holds the next
		// message in the queue until it ends, or until the user steers it in. Its files go
		// up first, so the queue holds only ids and outlives a reload.
		const busy = () => state.conversation.running || state.conversation.sending.some((item) => !item.waits)
		if (!state.sessionId || !busy()) return sendNow(message, attachments)
		// a compaction takes no steering
		const steer = !state.conversation.compacting && (mode ? mode === "steer" : Boolean(options.steers))
		// the host's server holds it, so that no tab or restart loses it or sends it twice
		if (options.queue) return sendToHost(state.sessionId, message, attachments, steer ? "steer" : "queue")
		const sid = state.sessionId
		const afterSeq = state.conversation.latestSeq
		const staged = await stageAttachments(sid, attachments)
		if (!staged) return false
		if (state.sessionId !== sid) {
			// the user moved on while the files went up: it waits with its own session
			const held = { message, attachments: staged.attachments, afterSeq }
			queueKept.leave(sid, [...queueKept.of(sid), held])
			return true
		}
		// the run may have ended while the files went up: if on its own, the message goes now,
		// unless others wait ahead of it; after a stop, it waits with them
		if (!busy() && !state.queued.length && ranItsCourse(lastRunEnd))
			return sendNow(message, staged.attachments)
		const item = queueItem(message, staged.attachments, afterSeq)
		state.queued.push(item)
		if (steer) await sendQueued(item)
		return true
	}

	async function sendToHost(sid, message, attachments, mode) {
		const staged = await stageAttachments(sid, attachments)
		if (!staged) return false
		const ids = staged.attachments.map((item) => item.id)
		const row = awaitHost(sid, message, staged.attachments, mode === "steer", state.conversation.latestSeq)
		const sent = await guard(() => options.queue.send(sid, message, ids, mode))
		// a steered one stays until the host lists it or the turn reads it: there is nowhere else to see it
		if (sent && (sent.status === "steered" || (mode === "steer" && sent.status !== "queued"))) {
			Object.assign(row, { steering: true, answered: true })
			return true
		}
		forget(row)
		if (sent) return true
		if (staged.created.length) await client.cleanupAttachments(sid, staged.created).catch(() => {})
		return false
	}

	// a row for a message the host has yet to list
	function awaitHost(sid, message, attachments, steering, after) {
		const at = onTheWay.push({
			...queueItem(message, attachments, 0),
			key: `sending-to-host:${++sendCount}`,
			sendDisabled: true,
			pending: true,
			steering,
			sid,
			after,
			answered: false,
			lists: 0, // the host's lists since its answer that left it out
		})
		showHostQueue()
		return onTheWay[at - 1]
	}

	function forget(row) {
		const at = onTheWay.indexOf(row)
		if (at >= 0) onTheWay.splice(at, 1)
		showHostQueue()
	}

	function sameMessage(row, message, attachments) {
		if (message) return row.message === message
		return !row.message && sameFiles(row.attachments.map((item) => item.id), attachments.map((item) => item.id))
	}

	function readHostQueue(items) {
		hosted = items.map((item) => ({
			...queueItem(item.message, item.attachments ?? [], 0),
			key: item.key,
			...(item.updating ? { sendDisabled: true } : {}),
			...(item.steering ? { steering: true } : {}),
			...(item.waits == null ? {} : { waits: item.waits }),
		}))
		for (const row of hosted) {
			if (since.has(row.key)) continue
			const mine = onTheWay.findIndex((one) => sameMessage(one, row.message, row.attachments))
			// one sent as a bubble, which the host lists until its turn has it; not the same words sent again to wait
			const bubble = mine < 0 && asBubbles.find((one) => !one.key && sameMessage(one, row.message, row.attachments))
			if (bubble) bubble.key = row.key
			// null: not known from here, as after a reload
			since.set(row.key, mine >= 0 ? onTheWay[mine].after : row.steering ? null : state.conversation.latestSeq || null)
			if (mine >= 0) onTheWay.splice(mine, 1)
		}
		// it starts no turn after all, as after a stop: from the thread to the list
		for (const one of [...asBubbles]) {
			if (!one.answered || !hosted.some((row) => row.key === one.key && row.waits)) continue
			asBubbles.splice(asBubbles.indexOf(one), 1)
			unsend(one.pending)
		}
		countList()
		showHostQueue()
	}

	// One more list of the host's, equal to the last or not. The second after its answer cannot be a read that began
	// before it: what is in neither has gone. Says whether anything went.
	function countList() {
		const gone = (one) => one.answered && ++one.lists > 1
		let went = false
		for (let i = onTheWay.length - 1; i >= 0; i--) if (gone(onTheWay[i])) went = !!onTheWay.splice(i, 1)
		for (const [key, press] of pressed) if (gone(press)) went = pressed.delete(key)
		// one listed as on its way is not gone, however long the host takes to begin its turn
		const comes = (one) => hosted.some((row) => row.key === one.key && row.waits === false)
		for (let i = asBubbles.length - 1; i >= 0; i--) if (!comes(asBubbles[i]) && gone(asBubbles[i])) went = !!asBubbles.splice(i, 1)
		return went
	}

	function showHostQueue() {
		const used = new Map() // the words of each of the turn's messages not yet matched to a row
		// nothing is steered into a turn that waits on a card
		if (state.conversation.pendingApproval) pressed.clear()
		const rows = hosted.map((row) => (pressed.has(row.key) ? { ...row, steering: true } : row))
		const listed = rows.filter((row) => {
			if (!row.steering) return !asBubbles.some((one) => one.key === row.key)
			if (turnRead(row, since.get(row.key), used)) readByTurn.add(row.key)
			return !readByTurn.has(row.key)
		})
		for (let i = 0; i < onTheWay.length; i++) if (turnRead(onTheWay[i], onTheWay[i].after, used)) onTheWay.splice(i--, 1)
		state.queued = [...listed, ...onTheWay.filter((row) => row.sid === state.sessionId)]
	}

	// whether the latest turn has read a message: one of its user messages after `after` (where that is not known, one
	// steered into it) holds these words as lines of their own, several that waited going in together
	function turnRead(row, after, used) {
		const { entries, runStart, steeredSeqs } = state.conversation
		const words = normalizeSkillCommand(row.message) ?? row.message
		return entries.slice(runStart).some((entry) => {
			if (entry.type !== "user_message") return false
			if (after == null ? !steeredSeqs.includes(entry.seq) : !(entry.seq > after)) return false
			if (!words) {
				const held = attachmentIdsOf(entry)
				return !used.has(entry.seq) && row.attachments.every((item) => held.includes(item.id)) && !!used.set(entry.seq, "")
			}
			const text = used.get(entry.seq) ?? `\n${sentText(entry)}\n`
			const at = text.indexOf(`\n${words}\n`)
			if (at < 0) return false
			used.set(entry.seq, text.slice(0, at) + text.slice(at + words.length + 1))
			return true
		})
	}

	// Opens the next turn, its bubble up before the first round trip: creating the
	// session, searching memory and reaching the daemon happen behind it.
	async function sendNow(message, attachments) {
		keepPreviews(attachments)
		const pending = { key: `sending:${++sendCount}`, entry: userEntry(message, attachments) }
		state.conversation.sending.push(pending)
		// a stop pressed before the answer waits for it
		pending.answered = deliver(message, attachments, pending, null)
		const sent = await pending.answered
		// nothing was sent, so nothing will echo it back: take it down again
		if (!sent) unsend(pending)
		return sent
	}

	// the queue's button: steer a waiting message into the running turn, or send it now
	// when no run is going (a stopped or failed run leaves its queue waiting)
	async function sendQueued(item) {
		if (!state.queued.includes(item)) return
		// the host steers it into the turn going, or ends one that waits on a card, or just sends it
		if (options.queue) {
			since.set(item.key, state.conversation.latestSeq || null)
			// as its button reads: "Send now" over a card of this turn's own, a sub-agent's leaves it steerable
			const mode = state.conversation.pendingApproval ? "now" : "steer"
			if (mode === "now" || !state.conversation.running)
				return void (await guard(() => options.queue.sendNow(item.key, mode)))
			const press = { answered: false, lists: 0 }
			pressed.set(item.key, press)
			showHostQueue()
			const taken = await guard(async () => {
				await options.queue.sendNow(item.key, mode)
				return true
			})
			if (taken) press.answered = true
			else {
				pressed.delete(item.key)
				readByTurn.delete(item.key)
				showHostQueue()
			}
			return
		}
		if (state.conversation.pendingApproval) {
			notify(__("Answer the approval before sending another message."), "error")
			return
		}
		if (!state.conversation.running) return sendWaiting(item)
		// its bubble goes below the turn at once; one that fails to send waits again
		const sid = state.sessionId
		const at = state.queued.indexOf(item)
		unqueue(item)
		const steered = steeringBubble(item.message, item.attachments, [], state.conversation.latestSeq)
		state.conversation.steering.push(steered)
		answering.add(steered.key)
		const pending = { key: `sending:${++sendCount}`, entry: steered.entry }
		const sent = await deliver(item.message, item.attachments, pending, steered)
		answering.delete(steered.key)
		if (sent) return
		dropSteered(sid, steered)
		requeue(sid, item, at)
	}

	// a waiting message opens a turn of its own; one that fails to send waits again
	async function sendWaiting(item) {
		const sid = state.sessionId
		const at = state.queued.indexOf(item)
		unqueue(item)
		if (!(await sendNow(item.message, item.attachments))) requeue(sid, item, at)
	}

	// back where it waited, in its own session's queue even if another is open now
	function requeue(sid, item, at) {
		if (state.sessionId === sid) state.queued.splice(at, 0, item)
		else queueKept.leave(sid, queueKept.of(sid).toSpliced(at, 0, waitingRecord(item)))
	}

	// A waiting message taken back drops what was staged for it; the server keeps any file
	// an earlier message holds.
	async function removeQueued(item) {
		if (!state.queued.includes(item)) return
		if (options.queue && !(await guard(() => options.queue.remove(item.key)))) return
		unqueue(item)
		const ids = item.attachments.map((attachment) => attachment.id)
		if (ids.length) void client.cleanupAttachments(state.sessionId, ids).catch(() => {})
	}

	// A waiting message in other words: false when it could not be changed, as when the turn took it
	async function changeQueued(item, text, literal = false) {
		const message = literal ? text : text.trim()
		if (!state.queued.includes(item) || !message.trim() || message === item.message) return true
		if (options.queue && !(await guard(() => options.queue.change(item.key, message)))) return false
		Object.assign(item, { message, label: message })
		return true
	}

	// A row of the composer's queue: a message waiting for the run to end. `afterSeq` is how
	// far the chat had got when it was queued; only a run that ends past it hands it a turn.
	function queueItem(message, attachments, afterSeq) {
		return {
			key: `queued:${++queueCount}`,
			message,
			attachments,
			afterSeq,
			label: message || __("{0} attachment(s)", [attachments.length]),
		}
	}

	// A steered message's bubble, until the server's echo, matched on `text` and
	// `attachmentIds`, shows the turn took it.
	function steeringBubble(message, attachments, attachmentIds, after, key = `steering:${Date.now()}:${++sendCount}`) {
		return {
			key,
			entry: userEntry(message, attachments),
			text: normalizeSkillCommand(message) ?? message,
			attachmentIds,
			message,
			attachments,
			after, // the chat's latest seq when it was steered
			accepted: false, // the server has said it steered it
		}
	}

	function steeredRecord({ key, message, attachments, attachmentIds, after }) {
		return { key, message, attachments: attachments.map(({ id, name, kind }) => ({ id, name, kind })), attachmentIds, after }
	}

	function attachmentIdsOf(entry) {
		const blocks = Array.isArray(entry.content) ? entry.content : []
		return blocks.filter((block) => block.type === "attachment").map((block) => block.id)
	}

	// a logged message's words as they were typed
	function sentText(entry) {
		const text = Array.isArray(entry.content)
			? entry.content
					.filter((block) => block.type === "text")
					.map((block) => block.text)
					.join("")
			: entry.content
		return skillCommand(entry) ?? text
	}

	// by name too: after a reload, /flow's echo can't name the File a message was sent as
	function echoes(entry, item) {
		if (item.text !== sentText(entry)) return false
		return (
			sameFiles(item.attachmentIds, attachmentIdsOf(entry)) ||
			sameFiles(attachmentNames(item.entry.content), attachmentNames(entry.content))
		)
	}

	// steering the server dropped unread waits at the head of the queue, to go next or be taken back
	function requeueSteering(bubbles) {
		if (!bubbles.length) return
		for (const bubble of bubbles) unsteer(bubble)
		state.queued.unshift(...bubbles.map((item) => queueItem(item.message, item.attachments, item.after)))
	}

	// after a reload or a switch back: what the thread does not hold shows again, or waits
	function restoreSteering(sid) {
		const read = new Set()
		for (const record of steeringKept.take(sid)) {
			const item = steeringBubble(record.message, record.attachments, record.attachmentIds, record.after, record.key)
			item.accepted = !answering.has(item.key) // else its own call settles it
			const echo = state.conversation.entries.find(
				(entry) => entry.type === "user_message" && entry.seq > item.after && !read.has(entry.seq) && echoes(entry, item),
			)
			if (echo) read.add(echo.seq)
			else state.conversation.steering.push(item)
		}
		const over = !(state.conversation.running || state.conversation.pendingApproval)
		const dropped = state.conversation.steering.filter((item) => item.accepted && (over || lastRunEndSeq > item.after))
		// with no turn going, not sent on its own here: the run that might have read it may be older than the rows held
		if (over) for (const item of dropped) item.after = state.conversation.latestSeq
		requeueSteering(dropped)
	}

	// a steer that turned out to be none: off the thread, and out of what is kept of a chat that was left
	function dropSteered(sid, { key }) {
		if (state.sessionId === sid && !state.loading) return unsteer(state.conversation.steering.find((item) => item.key === key))
		const kept = steeringKept.of(sid)
		if (kept.some((record) => record.key === key)) steeringKept.leave(sid, kept.filter((record) => record.key !== key))
	}

	// what a waiting message keeps while its session is closed, or across a reload
	function waitingRecord({ message, attachments, afterSeq }) {
		return { message, attachments, afterSeq }
	}

	// a session's waiting messages wait with it while another is open; steering is the
	// server's, and the transcript shows it once the turn takes it
	function swapQueue(sid) {
		if (options.queue) return
		// a chat still loading has not taken its steering back yet
		if (state.sessionId && !state.loading)
			steeringKept.leave(state.sessionId, state.conversation.steering.map(steeredRecord))
		if (state.sessionId) queueKept.leave(state.sessionId, state.queued.map(waitingRecord))
		state.queued = (sid ? queueKept.take(sid) : []).map((held) => queueItem(held.message, held.attachments, held.afterSeq))
	}

	function unqueue(item) {
		const at = item ? state.queued.indexOf(item) : -1
		if (at >= 0) state.queued.splice(at, 1)
	}

	function unsteer(steered) {
		const at = state.conversation.steering.indexOf(steered)
		if (at >= 0) state.conversation.steering.splice(at, 1)
	}

	function unsend(pending) {
		const at = state.conversation.sending.indexOf(pending)
		if (at >= 0) state.conversation.sending.splice(at, 1)
	}

	// what a sent message looks like until the server has one of its own
	function userEntry(message, attachments) {
		const blocks = attachments.map((item) => ({
			type: "attachment",
			id: item.id ?? item.key,
			name: item.name,
			kind: item.kind,
		}))
		return { type: "user_message", content: [{ type: "text", text: message }, ...blocks], ts: Date.now() / 1000 }
	}

	// the round trips the bubble hides: the session, the attachments, the run
	async function deliver(message, attachments, pending, steered) {
		let sid = state.sessionId
		const from = state.conversation.latestSeq // of this chat, whatever is open once its files are up
		const created = !sid
		if (created) {
			if (options.single) return false
			if (options.requireCwd && !state.prefs.cwd) {
				notify(__("Choose a project folder before sending a message."), "error")
				return false
			}
			// only from the same blank chat: one opened since makes a chat of its own
			if (creating?.blank !== state.conversation)
				creating = { blank: state.conversation, session: newSession({ sending: state.conversation.sending }) }
			const own = creating
			try {
				// the chat created for it, even if the user has opened another since
				sid = await own.session
				if (!sid) return false
			} finally {
				if (creating === own) creating = null
			}
		}
		while (modelChanges.has(sid)) await modelChanges.get(sid).promise
		const staged = await stageAttachments(sid, attachments)
		if (!staged) return false
		const attachmentIds = staged.attachments.map((item) => item.id)
		let admitted = false
		try {
			// the echo that clears a steered message is matched on the attachments that rode
			// with it, and the turn can consume it before this call answers
			if (steered) steered.attachmentIds = attachmentIds
			const seen = state.conversation.entries.length
			const after = state.conversation.latestSeq
			const listedBefore = options.queue ? new Set(since.keys()) : null
			while (modelChanges.has(sid)) await modelChanges.get(sid).promise
			const thread = state.conversation
			const bubble = { message, attachments: staged.attachments, pending, after, key: null, answered: false, lists: 0 }
			if (options.queue && !steered) asBubbles.push(bubble)
			const result = await guard(() =>
				options.queue ? options.queue.send(sid, message, attachmentIds, "queue") : client.run(sid, message, attachmentIds),
			)
			if (result?.key) bubble.key = pending.message = result.key
			if (result?.status === "started") bubble.answered = true
			else if (asBubbles.includes(bubble)) {
				asBubbles.splice(asBubbles.indexOf(bubble), 1)
				showHostQueue() // no turn of its own: it waits where the host lists it
			}
			if (!result) return false
			admitted = true
			// a turn that began meanwhile, in another tab or by the page's own work: it waits, or the host steered it in
			if (result.status === "queued" || (options.queue && result.status === "steered")) {
				unsend(pending)
				if (result.status === "queued") return true
				const listed = hosted.some((row) => !listedBefore.has(row.key) && sameMessage(row, message, staged.attachments))
				if (!listed) awaitHost(sid, message, staged.attachments, true, after).answered = true
				return true
			}
			if (state.sessionId !== sid) {
				// the user left the chat this message created before it ran: list it for them
				if (created) void refreshSessions()
			}
			// the server decides which it was; a client that guessed wrong moves it now
			if (result.status === "steered") {
				if (steered) {
					// none in a chat that was left: what is kept of it holds the bubble until it is read again
					const bubble = state.conversation.steering.find((item) => item.key === steered.key)
					if (bubble) accept(bubble, result.from_seq)
				} else {
					const bubble = steeringBubble(message, staged.attachments, attachmentIds, result.from_seq ?? from)
					if (state.sessionId === sid && !state.loading) {
						// it waits below the turn, unless the turn took it while this call answered
						const taken =
							state.conversation === thread
								? !thread.sending.includes(pending)
								: state.conversation.entries.some(
										(entry) => entry.type === "user_message" && entry.seq > from && echoes(entry, bubble),
									)
						unsend(pending)
						if (taken) return true
						state.conversation.steering.push(bubble)
						accept(bubble, result.from_seq)
					} else {
						// left while this call answered: settled when the chat is read again
						steeringKept.leave(sid, [...steeringKept.of(sid), steeredRecord(bubble)])
					}
				}
			} else if (steered) {
				dropSteered(sid, steered)
				// it opened a turn of its own, so it needs its bubble — unless the echo
				// arrived while this call was answering and drew one already
				const echoed = state.conversation.entries
					.slice(seen)
					.some((entry) => entry.type === "user_message")
				if (state.sessionId === sid && !echoed) state.conversation.sending.push(pending)
			}
			return true
		} finally {
			if (!admitted && staged.created.length) {
				// A claimed attachment is retained if the run reached the daemon but its
				// response was lost; only genuinely unclaimed staging data is removed.
				await client.cleanupAttachments(sid, staged.created).catch(() => {})
			}
		}
	}

	// The server has said it steered it. `from` is the log's row the steer followed, which a Frappe site
	// does not say: there a run that ended during the call, none going now, was the one
	function accept(bubble, from) {
		bubble.accepted = true
		bubble.after = from ?? bubble.after
		if (!(lastRunEndSeq > bubble.after) || (from == null && state.conversation.running)) return
		// the turn it went into ended before this answer: the server dropped it unread
		requeueSteering([bubble])
		if (ranItsCourse(lastRunEnd) && !state.conversation.running) void sendWaiting(state.queued[0])
	}

	// Uploads and @-mentions staged on the server, so a message names every attachment by
	// id: { attachments: [{ id, name, kind }], created: ids staged by this call }, or null
	// when one failed (the guard has said why, and nothing staged here is left behind).
	async function stageAttachments(sid, attachments) {
		const uploading = attachments.filter((item) => item.file && !item.id)
		const uploads = uploading.map((item) => item.file)
		const mentionPaths = attachments.filter((item) => item.mentionPath).map((item) => item.mentionPath)
		// independent sources — resolve concurrently rather than paying two round trips
		const [uploaded, attached] = await Promise.all([
			uploads.length ? guard(() => client.uploadAttachments(sid, uploads)) : null,
			mentionPaths.length ? guard(() => client.attachFiles(sid, mentionPaths)) : null,
		])
		const created = [uploaded, attached].flatMap((resolved) => resolved?.attachments ?? [])
		if ((uploads.length && !uploaded) || (mentionPaths.length && !attached)) {
			if (created.length) await client.cleanupAttachments(sid, created.map((item) => item.id)).catch(() => {})
			return null
		}
		// the server answers uploads in the order they went
		keepPreviews(attachments.filter((item) => item.id))
		keepPreviews(uploading, (uploaded?.attachments ?? []).map((item) => item.id))
		return {
			attachments: [...attachments.filter((item) => item.id), ...created].map(({ id, name, kind }) => ({ id, name, kind })),
			created: created.map((item) => item.id),
		}
	}

	// Approval answers: "Approve" | "Deny" | free text. Resume fires once every
	// undecided call in the batch has an answer (the server validates exactness).
	// A deny stops the run, so it settles the batch: undecided calls deny with it
	// (explicit answers stand, matching the server's approve-then-halt order).
	async function answerApproval(callId, answer, pending = approvalToAnswer(state.conversation)) {
		if (!pending) return
		pending.answers[callId] = answer
		if (answer === "Deny") {
			for (const call of pending.calls) {
				if (!(call.id in pending.answers)) pending.answers[call.id] = "Deny"
			}
		}
		const undecided = pending.calls.filter((c) => !(c.id in pending.answers))
		if (undecided.length > 0) return
		const answers = { ...pending.answers }
		const result = await guard(() => client.resume(state.sessionId, pending.seq, answers))
		// a failed resume must not strand the batch as "Answered" — reopen it
		if (result === null) pending.answers = {}
	}

	const stopping = new Map() // a host's stops on their way, by session

	async function abort() {
		if (!state.sessionId) return
		// waiting messages stay for the user, and so does steering the turn has not read, once it has ended
		if (!options.queue) return void (await guard(() => client.abort(state.sessionId)))
		const sid = state.sessionId
		// asked again before it has answered, it is the same stop: its words come back once
		if (!stopping.has(sid)) stopping.set(sid, stopOnHost(sid).finally(() => stopping.delete(sid)))
		return stopping.get(sid)
	}

	async function stopOnHost(sid) {
		// the turn that shows as working now, though another may go when the host hears of it
		const { running, startedRun, sending } = state.conversation
		const pending = running ? null : sending.findLast((item) => !item.waits)
		if (pending && !(await pending.answered)) return // it did not go: its words are in the box again
		const turn = pending?.message ? { message: pending.message } : running && startedRun ? { run: startedRun } : undefined
		// asked again while the host does not answer, as when it restarts: only its answer carries the words back
		let stopped = null
		for (const wait of [1000, 2000, 4000, 8000, 16000, 0]) {
			try {
				stopped = await options.queue.stop(sid, turn)
				break
			} catch (error) {
				if (!wait) report(error)
				else await new Promise((resolve) => setTimeout(resolve, wait))
			}
		}
		const draft = stopped?.draft
		if ((draft?.text || draft?.attachments?.length) && state.sessionId === sid) setDraft({ ...draft, keep: true })
	}

	async function cancelPending() {
		if (!state.sessionId) return
		await guard(() => client.cancelPending(state.sessionId))
		// the steering that waited on the card went with it
		if (!options.queue && !state.conversation.running)
			requeueSteering(state.conversation.steering.filter((item) => item.accepted))
	}

	async function compact() {
		if (!state.sessionId) return
		// a compaction takes no steering, and its run starts before the compaction does; while
		// a run goes the server refuses one, so nothing changes until it says so
		const conversation = state.conversation
		if (!conversation.running) conversation.compacting = "manual"
		const result = await guard(() => client.compact(state.sessionId))
		if (result === null && conversation.compacting === "manual") conversation.compacting = false
	}

	async function reloadExtensions() {
		const info = await guard(() => client.reloadExtensions())
		if (info === null) return
		await refreshTools() // a reload can add or drop extension tools
		const names = info.extensions.map((extension) => extension.name)
		const errors = info.diagnostics.filter((diagnostic) => diagnostic.severity === "error")
		const loaded = names.join(", ")
		if (errors.length) notify(__("Extension error: {0}", [errors[0].message]), "error")
		else notify(names.length ? __("Extensions reloaded: {0}", [loaded]) : __("Extensions reloaded: none loaded"))
	}

	// Rewind to just before a user message: everything after it leaves the
	// active branch, and its text lands in the composer draft for rephrasing.
	async function rewindToMessage(entry) {
		if (!capabilities.rewind) return null
		// the confirm dialog may outlive a session switch — this entry's seqs
		// only mean anything in the conversation it came from
		if (!state.conversation.entries.includes(entry)) return null
		// branch from the entry before the message's run_started; the message's
		// parent chain makes parent_seq the correct anchor
		const target = (entry.parent_seq ?? 1) - 1
		const sid = state.sessionId
		const ok = await guard(() => client.rewind(sid, Math.max(target, 0)))
		// the draft belongs in this chat's box, not one the user opened meanwhile
		if (ok === null || state.sessionId !== sid) return null
		const content = Array.isArray(entry.content) ? entry.content : []
		const expandedText = Array.isArray(entry.content)
			? content.filter((block) => block.type === "text").map((block) => block.text).join("")
			: entry.content
		const text = skillCommand(entry) ?? expandedText
		const attachments = content
			.filter((block) => block.type === "attachment")
			.map((block) => ({ ...block }))
		setDraft({ text, attachments })
		return text
	}

	async function rewindLastUserMessage() {
		// a message steered into a run has no rewind point, so the run's own message stands in
		const steered = state.conversation.steeredSeqs
		const last = [...state.conversation.entries]
			.reverse()
			.find((e) => e.type === "user_message" && !steered.includes(e.seq))
		if (!last) return null
		return rewindToMessage(last)
	}

	// One-way channel into the composer (it watches and consumes this).
	function setDraft(draft) {
		state.draft = draft
	}

	// Editor selections referenced in the next message as path:lines, not pasted text.
	function addCodeRef(path, start, end) {
		const cwd = state.session?.config?.cwd
		const rel = cwd && path.startsWith(cwd + "/") ? path.slice(cwd.length + 1) : path
		// by rel: a rewound token comes back relative, the editor sends the full path
		if (state.codeRefs.some((r) => r.rel === rel && r.start === start && r.end === end)) return
		state.codeRefs.push({ path, rel, start, end })
	}

	function removeCodeRef(index) {
		state.codeRefs.splice(index, 1)
	}

	// Drop the refs a message carried, or every one after a session switch.
	function clearCodeRefs(sent = null) {
		state.codeRefs = sent ? state.codeRefs.filter((ref) => !sent.includes(ref)) : []
	}

	// Thread selections quoted under the next message, as the text itself.
	function addQuote(text) {
		if (!state.quotes.includes(text)) state.quotes.push(text)
	}

	function removeQuote(index) {
		state.quotes.splice(index, 1)
	}

	function clearQuotes(sent = null) {
		state.quotes = sent ? state.quotes.filter((quote) => !sent.includes(quote)) : []
	}

	async function selectModel(model) {
		const sid = state.sessionId
		if (!sid) {
			state.prefs.lastModel = model
			return savePrefs()
		}
		const changing = modelChanges.get(sid)
		const effort = changing
			? changing.reasoning_effort
			: state.prefs.lastEffort && state.prefs.lastEffort !== "default" ? state.prefs.lastEffort : null
		await changeModel(sid, model, effort, "lastModel")
	}

	// a model the host renamed stays the one a new chat starts with
	function renamedModel(from, to) {
		if (state.prefs.lastModel !== from) return
		state.prefs.lastModel = to
		savePrefs()
	}

	async function selectEffort(effort) {
		const sid = state.sessionId
		if (!sid) {
			state.prefs.lastEffort = effort
			return savePrefs()
		}
		const model = state.conversation.model ?? state.session?.model
		if (!model) return
		await changeModel(sid, model, effort === "default" ? null : effort, "lastEffort")
	}

	function changeModel(sid, model, effort, preference) {
		const conversation = state.conversation
		const previous = modelChanges.get(sid)
		const confirmed = previous?.confirmed ?? {
			model: conversation.model,
			reasoning_effort: conversation.reasoningEffort,
			context_window: conversation.contextWindow,
			supports_images: state.session?.supports_images,
		}
		const preferences = {
			...previous?.preferences,
			[preference]: preference === "lastModel" ? model : effort ?? "default",
		}
		const changing = { model, reasoning_effort: effort, confirmed, preferences, promise: null }
		modelChanges.set(sid, changing)
		conversation.model = model
		conversation.reasoningEffort = effort
		changing.promise = (async () => {
			if (previous) await previous.promise
			const data = await guard(() => client.setModel(sid, { model, reasoning_effort: effort }))
			if (data) {
				if (confirmed.model !== data.model) confirmed.context_window = null
				Object.assign(confirmed, data, { reasoning_effort: effort })
				const listed = state.sessions.find((s) => s.session_id === sid)
				if (listed) listed.model = data.model
				Object.assign(state.prefs, preferences)
				savePrefs()
			}
			if (modelChanges.get(sid) === changing) {
				modelChanges.delete(sid)
				if (state.sessionId === sid) {
					state.conversation.model = confirmed.model
					state.conversation.reasoningEffort = confirmed.reasoning_effort
					state.conversation.contextWindow = confirmed.context_window
					if (state.session) Object.assign(state.session, confirmed)
				}
			}
		})()
		return changing.promise
	}

	// Approval mode: remembered for new chats, and applied to the current session
	// immediately — mid-run flips take effect at the next tool gate.
	async function setMode(mode) {
		state.prefs.mode = mode
		savePrefs()
		const sid = state.sessionId
		if (!sid) return
		const data = await guard(() => client.patchConfig(sid, approvalConfig(mode)))
		// the server never switched, or the user moved to another chat meanwhile: don't act on it here
		if (!data || state.sessionId !== sid) return
		if (state.session) state.session.config = data.config
		if (mode !== "auto_approve") return
		// the batches already waiting at the gate are covered by the new mode: approve
		// whatever the user hasn't decided yet (their explicit answers stand)
		for (const pending of waitingApprovals(state.conversation)) {
			for (const call of pending.calls) {
				if (state.sessionId !== sid) return
				if (!(call.id in pending.answers)) await answerApproval(call.id, "Approve", pending)
			}
		}
	}

	// The working directory new chats are created in (until changed again).
	function setCwd(path) {
		// pre-session tabs belong to the previous pick: close them with it
		if (!state.sessionId && state.prefs.cwd !== path) resetWorkspace()
		state.prefs.cwd = path
		if (!state.sessionId) {
			state.skills = []
			loadedSkillsFor = null
		}
		savePrefs()
	}

	// Open a file in the workspace panel, refetching unless unsaved edits exist.
	// The explorer browses one cwd: the session's, or the picked one before the
	// first message. Null while a session is still loading, so nothing fetches
	// against the wrong directory in that window.
	function explorerCwd() {
		if (state.sessionId) return state.session?.config?.cwd ?? null
		return state.prefs.cwd ?? null
	}

	async function openFile(path) {
		const cwd = explorerCwd()
		const stale = () => explorerCwd() !== cwd // a session or cwd switch mid-flight
		if (!cwd || typeof client.readFile !== "function") return
		const ws = state.workspace
		let tab = ws.tabs.find((t) => t.path === path)
		if (!tab) {
			ws.tabs.push({
				kind: "editor",
				path,
				name: path.split(/[\\/]/).filter(Boolean).pop() ?? path,
				content: null,
				original: null,
				error: null,
				loading: false,
				dirty: false,
				diff: false,
			})
			tab = ws.tabs[ws.tabs.length - 1]
		}
		tab.diff = false
		ws.active = path
		ws.open = true
		persistWorkspace()
		if (tab.dirty) return
		tab.loading = true
		try {
			const data = await client.readFile(cwd, path)
			if (stale()) return
			tab.content = data.content
			tab.error = null
		} catch (error) {
			if (stale()) return
			tab.error = String(error?.message ?? error)
			tab.content = null
		} finally {
			tab.loading = false
		}
	}

	// Diff twin of openFile: the tab shows the file's uncommitted changes, with
	// HEAD as the original side; the working-tree content stays the editable
	// (and savable) side. With `since` (a turn's first change to the file) the
	// original is the file before that turn, from the session's own records.
	async function openDiffFile(path, since = null) {
		const cwd = explorerCwd()
		const stale = () => explorerCwd() !== cwd
		if (!cwd) return
		// hosts with an older client surface fall back to the plain viewer
		if (typeof client.gitFileDiff !== "function") return openFile(path)
		const ws = state.workspace
		let tab = ws.tabs.find((t) => t.path === path)
		if (!tab) {
			ws.tabs.push({
				kind: "editor",
				path,
				name: path.split(/[\\/]/).filter(Boolean).pop() ?? path,
				content: null,
				original: null,
				error: null,
				loading: false,
				dirty: false,
				diff: true,
			})
			tab = ws.tabs[ws.tabs.length - 1]
		}
		tab.diff = true
		tab.since = since
		ws.active = path
		ws.open = true
		persistWorkspace()
		tab.loading = true
		// a 400 means the file lies outside the repo (or there is none): the
		// session's own recorded changes still diff it, so TurnFiles clicks work
		const fetchDiff = async () => {
			if (since != null && state.sessionId && typeof client.fileDiff === "function")
				return client.fileDiff(state.sessionId, path, since)
			try {
				return await client.gitFileDiff(cwd, path)
			} catch (error) {
				const outside = error instanceof FlowAPIError && error.status === 400
				if (!outside || !state.sessionId || typeof client.fileDiff !== "function") throw error
				return client.fileDiff(state.sessionId, path)
			}
		}
		try {
			const data = await fetchDiff()
			if (stale()) return
			// an empty original means the file is new or untracked; the tab stays in
			// the diff view but renders as a plain file (nothing to compare against)
			tab.original = data.original
			if (!tab.dirty) tab.content = data.modified
			tab.error = null
		} catch (error) {
			if (stale()) return
			tab.error = String(error?.message ?? error)
			if (!tab.dirty) tab.content = null
		} finally {
			tab.loading = false
		}
	}

	// One directory level for the explorer; null on failure (toast already shown).
	async function listFiles(path = "") {
		const cwd = explorerCwd()
		if (!cwd || typeof client.listFiles !== "function") return null
		return guard(() => client.listFiles(cwd, path))
	}

	async function searchFiles(query) {
		const cwd = explorerCwd()
		if (!cwd || typeof client.searchFiles !== "function") return null
		return guard(() => client.searchFiles(cwd, query))
	}

	// the diff bar polls this, so failures stay silent instead of toasting
	async function gitChanges() {
		const cwd = explorerCwd()
		if (!cwd || typeof client.gitChanges !== "function") return null
		try {
			return await client.gitChanges(cwd)
		} catch {
			return null
		}
	}

	// the "+ → Files" view: panel open with no active tab, explorer as the focus
	function showFilesView() {
		state.workspace.open = true
		state.workspace.view = "files"
		state.workspace.active = null
		state.workspace.focusSearch = true // once, for the files bar; never saved
		persistWorkspace()
	}

	function showDiffView() {
		state.workspace.open = true
		state.workspace.view = "diff"
		state.workspace.active = null
		persistWorkspace()
	}

	// closing the transient Files tab: back to a file if one is open, else the picker
	function closeFilesView() {
		const ws = state.workspace
		ws.view = null
		if (ws.tabs.length) return selectFile(ws.tabs[0].path)
		persistWorkspace()
	}

	// Tab switches only activate — never refetch — so unsaved edits survive.
	// A restored tab has no content yet and hydrates on first activation.
	function selectFile(path) {
		const tab = state.workspace.tabs.find((t) => t.path === path)
		if (!tab) return
		state.workspace.active = path
		persistWorkspace()
		if (tab.kind === "editor" && tab.content == null && !tab.loading && !tab.error)
			void (tab.diff ? openDiffFile(path, tab.since ?? null) : openFile(path))
	}

	// Open a sub-agent's thread in the workspace panel, beside the file tabs.
	function openSubagent(id) {
		const ws = state.workspace
		if (!ws.tabs.some((t) => t.path === id)) {
			const name = subagentTabName(id) ?? __("Sub-agent")
			ws.tabs.push({ kind: "subagent", path: id, name })
		}
		ws.active = id
		ws.open = true
		persistWorkspace()
	}

	// the thing a call asks about, beside the chat: opened from its line in the thread
	function openAsk(callId, card) {
		const ws = state.workspace
		const path = `ask:${callId}`
		const name = card?.thing?.title || __("Asked")
		const tab = ws.tabs.find((t) => t.path === path)
		if (!tab) ws.tabs.push({ kind: "ask", path, name, callId, card })
		else Object.assign(tab, { name, card })
		ws.active = path
		ws.open = true
		persistWorkspace()
	}

	// a sub-agent tab is named by the loaded thread; one whose child left the branch closes
	function syncSubagentTabs() {
		for (const tab of [...state.workspace.tabs]) {
			if (tab.kind !== "subagent") continue
			const name = subagentTabName(tab.path)
			if (name == null) closeFile(tab.path)
			else tab.name = name
		}
	}

	// the tab reads like the step row; null once the call left the branch
	function subagentTabName(id) {
		const title = subagentTitle(state.conversation, id)
		return title == null ? null : __("Sub-agent: {0}", [title])
	}

	async function saveFile(path, content) {
		const cwd = explorerCwd()
		const stale = () => explorerCwd() !== cwd
		const tab = state.workspace.tabs.find((t) => t.path === path)
		if (!cwd || !tab) return false
		// hosts with an older client surface only have the session-scoped save
		const write =
			typeof client.writeFsFile === "function"
				? () => client.writeFsFile(cwd, path, content)
				: state.sessionId && typeof client.writeFile === "function"
					? () => client.writeFile(state.sessionId, path, content)
					: null
		if (!write) return false
		const data = await guard(write)
		if (!data || stale()) return false
		// dirty is the editor's call: only it knows of keys typed while this was in flight
		tab.content = content
		tab.error = null
		return true
	}

	function markFileDirty(path, dirty) {
		const tab = state.workspace.tabs.find((t) => t.path === path)
		if (tab) tab.dirty = dirty
	}

	function closeFile(path) {
		const ws = state.workspace
		const index = ws.tabs.findIndex((t) => t.path === path)
		if (index === -1) return
		ws.tabs.splice(index, 1)
		if (ws.active === path) {
			ws.active = ws.tabs[Math.min(index, ws.tabs.length - 1)]?.path ?? null
			// a tab restored after a reload loads its file when it first comes forward
			if (ws.active) selectFile(ws.active)
		}
		if (!ws.tabs.length) {
			ws.open = false
			ws.maximized = false // a maximized panel must not outlive its last tab
			ws.view = null
		}
		persistWorkspace()
	}

	function setWorkspaceOpen(open) {
		state.workspace.open = open
		if (!open) {
			state.workspace.maximized = false
			state.workspace.view = null // reopening with no tabs lands on the view picker
		} else {
			// resume the last open file; selectFile also hydrates a restored tab
			const target = state.workspace.active ?? state.workspace.tabs[0]?.path
			if (target) return selectFile(target)
		}
		persistWorkspace()
	}

	function toggleWorkspaceMaximized() {
		state.workspace.maximized = !state.workspace.maximized
		persistWorkspace()
	}

	function setWorkspaceWidth(width) {
		state.prefs.workspaceWidth = width
		savePrefs()
	}

	function setExplorerWidth(width) {
		state.prefs.explorerWidth = width
		savePrefs()
	}

	function setSidebarOpen(open) {
		state.sidebarOpen = open
		if (layout.narrow) return
		state.prefs.sidebarOpen = open
		savePrefs()
	}

	function setSidebarWidth(width) {
		state.prefs.sidebarWidth = width
		savePrefs()
	}

	function setFolderOpen(cwd, open) {
		const others = state.prefs.openFolders.filter((path) => path !== cwd)
		state.prefs.openFolders = open ? [...others, cwd] : others
		savePrefs()
	}

	// any of sidebarGroup, sidebarOrder, chatOrder and folderOrder
	function setSidebarView(view) {
		Object.assign(state.prefs, view)
		savePrefs()
	}

	function setCustomInstructions(text) {
		state.prefs.customInstructions = text
		savePrefs()
	}

	function setSmallModel(model) {
		state.prefs.smallModel = model || null
		savePrefs()
	}

	function setWebSearch(search) {
		state.prefs.webSearch = search
		savePrefs()
	}

	// to the hundredth: stepping 15.01 by 1 would otherwise land on 16.009999999999998
	function setChatFontSize(px) {
		const size = Math.min(CHAT_FONT_SIZE.max, Math.max(CHAT_FONT_SIZE.min, px))
		state.prefs.chatFontSize = Math.round(size * 100) / 100
		savePrefs()
	}

	function setChatFontWeight(weight) {
		state.prefs.chatFontWeight = weight
		savePrefs()
	}

	function setSeparateToolCalls(on) {
		state.prefs.separateToolCalls = !!on
		savePrefs()
	}

	function setSettingsOpen(open, tab = null) {
		if (tab) state.settingsTab = tab
		state.settingsOpen = open
	}

	// "Create a preset": settings, on a blank one; the presets tab takes the ask once, as it opens
	let newPresetAsked = false
	function createPreset() {
		newPresetAsked = true
		setSettingsOpen(true, "presets")
	}
	function takeNewPreset() {
		const asked = newPresetAsked
		newPresetAsked = false
		return asked
	}

	function setTranscriptOpen(open) {
		state.transcriptOpen = open
	}

	function savePresets() {
		localStorage.setItem(keys.presets, JSON.stringify(state.presets))
		queueSettings()
	}

	function activePreset() {
		return state.presets.find((p) => p.id === state.prefs.activePreset) ?? null
	}

	// create (no id) or update; returns the id
	function savePreset(preset) {
		// randomUUID needs a secure context, which a LAN address over plain http is not
		const id = preset.id ?? crypto.randomUUID?.() ?? `${Date.now().toString(36)}-${Math.random().toString(36).slice(2)}`
		const row = { ...preset, id }
		const index = state.presets.findIndex((p) => p.id === id)
		if (index === -1) state.presets.push(row)
		else state.presets[index] = row
		savePresets()
		return id
	}

	function deletePreset(id) {
		state.presets = state.presets.filter((p) => p.id !== id)
		savePresets()
		if (state.prefs.activePreset === id) setActivePreset(null)
	}

	function setActivePreset(id) {
		state.prefs.activePreset = id
		savePrefs()
	}

	// the Default preset: the daemon's core tools plus what settings ticked on top of them,
	// or null when the daemon's own defaults apply (nothing ticked, or no tool list to build on)
	function defaultPreset() {
		const picked = state.prefs.defaultPreset
		if (!picked || !state.tools.length) return null
		return { tools: [...coreNames(), ...extras(picked.tools)], extensionTools: [...picked.extensionTools] }
	}

	// keeps only what sits on top of the core tools, so a core tool added later is on too
	function saveDefaultPreset({ tools, extensionTools }) {
		state.prefs.defaultPreset = { tools: extras(tools), extensionTools }
		savePrefs()
	}

	const coreNames = () => state.tools.filter((t) => !t.extension && !t.bundled).map((t) => t.name)
	const extras = (tools) => tools.filter((name) => !coreNames().includes(name))

	// the prompt a session's requests open with, where its host shows it; null keeps the stand-in
	async function systemPrompt(sid) {
		const prompt = state.session?.config?.system_prompt
		if (typeof prompt === "string") return prompt
		if (typeof client.systemPrompt !== "function") return null
		return client.systemPrompt(sid).catch(() => null)
	}

	async function renameSession(sid, title) {
		const data = await guard(() => client.patchConfig(sid, { title }))
		if (!data) return
		const listed = state.sessions.find((info) => info.session_id === sid)
		if (listed) listed.title = data.config.title
		if (state.sessionId === sid && state.session) state.session.title = data.config.title
		notify(__("Chat renamed"))
	}

	async function deleteSession(sid) {
		const ok = await guard(() => client.deleteSession(sid))
		if (ok === null) return // running (409) or gone — the toast already said so
		state.sessions = state.sessions.filter((s) => s.session_id !== sid)
		if (state.titles[sid]) {
			delete state.titles[sid]
			localStorage.setItem(keys.titles, JSON.stringify(state.titles))
		}
		if (workspaceBySession[sid]) {
			delete workspaceBySession[sid]
			localStorage.setItem(keys.workspace, JSON.stringify(workspaceBySession))
		}
		if (state.sessionId === sid) startNewChat()
		queueKept.leave(sid, [])
		steeringKept.leave(sid, [])
		notify(__("Chat deleted"))
	}

	// Pick a cwd via the daemon's native folder dialog; null = cancelled or unavailable.
	async function pickFolder() {
		try {
			const data = await client.fsPick()
			return data.path
		} catch (error) {
			if (error instanceof FlowAPIError && error.status === 501)
				notify(__("No folder dialog on this host — use /cwd <path> instead."), "error")
			else notify(error.message, "error")
			return null
		}
	}

	// Object URL for a stored image attachment, null when the host keeps none or
	// the file is gone (the badge falls back to the filename); the caller revokes it.
	async function attachmentPreview(sid, attachmentId) {
		if (typeof client.attachmentBlob !== "function") return null
		try {
			return URL.createObjectURL(await client.attachmentBlob(sid, attachmentId))
		} catch {
			return null
		}
	}

	function detach() {
		closeStream()
	}

	if (typeof client.settings === "function") {
		if (options.colorScheme) watch(options.colorScheme.colorScheme, queueSettings)
		void loadSettings()
	}

	return {
		state,
		client,
		capabilities,
		options,
		// Optional host staging before a session exists; the daemon uploads on send.
		prepareAttachment: client.prepareAttachment?.bind(client),
		discardAttachments: client.discardAttachments?.bind(client),
		refreshSessions,
		loadMoreSessions,
		findSessions,
		loadEarlier,
		showTurn,
		showStart,
		keepRuns,
		searchSessions,
		refreshModels,
		refreshTools,
		openSession,
		startNewChat,
		newSession,
		loadSkills,
		modelWarning,
		send,
		sendQueued,
		removeQueued,
		changeQueued,
		answerApproval,
		abort,
		cancelPending,
		compact,
		reloadExtensions,
		rewindToMessage,
		rewindLastUserMessage,
		setDraft,
		addCodeRef,
		removeCodeRef,
		clearCodeRefs,
		addQuote,
		removeQuote,
		clearQuotes,
		selectModel,
		renamedModel,
		selectEffort,
		setMode,
		setCwd,
		openFile,
		openDiffFile,
		explorerCwd,
		listFiles,
		searchFiles,
		gitChanges,
		selectFile,
		openSubagent,
		openAsk,
		showFilesView,
		showDiffView,
		closeFilesView,
		saveFile,
		markFileDirty,
		closeFile,
		setWorkspaceOpen,
		toggleWorkspaceMaximized,
		setWorkspaceWidth,
		setExplorerWidth,
		setSidebarOpen,
		setSidebarWidth,
		setFolderOpen,
		setSidebarView,
		setCustomInstructions,
		setSmallModel,
		setWebSearch,
		setChatFontSize,
		setChatFontWeight,
		setSeparateToolCalls,
		setSettingsOpen,
		setTranscriptOpen,
		activePreset,
		savePreset,
		deletePreset,
		setActivePreset,
		createPreset,
		takeNewPreset,
		defaultPreset,
		saveDefaultPreset,
		renameSession,
		systemPrompt,
		deleteSession,
		folderName,
		addFolder,
		renameFolder,
		removeFolder,
		pickFolder,
		attachmentPreview,
		sentPreview: (id) => sentPreviews.get(id) ?? null,
		sessionTitle,
		notify,
		detach,
	}
}
