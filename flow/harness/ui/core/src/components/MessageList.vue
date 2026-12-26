<template>
	<div class="relative min-h-0 flex-1">
	<!-- a scrollbar's room on both sides, scrolling or not, taken out of the padding: the thread's
	     edges are the composer's, which is outside this scroller -->
	<div
		ref="scroller"
		data-flow-thread
		class="h-full overflow-y-auto px-[calc(theme(spacing.5)-var(--flow-gutter))] [scrollbar-gutter:stable_both-edges]"
		:class="railRoom ? 'md:px-[calc(theme(spacing.10)-var(--flow-gutter))]' : ''"
		:style="{ scrollPaddingBottom: composerHeight + 24 + 'px', '--flow-gutter': gutter + 'px' }"
		@scroll="onScroll"
		@mousedown="onMouseDown"
		@wheel.passive="markReader"
		@touchmove.passive="markReader"
		@keydown="onReaderKey"
		@pointerdown="onScrollbar"
	>
		<!-- pad by the floating composer's height so "center" means the visible
		     area above it, not the full page -->
		<div
			v-if="empty"
			ref="emptyState"
			class="flex h-full flex-col items-center [justify-content:safe_center] gap-3 text-center"
			:style="{ paddingBottom: docked ? '12vh' : composerHeight + 'px' }"
		>
			<slot name="empty" :mark="mark">
				<!-- the mark over a quiet heading, each a step smaller on a phone -->
				<BrandMark line :size="32" v-bind="mark" class="min-h-0 shrink max-sm:!h-7 max-sm:!w-7" />
				<h2 class="text-balance text-2xl text-ink-gray-8 sm:text-[22px]">{{ __("What would you like to build?") }}</h2>
			</slot>
			<!-- the box's place under the mark until the first message -->
			<div v-if="docked" ref="dock" class="mt-5 w-full shrink-0" :style="{ height: composerHeight + 'px' }" />
		</div>
		<LoadingState
			v-else-if="loading"
			class="h-full justify-center text-base text-ink-gray-5"
			:style="{ paddingBottom: composerHeight + 'px' }"
		/>
		<div
			v-else
			ref="thread"
			class="flow-thread flow-column mx-auto flex flex-col"
			:class="reading ? 'flow-reading pt-6' : 'gap-5 pt-10'"
			:style="{ paddingBottom: composerHeight + (reading ? 24 : 40) + 'px' }"
		>
			<!-- in the reading layout each item has a box of its own, spaced by what it follows; else none -->
			<ThreadRows
				:items="items"
				:conversation="conversation"
				:reading="reading"
				:things="things"
				:suggestions="suggestions && !props.conversation"
				@toggle-turn="toggleTurn"
				@toggle-earlier="toggleEarlier"
			>
				<template #before-turns><EarlierRows :scroller="scroller" /></template>
				<template #error="{ error }"><slot name="error" :error="error">{{ error.message }}</slot></template>
			</ThreadRows>

		</div>
	</div>

	<PromptRail
		v-if="railShown"
		:prompts="prompts"
		:active-key="activePromptKey"
		@select="scrollToPrompt"
	/>

	<!-- an ask waiting for the user, out of view: a quiet line above the composer that brings it back, on a
	     band of its own so that it lies on no words; at the thread's end there is nothing under it to clear -->
	<div v-if="strip && !atEnd" class="pointer-events-none absolute inset-x-0 bottom-0 px-5" :class="railRoom ? 'md:px-10' : ''">
		<div
			class="flow-column mx-auto flex items-start justify-center bg-surface-base pt-2"
			:style="{ height: composerHeight + 48 + 'px' }"
		>
			<button
				class="pointer-events-auto flex min-w-0 items-center gap-2 rounded-full border border-outline-gray-2 bg-surface-base px-3 py-1.5 text-sm text-ink-gray-7 shadow-sm hover:text-ink-gray-9"
				@click="toAsk"
			>
				<span class="size-1.5 flex-none rounded-full bg-amber-500" aria-hidden="true" />
				<span class="min-w-0 truncate">{{ strip }}</span>
				<span class="size-3.5 flex-none" :class="nextAbove ? 'lucide-arrow-up' : 'lucide-arrow-down'" aria-hidden="true" />
			</button>
		</div>
	</div>
	<button
		v-else-if="!stick && !empty"
		class="absolute left-1/2 z-10 grid h-8 w-8 -translate-x-1/2 place-items-center rounded-full border border-outline-gray-2 bg-surface-base text-ink-gray-6 hover:text-ink-gray-9"
		:style="{ bottom: composerHeight + 12 + 'px' }"
		:title="__('Scroll to bottom')"
		@click="toBottom"
	>
		<span class="lucide-arrow-down size-4" aria-hidden="true" />
	</button>
	<!-- the thread's text only, not an empty chat's greeting or setup; a read-only chat has no
	     composer to quote into -->
	<AddToChat v-if="!flow.state.session?.read_only" :within="thread" />
	</div>
</template>

<script setup>
import { computed, inject, nextTick, onBeforeUnmount, reactive, ref, watch } from "vue"

import { layout } from "../layout.js"
import { formatTime, userAttachments, userText } from "../transcript.js"
import { useThreadItems, useThreadScroll, waitingNames } from "../thread.js"
import { __ } from "../translate.js"
import AddToChat from "./AddToChat.vue"
import BrandMark from "./BrandMark.vue"
import LoadingState from "./LoadingState.vue"
import PromptRail from "./PromptRail.vue"
import EarlierRows from "./EarlierRows.vue"
import ThreadRows from "./ThreadRows.vue"

const props = defineProps({
	// the thread to draw: a sub-agent's, else the session's
	conversation: { type: Object, default: null },
	// false where the user can't send, such as a read-only chat
	suggestions: { type: Boolean, default: true },
	// a new chat holds the composer under the mark, not at the foot
	centerComposer: { type: Boolean, default: false },
	// the host's things that belong in this thread with no call of their own: [{ name, at, waits, … }],
	// `at` in epoch seconds. One a call showed is drawn at that call; `waits` is read for both.
	// One with `message` is the user's message of those words on its way: last, until the thread has it.
	// One with `replaces` (another's name) makes that one an earlier version: with `reading` it is one closed line
	things: { type: Array, default: () => [] },
})
const flow = inject("flow")
const conversation = computed(() => props.conversation ?? flow.state.conversation)
// the session's own: a sub-agent's thread offers none
const reading = computed(() => Boolean(flow.options?.reading && !props.conversation))
const scroller = ref(null)
const thread = ref(null)
// a sub-agent's own thread draws no asks: its question waits at the end of the session's thread
const { items, openPanels, toggleTurn, toggleEarlier } = useThreadItems({
	conversation,
	reading,
	things: () => props.things,
	asks: () => !props.conversation,
	scroller,
})

// nothing to draw yet: the empty state, or a loading line while a session opens
const blank = computed(() => !items.value.length && !conversation.value.running && !conversation.value.liveLabel)
const empty = computed(() => blank.value && !flow.state.loading)
const loading = computed(() => blank.value && flow.state.loading)
const composerHeight = inject("composerHeight", ref(120))
// a wide new chat holds the box in the middle, under the mark; a phone keeps it by the thumb
const composerLift = inject("composerLift", ref(0))
const docked = computed(() => props.centerComposer && empty.value && !layout.phone)
const dock = ref(null)
// the new chat's mark watches the pointer, reads while keys go, and looks up once the draft rests;
// a "/" opens commands, not a message
const draft = inject("composerDraft", ref(""))
const typing = ref(false)
let typingPause = 0
watch(draft, (text) => {
	clearTimeout(typingPause)
	typing.value = Boolean(text.trim())
	if (typing.value) typingPause = setTimeout(() => (typing.value = false), 900)
})
const mark = computed(() => {
	const text = draft.value.trim()
	if (!text || text.startsWith("/")) return { state: "idle", look: "pointer" }
	return { state: null, look: typing.value ? "down" : "up" }
})
let dockObserver = null
function measureDock() {
	const el = dock.value
	const list = el?.offsetParent
	composerLift.value = el && list ? Math.max(0, list.clientHeight - el.offsetTop - el.offsetHeight) : 0
}
watch(dock, (el) => {
	dockObserver?.disconnect()
	measureDock()
	if (!el || typeof ResizeObserver === "undefined") return
	dockObserver = new ResizeObserver(measureDock)
	dockObserver.observe(el)
	dockObserver.observe(el.offsetParent ?? el)
})
onBeforeUnmount(() => {
	dockObserver?.disconnect()
	clearTimeout(typingPause)
	if (docked.value) composerLift.value = 0
})
// the asks waiting for the user, in the order they were made, and which of them are on screen
const waitingThings = computed(() => waitingNames(props.things))
const waitsFor = (item) => !item.older && waitingThings.value.has(item.thing.name)
const waitingAsks = computed(() =>
	items.value.filter((item) => item.kind === "thing" && waitsFor(item)),
)
const seenAsks = reactive(new Set())
const asksAbove = reactive(new Set())
const nextAbove = computed(() => asksAbove.has(waitingAsks.value.find((item) => !seenAsks.has(item.id))?.id))
const strip = computed(() => {
	const unseen = waitingAsks.value.filter((item) => !seenAsks.has(item.id))
	if (!unseen.length) return ""
	if (flow.options.thingView) return unseen.length > 1 ? __("{0} wait on you", [unseen.length]) : __("1 waits on you")
	const first = unseen[0]
	const title = first.call?.prompt?.split("\n")[0] || first.name
	return unseen.length > 1 ? __("Waiting for you: {0} and {1} more", [title, unseen.length - 1]) : __("Waiting for you: {0}", [title])
})
const scroll = useThreadScroll({
	scroller,
	thread,
	conversation,
	openPanels,
	waiting: () => waitingAsks.value.length,
	onScrolled: () => updateActivePrompt(),
	place: { key: () => flow.state.sessionId },
})
const { stick, atEnd, gutter, onScroll, onMouseDown, markReader, onReaderKey, onScrollbar, leaveEnd, toBottom } = scroll
let askObserver = null
let observed = []
watch(
	[waitingAsks, thread],
	async () => {
		await nextTick()
		// by element, not id: a refreshed thread may draw a waiting ask anew
		const asks = [...(scroller.value?.querySelectorAll("[data-ask-waiting]") ?? [])]
		if (asks.length === observed.length && asks.every((el, at) => el === observed[at])) return
		observed = asks
		askObserver?.disconnect()
		const ids = new Set(asks.map((el) => el.dataset.ask))
		for (const id of seenAsks) if (!ids.has(id)) seenAsks.delete(id)
		// no way to tell what is in view: nothing is out of it
		if (typeof IntersectionObserver === "undefined") return ids.forEach((id) => seenAsks.add(id))
		askObserver = new IntersectionObserver(
			(entries) => {
				for (const entry of entries) {
					const id = entry.target.dataset.ask
					if (entry.isIntersecting) seenAsks.add(id)
					else seenAsks.delete(id)
					if (entry.boundingClientRect.top < (entry.rootBounds?.top ?? 0)) asksAbove.add(id)
					else asksAbove.delete(id)
				}
			},
			{ root: scroller.value, threshold: 0.6 },
		)
		for (const el of asks) askObserver.observe(el)
	},
	{ immediate: true, flush: "post" },
)
onBeforeUnmount(() => askObserver?.disconnect())
function toAsk() {
	const id = waitingAsks.value.find((item) => !seenAsks.has(item.id))?.id
	const el = id && scroller.value?.querySelector(`[data-ask="${CSS.escape(id)}"]`)
	if (!el) return
	leaveEnd() // don't let the autoscroller cancel the jump
	el.scrollIntoView({ behavior: "smooth", block: "center" })
}
// the empty state glides to its new place, not jumps, when its box changes size (a growing
// composer): centred, it moves by half what the box lost. Its children glide, as they stay inside
// the list where the box would spill out of it. They jump with the composer where they would start
// under it (a phone's keyboard took more than the room below them), with reduced motion, and as
// its width changes (a resized frame)
const emptyState = ref(null)
const reducedMotion = globalThis.matchMedia?.("(prefers-reduced-motion: reduce)")
let emptyObserver = null
watch(emptyState, (el) => {
	emptyObserver?.disconnect()
	if (!el || typeof ResizeObserver === "undefined") return
	let height = null
	let width = null
	emptyObserver = new ResizeObserver(([entry]) => {
		const now = entry.contentRect.height
		const shift = height === null || entry.contentRect.width !== width ? 0 : (height - now) / 2
		height = now
		width = entry.contentRect.width
		const last = el.lastElementChild
		const room = last ? now - (last.offsetTop - el.offsetTop + last.offsetHeight) : 0
		if (!shift || shift > room || reducedMotion?.matches) return
		for (const child of el.children)
			child.animate?.([{ transform: `translateY(${shift}px)` }, { transform: "none" }], {
				duration: 250,
				easing: "ease-out",
			})
	})
	emptyObserver.observe(el)
})
onBeforeUnmount(() => emptyObserver?.disconnect())

const prompts = computed(() =>
	items.value
		.filter((item) => item.kind === "user")
		.map((item) => {
			const text = userText(item.entry) || userAttachments(item.entry)[0]?.name || __("Prompt")
			return { key: item.key, text: text.length > 400 ? text.slice(0, 400) + "…" : text }
		}),
)
const railShown = computed(() => prompts.value.length > 3 && flow.options.promptRail !== false)
// the rail's room at the sides, which the composer keeps too: from the first message on, so that
// the box keeps its width as the rail comes. A sub-agent's thread has no composer to keep in line with
const railRoom = computed(() => (props.conversation ? railShown.value : flow.options.promptRail !== false))
const activePromptKey = ref(null)

// the active prompt is the last one that has scrolled past the upper third of
// the visible area — i.e. the turn currently being read
function updateActivePrompt() {
	const el = scroller.value
	if (!el || !prompts.value.length) {
		activePromptKey.value = null
		return
	}
	const threshold = el.getBoundingClientRect().top + (el.clientHeight * layout.zoom) / 3
	let active = prompts.value[0].key
	for (const bubble of el.querySelectorAll("[data-prompt-key]")) {
		if (bubble.getBoundingClientRect().top <= threshold) active = bubble.dataset.promptKey
	}
	activePromptKey.value = active
}

function scrollToPrompt(key) {
	const target = scroller.value?.querySelector(`[data-prompt-key="${CSS.escape(key)}"]`)
	if (!target) return
	leaveEnd() // don't let the autoscroller cancel the jump mid-stream
	target.scrollIntoView({ behavior: "smooth", block: "start" })
}

watch(
	() => prompts.value.length,
	() => void nextTick(updateActivePrompt),
)
</script>
