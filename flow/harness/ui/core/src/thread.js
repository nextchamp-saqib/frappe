// The parts of a thread's view, for a page that lays out its own: what is drawn (the items, and the rows and folds the reader
// has open) and how the view scrolls (following the end, leaving it when the reader goes up, keeping a place per thread).
// `MessageList` is these two and `ThreadRows`; a host that wants another layout around them uses them the same way.
import { computed, inject, nextTick, onBeforeUnmount, onMounted, provide, reactive, ref, toValue, watch } from "vue"

import { buildItems, panelIds } from "./transcript.js"

// where a reader left each thread, by `place.key`: kept while the thread is hidden (a hidden box measures nothing, and its scroll
// position goes with it) and for a thread opened again in the same window
const places = new Map()

// the names of the host's things that wait on the user
export const waitingNames = (things) => new Set((things ?? []).filter((thing) => thing.waits).map((thing) => thing.name))

// Marks the words of a find in the rows given, with the browser's highlights (nothing in the page changes); no words, or none found,
// leaves nothing marked. The next find, or another chat, clears it.
export function markWords(rows, words) {
	if (!globalThis.CSS?.highlights) return
	const ranges = []
	for (const word of (words ?? "").toLowerCase().split(/\s+/).filter((one) => one.length > 1)) {
		for (const row of rows) {
			if (!row) continue
			const walker = document.createTreeWalker(row, NodeFilter.SHOW_TEXT)
			for (let node = walker.nextNode(); node; node = walker.nextNode()) {
				const text = node.nodeValue.toLowerCase()
				for (let at = text.indexOf(word); at >= 0; at = text.indexOf(word, at + word.length)) {
					const range = new Range()
					range.setStart(node, at)
					range.setEnd(node, at + word.length)
					ranges.push(range)
				}
			}
		}
	}
	if (!ranges.length) return CSS.highlights.delete("flow-find")
	CSS.highlights.set("flow-find", new Highlight(...ranges))
	// a long message holds its words far below its top: the first of them is brought into view
	ranges[0].startContainer.parentElement?.scrollIntoView({ block: "center" })
}

// What the thread draws. `conversation`, `reading`, `things`, `asks` are values or getters; `scroller` is the scrolling element's ref,
// which a fold that opens reveals its steps in.
export function useThreadItems({ conversation, reading, arrange, things = [], asks = true, scroller }) {
	const flow = inject("flow")
	const expandedTurnKeys = ref(new Set())
	// rows (tool calls, thoughts, a folded run of calls) the user has open, by id
	const openPanels = reactive(new Set())
	provide("openPanels", openPanels)
	const source = computed(() =>
		buildItems(toValue(conversation), expandedTurnKeys.value, openPanels, {
			asks: toValue(asks),
			things: flow.options.thingView && toValue(asks) ? toValue(things) : null,
			drawsThing: flow.options.drawsThing,
			sourceHidden: flow.options.sourceHidden,
			arrange: arrange && ((items, context) => ({ items, context })),
		}),
	)
	const raw = arrange ? computed(() => source.value.items) : source
	const items = arrange ? computed(() => arrange(raw.value, source.value.context)) : raw
	// a turn that ends with one of its rows open stays unfolded once the row is closed: only its fold folds it
	watch(
		() =>
			raw.value
				.map((item) => item.fold ?? item)
				.filter((item) => item?.kind === "turn-fold" && item.expanded && !expandedTurnKeys.value.has(item.turnKey))
				.map((item) => item.turnKey),
		(held) => {
			if (held.length) expandedTurnKeys.value = new Set([...expandedTurnKeys.value, ...held])
		},
	)
	function toggleTurn(item) {
		const { turnKey, expanded } = item
		const next = new Set(expandedTurnKeys.value)
		if (expanded) {
			next.delete(turnKey)
			// an open row holds its turn unfolded, so folding closes the turn's rows
			for (const id of raw.value.filter((i) => i.turnKey === turnKey).flatMap(panelIds)) openPanels.delete(id)
		} else next.add(turnKey)
		expandedTurnKeys.value = next
		// read, the steps open under the pressed button, which stays under the pointer
		if (expanded || toValue(reading)) return
		// reveal the steps the fold just inserted below itself (no-op when visible)
		void nextTick(() => {
			scroller?.value?.querySelector(`[data-turn-fold="${CSS.escape(turnKey)}"]`)?.nextElementSibling?.scrollIntoView({ block: "nearest", behavior: "smooth" })
		})
	}
	function toggleEarlier(item) {
		const next = new Set(expandedTurnKeys.value)
		if (!next.delete(item.key)) next.add(item.key)
		expandedTurnKeys.value = next
	}
	watch(
		() => flow.state.sessionId,
		() => {
			expandedTurnKeys.value = new Set()
			openPanels.clear()
		},
	)
	// a find or a link asks for a turn (`flow.showTurn`): its rows are held by now; it opens if it is folded and the view goes to it
	watch(
		() => flow.state.jump,
		async (jump) => {
			if (!jump) return
			const { turn, seq } = jump
			// it opens when it is asked for, before its rows come: one build of the thread serves the load and the opening
			if (!expandedTurnKeys.value.has(turn)) expandedTurnKeys.value = new Set([...expandedTurnKeys.value, turn])
			if (!jump.ready) return
			await nextTick()
			// the turn's own message, which a fold never takes in
			const first = items.value.find((item) => item.kind === "user" && item.entry?.seq === seq) ?? items.value.find((item) => item.turnKey === turn && item.kind !== "turn-fold")
			scroller?.value?.querySelector(`[data-item="${CSS.escape(first?.key ?? turn)}"]`)?.scrollIntoView({ block: "start" })
			// the words the find landed on are marked, in the rows of the turn: its message opens (`UserBubble`), its steps are unfolded
			await nextTick()
			markWords(
				items.value.filter((item) => item.turnKey === turn || item === first).map((item) => scroller?.value?.querySelector(`[data-item="${CSS.escape(item.key)}"]`)),
				jump.words,
			)
		},
	)
	watch(() => flow.state.sessionId, () => markWords([], ""))
	return { items, expandedTurnKeys, openPanels, toggleTurn, toggleEarlier }
}

// How the view scrolls, on the element `scroller` and the thread inside it (`thread`). It follows the end while the reader has not
// gone up; opening a row, or a jump (`leaveEnd`), is the reader's reading, and the growth of the reply no longer scrolls it away.
// `place.key` names the thread: where the
// reader was is kept for it, and put back when the thread is hidden and shown again or opened again.
// `waiting` counts what the end shows that the reader may not have scrolled to (it re-follows when it changes), `onScrolled(el)`
// is called after each scroll and each resize of the view or the thread.
export function useThreadScroll({ scroller, thread, conversation, openPanels, waiting = () => 0, onScrolled, place }) {
	const flow = inject("flow")
	const composerHeight = inject("composerHeight", ref(120))
	const stick = ref(true)
	let lastScrollTop = 0
	// the view sat on the bottom at the last scroll or resize
	let atBottom = true
	// the thread's last words are in view, whose foot is the composer's room
	const atEnd = ref(true)
	const measureEnd = (el) => (atEnd.value = el.scrollHeight - el.scrollTop - el.clientHeight < 40)
	const keyOf = () => toValue(place?.key) ?? null
	// a mid-thread place is put back; the end needs none, as the view follows it
	function putBack(el) {
		const kept = keyOf() && places.get(keyOf())
		if (!kept || kept.end) return
		stick.value = false
		el.scrollTop = kept.top
	}

	function onScroll() {
		const el = scroller.value
		if (!el) return
		const distance = el.scrollHeight - el.scrollTop - el.clientHeight
		const goingUp = el.scrollTop < lastScrollTop
		lastScrollTop = el.scrollTop
		atBottom = distance < 4
		measureEnd(el)
		// a hidden thread has no height and no place to keep
		if (keyOf() && el.clientHeight) {
			places.set(keyOf(), { top: el.scrollTop, end: atBottom })
			// a chat opened by pages is opened again as far back as it was held, so that the place is on the same words
			flow.keepRuns?.(keyOf(), !atBottom)
		}
		// any upward scroll unsticks; scrolling down re-sticks only once the view
		// actually reaches the bottom — re-pinning from ~80px away yanks the page
		// out of the user's hands mid-scroll
		if (distance < 4) {
			if (readerScrolled()) follow()
		} else if (goingUp) stick.value = false
		onScrolled?.(el)
	}
	// the reader's own scrolling (wheel, swipe, keys, the scrollbar) can follow again; our scrolls
	// (a row nudged into view, a jump) never do — reaching the bottom by one would snap an open row away.
	// The window outlasts a swipe's glide and a slow drag of the scrollbar
	const follow = () => {
		stick.value = true
	}
	let readerAt = 0
	const markReader = () => (readerAt = Date.now())
	const readerScrolled = () => Date.now() - readerAt < 3000
	const FOLD = ".flow-reading [data-turn-fold], [data-fold-line]"
	const SCROLL_KEYS = new Set(["ArrowDown", "ArrowUp", "PageDown", "PageUp", "End", "Home", " "])
	function onReaderKey(event) {
		if (SCROLL_KEYS.has(event.key)) markReader()
		// Enter and Space press a button without a mousedown: after `markReader`, whose reading this undoes
		if ((event.key === "Enter" || event.key === " ") && event.target.closest(FOLD)) leaveEnd()
	}
	function onScrollbar(event) {
		if (event.target === scroller.value) markReader()
	}
	// a clicked button, link or summary takes no focus, so a closing dialog can't scroll the list back to it
	function onMouseDown(event) {
		if (event.target.closest("button, a[href], summary")) event.preventDefault()
		// read, opening a turn's steps or another small line is reading it: what comes next no longer pulls it from the pointer
		if (event.target.closest(FOLD)) leaveEnd()
	}
	// a jump of ours (the view scrolls to something): the autoscroller must not cancel it
	function leaveEnd() {
		stick.value = false
		readerAt = 0
	}
	function toBottom() {
		const el = scroller.value
		if (!el) return
		el.scrollTo({ top: el.scrollHeight, behavior: "smooth" })
		follow()
	}
	// a turn asked for (a find): the thread no longer follows its end, whatever loads before the turn is shown
	watch(
		() => flow.state.jump?.n,
		(n) => n && leaveEnd(),
		{ flush: "sync" },
	)
	// opening a row is reading it
	watch(
		() => openPanels?.size,
		(size, before) => {
			if (size > before) leaveEnd()
		},
	)

	// collapsing a fold, a tool group or a thought can leave the view at the bottom without any scroll event, so the thread's
	// height is watched as well; a panel, the sidebar or the window resizing the list re-wraps the thread, so a view that sat on the
	// bottom is put back there
	// the room the scroller keeps for a scrollbar on each side, in px: 0 where scrollbars lie over the page
	const gutter = ref(0)
	function measureGutter() {
		const el = scroller.value
		if (el) gutter.value = (el.offsetWidth - el.clientWidth) / 2
	}
	let resizeObserver = null
	let shownHeight = 0
	onMounted(() => {
		measureGutter()
		if (typeof ResizeObserver === "undefined") return
		resizeObserver = new ResizeObserver((entries) => {
			const el = scroller.value
			if (!el) return
			measureGutter()
			// shown again after a page hid it: the place it had
			if (!shownHeight && el.clientHeight) putBack(el)
			shownHeight = el.clientHeight
			if (stick.value && atBottom && entries.some((entry) => entry.target === el)) el.scrollTop = el.scrollHeight
			atBottom = el.scrollHeight - el.scrollTop - el.clientHeight < 4
			measureEnd(el)
			if (atBottom) stick.value = true
			onScrolled?.(el)
		})
		watch(
			[scroller, thread],
			([el, inner]) => {
				resizeObserver.disconnect()
				if (el) resizeObserver.observe(el)
				if (inner) resizeObserver.observe(inner)
			},
			{ immediate: true },
		)
	})
	onBeforeUnmount(() => resizeObserver?.disconnect())

	// once a thread opened again has loaded, where the reader left it
	let placed = false
	const items = () => toValue(conversation).entries.length
	watch(
		[items, keyOf],
		async ([count]) => {
			if (placed || !count) return
			placed = true
			await nextTick()
			if (scroller.value?.clientHeight) putBack(scroller.value)
		},
		{ immediate: true },
	)

	// your own message belongs at the live end of the thread, wherever the view was when you sent or steered it
	// a message waiting for the run to end (the composer's queue) is the user's too: the view comes back to the end where it shows
	const sendingCount = computed(() => (toValue(conversation).sending?.length ?? 0) + (toValue(conversation).steering?.length ?? 0) + (flow.state.queued?.length ?? 0))
	watch(sendingCount, (count, before) => {
		if (count > before) follow()
	})
	const partialVersion = computed(() => {
		const partial = toValue(conversation).partial
		const tail = partial[partial.length - 1]
		const streamedLength = tail?.text?.length ?? tail?.thinking?.length ?? 0
		// tool rows render on their display_ready upgrade (arguments landing), which
		// moves nothing else the autoscroller watches — count the upgraded calls
		const ready = partial.filter((b) => b.type === "tool_call" && b.arguments != null).length
		return `${partial.length}:${tail?.type ?? ""}:${tail?.id ?? ""}:${tail?.name ?? ""}:${streamedLength}:${ready}`
	})
	watch(
		() => [
			toValue(conversation).entries.length,
			sendingCount.value,
			partialVersion.value,
			toValue(conversation).liveLabel,
			toValue(conversation).running,
			composerHeight.value,
			toValue(waiting),
		],
		async () => {
			if (!stick.value) return
			await nextTick()
			const el = scroller.value
			if (el) el.scrollTop = el.scrollHeight
		},
	)
	watch(
		() => flow.state.sessionId,
		() => {
			stick.value = true
			placed = false
		},
	)
	return { stick, atEnd, gutter, composerHeight, onScroll, onMouseDown, markReader, onReaderKey, onScrollbar, follow, leaveEnd, toBottom }
}
