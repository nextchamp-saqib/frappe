<template>
	<template v-for="{ key, item, i, spacer } in view" :key="key">
	<!-- rows far from the view of a long thread are only their place, until the reader comes near (`view`) -->
	<div v-if="spacer" v-near="spacer" :style="{ height: `${spacer.height}px` }" aria-hidden="true" />
	<template v-else>
	<!-- where the rows not held yet belong: after what leads the chat (a host's opening), before its first turn -->
	<slot v-if="i === 0 && !item.thing?.lead" name="before-turns" />
	<component
		:is="reading ? 'div' : Passthrough"
		v-bind="reading ? { class: [gapOf(i), item.overlay && 'h-0', item.inset && 'pl-5 [--flow-chat-text:13px]'], 'data-item': item.key, tabindex: -1, ...atHand(item.turnKey) } : {}"
	>
		<slot v-if="$slots[`row-${item.kind}`]" :name="`row-${item.kind}`" :item="item" :active="at === item.turnKey" />
		<div v-else-if="item.kind === 'earlier'" class="flex">
			<ThreadLine icon="lucide-history" :label="item.label ?? __('Earlier version of this result')" :open="Boolean(item.expanded)" @click="toggleEarlier(item)" />
		</div>
		<AppLine v-else-if="item.kind === 'line' && (reading || item.source.more)" :source="item.source" :ts="item.ts" />
		<UserBubble
			v-else-if="item.kind === 'user'"
			:entry="item.entry"
			:data-prompt-key="item.key"
			class="scroll-mt-3"
		>
			<!-- what the host says over the words, such as the question they answer -->
			<slot name="user-lead" :entry="item.entry" />
		</UserBubble>
		<TurnFold
			v-else-if="item.kind === 'turn-fold'"
			:data-turn-fold="item.turnKey"
			:label="item.label"
			:expanded="item.expanded"
			@toggle="toggleTurn(item)"
		/>
		<AssistantText
			v-else-if="item.kind === 'text'"
			:class="tightGap(i)"
			:block="item.block"
			:provisional="!!item.provisional"
		/>
		<ThinkingBlock
			v-else-if="item.kind === 'thinking'"
			:id="item.key"
			:class="tightGap(i)"
			:block="item.block"
			:live="item.live"
		/>
		<ToolGroup
			v-else-if="item.kind === 'group'"
			:id="item.key"
			:class="tightGap(i)"
			:steps="item.steps"
			:bare="item.bare"
			:sealed="i < turnEnd - 1 || !conversation.running"
			:live-label="conversation.liveLabel"
			:reading="reading"
		/>
		<!-- the latest turn's copy button stays visible; older ones hover-reveal -->
		<div
			v-else-if="item.kind === 'turn-copy'"
			data-turn-copy
			class="-ml-[5px] -mt-4 flex items-center gap-2"
			:class="i === lastTurnCopyIndex ? '' : 'flow-turn-copy'"
		>
			<CopyButton
				:text="item.text"
				:title="__('Copy response')"
			/>
			<!-- a host's own per-turn actions (Flow's feedback thumbs) -->
			<component
				:is="flow.options.turnActions"
				v-if="flow.options?.turnActions"
				:turn-key="item.turnKey"
				:text="item.text"
				:ts="item.ts"
			/>
			<span v-if="formatTime(item.ts, flow.options.timeZone)" class="flow-turn-time text-ink-gray-4" :class="layout.phone ? 'text-sm' : 'text-xs md:text-sm'">{{ formatTime(item.ts, flow.options.timeZone) }}</span>
		</div>
		<TurnFiles v-else-if="item.kind === 'turn-files'" class="flow-turn-files -mt-1" :files="item.files" />
		<ThreadLine v-else-if="item.kind === 'compaction'" icon="lucide-archive" :label="__('Context compacted ({0})', [item.entry.reason])" />
		<!-- a thing of the host's, where it came up; the host draws it and says when it waits -->
		<div
			v-else-if="item.kind === 'thing'"
			:data-ask="item.id"
			:data-ask-waiting="waitsFor(item) ? '' : null"
		>
			<component :is="flow.options.thingView" :thing="item.thing" :older="item.older" />
		</div>
		<!-- a message from the host's own work, not from the user: a line or its words, not a bubble -->
		<SourceText v-else-if="item.kind === 'line' && item.forAgent" :source="item.source" :ts="item.ts" />
		<component
			:is="flow.options.openSource ? 'button' : 'div'"
			v-else-if="item.kind === 'line'"
			:type="flow.options.openSource ? 'button' : null"
			class="flex w-full min-w-0 items-center rounded-4 text-left text-base text-ink-gray-5"
			:class="flow.options.openSource && 'hover:text-ink-gray-7 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-outline-gray-3'"
			@click="flow.options.openSource?.(item.source)"
		>
			<span class="flow-slot"><span class="size-3.5" :class="item.source.icon ?? 'lucide-corner-down-right'" aria-hidden="true" /></span>
			<span class="min-w-0 truncate">{{ flow.options.sourceLine?.(item.source, item.ts) || item.source.line }}</span>
		</component>
		<AskInline v-else-if="item.kind === 'ask'" :item="item" />
		<!-- an action turned down at its card: a line of the turn, not a divider, as it can run long -->
		<div v-else-if="item.kind === 'declined'" class="flex items-start text-ink-gray-5" :class="reading ? 'text-sm' : 'text-base'">
			<span class="flow-slot mt-[3px]"><span class="lucide-ban size-3.5" aria-hidden="true" /></span>
			<span class="min-w-0">{{ item.text }}</span>
		</div>
		<div
			v-else-if="item.kind === 'notice'"
			class="flex items-center gap-3 py-1 text-xs text-ink-gray-4"
		>
			<span class="h-px flex-1 bg-surface-gray-3" />
			<span>{{ item.text }}</span>
			<span class="h-px flex-1 bg-surface-gray-3" />
		</div>
		<div
			v-else-if="item.kind === 'error'"
			class="break-words rounded-6 border border-outline-red-1 bg-surface-red-1 px-3.5 py-2.5 text-base text-ink-red-6"
		>
			<slot name="error" :error="item.error">{{ item.error.message }}</slot>
		</div>
	</component>
	<slot v-if="item.thing?.lead && !items[i + 1]?.thing?.lead" name="before-turns" />
	</template>
	</template>

	<!-- the latest reply's suggested next messages, until the user says something -->
	<SuggestedReplies
		v-if="replies"
		:key="replies.key"
		:replies="replies.replies"
		:multi-select="replies.multiSelect"
		:class="reading ? 'mt-3' : '-mt-2'"
		@send="(text) => flow.send(text)"
	/>

	<!-- Before the first streamed block (or during retry/compaction), no
	     transcript item owns the live status, so render one fallback line.
	     Its padding keeps it on the same rhythm as the rows that replace it; after
	     a thinking block the thread gap collapses too, and after text it tightens as
	     a row's does, so the status sits exactly where the upcoming row will render. -->
	<template v-if="showStandaloneStatus">
		<ThreadLine v-if="reading" :icon="liveIcon" :class="statusGap">
			<span class="flow-shimmer">{{ liveLabel }}</span>
		</ThreadLine>
		<div v-else class="pb-2 text-base md:pb-2.5" :class="statusGap">
			<span class="flow-shimmer">{{ liveLabel }}</span>
		</div>
	</template>
</template>

<script setup>
// What a thread draws, row by row, from its `items` (`useThreadItems`): messages, a turn's caption and steps, the host's
// cards, asks, the stop line, the suggested replies and the live status at the end. A fragment: the thread's own box,
// scroller and end are the page's.
import { computed, inject, provide, reactive, ref, watch } from "vue"

import { layout } from "../layout.js"
import { formatTime, liveLabelIcon, liveLabelText, suggestedReplies } from "../transcript.js"
import { waitingNames } from "../thread.js"
import { __ } from "../translate.js"
import AppLine from "./AppLine.vue"
import AskInline from "./AskInline.vue"
import AssistantText from "./AssistantText.vue"
import CopyButton from "./CopyButton.vue"
import SourceText from "./SourceText.vue"
import SuggestedReplies from "./SuggestedReplies.vue"
import ThinkingBlock from "./ThinkingBlock.vue"
import ThoughtIcon from "./ThoughtIcon.vue"
import ThreadLine from "./ThreadLine.vue"
import ToolGroup from "./ToolGroup.vue"
import TurnFiles from "./TurnFiles.vue"
import TurnFold from "./TurnFold.vue"
import UserBubble from "./UserBubble.vue"

defineOptions({ inheritAttrs: false })
const props = defineProps({
	// `useThreadItems`' rows. A host that lays them out itself says more on a row: see `reading` in the options of `store.js`
	items: { type: Array, required: true },
	// the thread to draw: a sub-agent's, else the session's
	conversation: { type: Object, required: true },
	// the host's laid-out-for-reading thread
	reading: { type: Boolean, default: false },
	// the host's things (`MessageList`'s `things`): which of them wait on the user
	things: { type: Array, default: () => [] },
	// the latest reply's suggested next messages
	suggestions: { type: Boolean, default: false },
})
const emit = defineEmits(["toggle-turn", "toggle-earlier"])
const toggleTurn = (item) => emit("toggle-turn", item)
const toggleEarlier = (item) => emit("toggle-earlier", item)
const flow = inject("flow")
const items = computed(() => props.items)
const conversation = computed(() => props.conversation)
const reading = computed(() => props.reading)
provide("flowReading", reading)
const Passthrough = (_, { slots }) => slots.default?.()
// A long thread draws only the rows near the reader: all of a short one, the last of a long one, the turn a jump goes to, and the
// rest a chunk at a time once the reader comes within a screen or two of it (a long chat is some thousand rows, and drawing them
// at once blocks the page). Until then a chunk is one box, as tall as rows like them.
const SHORT = 120
const LAST = 60
const CHUNK = 24
const ESTIMATE = { caption: 24, steps: 24, foot: 0, user: 56, text: 150, group: 40, thinking: 40, line: 28, ask: 160, thing: 160, "turn-fold": 28 }
const near = reactive(new Set()) // the keys of the rows the reader has come near
const held = new Set() // the keys of the rows drawn so far: a row that was drawn stays drawn, so that it keeps what the reader opened in it
watch(() => flow.state.sessionId, () => {
	near.clear()
	held.clear()
})
const view = computed(() => {
	const all = items.value
	const jump = flow.state.jump?.turn
	if (!reading.value || all.length <= SHORT) return all.map((item, i) => ({ key: item.key, item, i }))
	const out = []
	let chunk = null
	all.forEach((item, i) => {
		const far = i >= 4 && i < all.length - LAST && !item.thing?.lead && !near.has(item.key) && !held.has(item.key) && !(item.thing && waitsFor(item)) && !(jump && (item.turnKey === jump || item.key === `u:${flow.state.jump.seq}`))
		if (!far) {
			chunk = null
			held.add(item.key)
			return out.push({ key: item.key, item, i })
		}
		if (!chunk || chunk.keys.length === CHUNK) {
			chunk = { keys: [], height: 0 }
			out.push({ key: `far:${item.key}`, spacer: chunk })
		}
		chunk.keys.push(item.key)
		chunk.height += ESTIMATE[item.kind] ?? 80
	})
	return out
})
let watcher = null
const watched = new Map()
const vNear = {
	mounted(el, { value }) {
		watcher ??= new IntersectionObserver(
			(seen) => {
				for (const one of seen) {
					if (!one.isIntersecting) continue
					watcher.unobserve(one.target)
					const chunk = watched.get(one.target)
					watched.delete(one.target)
					for (const key of chunk?.keys ?? []) near.add(key)
				}
			},
			// the thread scrolls inside its own element: that is the root, or the margin would not reach past its edge
			{ root: el.closest("[data-flow-thread]"), rootMargin: "2500px 0px" },
		)
		watched.set(el, value)
		watcher.observe(el)
	},
	unmounted(el) {
		watcher?.unobserve(el)
		watched.delete(el)
	},
}
const replies = computed(() => (props.suggestions ? suggestedReplies(conversation.value) : null))
const waiting = computed(() => waitingNames(props.things))
const waitsFor = (item) => !item.older && waiting.value.has(item.thing.name)
const lastTurnCopyIndex = computed(() =>
	items.value.findLastIndex((item) => item.kind === "turn-copy"),
)
const lastItem = computed(() => items.value[items.value.length - 1])
// the running turn ends above the steered bubbles waiting below it
const turnEnd = computed(() => items.value.length - (conversation.value.steering?.length ?? 0))

// Tool and thought rows carry their own py-2.5, so the thread gap over-spaces
// them: standalone thoughts stack like they do inside a group, and a row
// meeting a text blob or the turn fold gives back most of that padding.
function tightGap(i) {
	if (reading.value) return ""
	const isRow = (kind) => kind === "group" || kind === "thinking"
	const prev = items.value[i - 1]?.kind
	const cur = items.value[i]?.kind
	if (prev === "thinking" && cur === "thinking") return "-mt-5"
	const meetsText = (isRow(prev) && cur === "text") || (prev === "text" && isRow(cur))
	if (meetsText) return textGap.value
	return prev === "turn-fold" && isRow(cur) ? "-mt-1.5" : ""
}
// one folded line sits closer to the text than a list of rows does
const textGap = computed(() => (flow.state.prefs?.separateToolCalls ? "-mt-1.5" : "-mt-3"))

// the turn under the mouse or holding focus: it shows a copy that closes it, which no sibling rule of the words reaches
const at = ref(null)
const atHand = (turnKey) => ({
	onPointerenter: (event) => event.pointerType === "mouse" && (at.value = turnKey),
	onPointerleave: (event) => event.pointerType === "mouse" && (at.value = null),
	onFocusin: () => (at.value = turnKey),
	onFocusout: () => (at.value = null),
})
// The reading layout's spacing: one gap between the parts of a turn and a larger one between turns, the same everywhere. A turn is
// its `turnKey`, with the user's message over it; a host that lays the items out itself names what belongs together (`turn`).
const PART_GAP = "mt-2.5"
const TURN_GAP = "mt-7"
const sameTurn = (item, before) => ("turn" in item ? item.turn === before.turn : item.kind !== "user" && (before.kind === "user" || (item.turnKey != null && item.turnKey === before.turnKey) || Boolean(item.thing?.joins)))
function gapOf(i) {
	const before = items.value[i - 1]
	// an answer's copy lies in the gap to the next row and takes no room
	if (!before || items.value[i].overlay) return ""
	return sameTurn(items.value[i], before) ? PART_GAP : TURN_GAP
}

// Streamed thinking and tool groups render their own status. The fallback is
// reserved for statuses that have no preview item yet.
const lastIsOpenGroup = computed(
	() => conversation.value.running && lastItem.value?.kind === "group",
)
const lastIsLiveThinking = computed(
	() => lastItem.value?.kind === "thinking" && lastItem.value.live,
)
// a message in flight has no server status yet, but the work has started; below a
// steered one, the turn above keeps its own status
const liveLabel = computed(() =>
	conversation.value.running && conversation.value.steering?.length
		? __("Working")
		: liveLabelText(conversation.value.liveLabel) || (conversation.value.sending?.length ? __("Working") : ""),
)
// the raw label: what `liveLabel` says in the reader's language
const liveIcon = computed(() => {
	const raw = conversation.value.running && conversation.value.steering?.length ? "Working" : conversation.value.liveLabel
	return raw === "Thinking" ? ThoughtIcon : liveLabelIcon(raw)
})
// under a thought, a row per call lands closer than a folded run's line does
const statusGap = computed(() => {
	const kind = lastItem.value?.kind
	// where the next line of the work will be; a turn that begins with no message of the user's stands apart from the one before (`ended`)
	if (reading.value) return lastItem.value?.ended ? TURN_GAP : PART_GAP
	if (kind === "thinking" && flow.state.prefs.separateToolCalls) return "-mt-5 pt-1 md:pt-0.5"
	return ["pt-2 md:pt-2.5", kind === "thinking" ? "-mt-5" : kind === "text" ? textGap.value : ""]
})
const showStandaloneStatus = computed(
	() => !!liveLabel.value && !lastIsOpenGroup.value && !lastIsLiveThinking.value,
)
</script>
