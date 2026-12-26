<!-- Rendered markdown: prose chunks stay sanitized v-html, top-level code
     blocks become CodeBlock components, top-level tables get their own scroll
     box. A list or quote holding code renders each item through this component.
     Spacing lives on .flow-md-seg, a table's on .flow-md-table. -->
<template>
	<div class="flow-md" @click="openLink">
		<template v-for="(seg, i) in parts" :key="i">
			<CodeBlock v-if="seg.type === 'code'" class="flow-md-seg" :code="seg.code" :lang="seg.lang" />
			<!-- the scroll box outlives each streamed re-render, so it keeps its scroll -->
			<div v-else-if="seg.type === 'table'" class="flow-md-table" v-html="seg.html" />
			<ol v-else-if="seg.type === 'list' && seg.ordered" :start="seg.start">
				<li v-for="(item, j) in shown(seg, i)" :key="j"><MarkdownContent :segments="item" /></li>
			</ol>
			<ul v-else-if="seg.type === 'list'">
				<li v-for="(item, j) in shown(seg, i)" :key="j"><MarkdownContent :segments="item" /></li>
			</ul>
			<blockquote v-else-if="seg.type === 'quote'"><MarkdownContent :segments="seg.segments" /></blockquote>
			<div v-else class="flow-md-seg" v-html="seg.html" />
			<button v-if="seg.type === 'list' && folded(seg, i)" type="button" class="flow-md-more mb-2 flex items-center gap-1 rounded-4 text-base text-ink-gray-6 hover:text-ink-gray-8 max-md:min-h-11" @click="opened[i] = true">
				{{ __("Show all {0}", [seg.items.length]) }}<span class="lucide-chevron-down size-4" aria-hidden="true" />
			</button>
		</template>
	</div>
</template>

<script setup>
import { computed, inject, reactive } from "vue"

import { __ } from "../translate.js"

import { renderMarkdownSegments } from "../markdown.js"
import CodeBlock from "./CodeBlock.vue"

const props = defineProps({
	text: { type: String, default: "" },
	// already split, for a list item or quote
	segments: { type: Array, default: null },
	// a person typed it: its lines stay lines and its tags show
	asTyped: Boolean,
	stillTyping: Boolean,
})

// With `reading`, a list longer than eight items shows its first five and "Show all N" (a reader has the list's start; the rest is one press away)
const FIRST = 5
const LONG = 8
const opened = reactive({})
const folded = (seg, i) => !!flow?.options?.reading && !props.asTyped && !props.stillTyping && !props.segments && seg.items.length > LONG && !opened[i]
const shown = (seg, i) => (folded(seg, i) ? seg.items.slice(0, FIRST) : seg.items)

const parts = computed(() => props.segments ?? renderMarkdownSegments(props.text, { asTyped: props.asTyped, foldLists: flow?.options?.reading && !props.asTyped && !props.stillTyping ? LONG : 0 }))

const flow = inject("flow", null)

// A host app says which links are its own pages by providing `flowOpenLink(url)`: it opens one itself,
// in place, and answers true. Every link is drawn for a new tab, so without this an app's own would be too.
const openOwn = inject("flowOpenLink", null)

function openLink(event) {
	if (event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return
	const link = event.target.closest?.("a[href]")
	const href = link?.getAttribute("href")
	if (!href) return
	if (openOwn && URL.canParse(href, window.location.href) && openOwn(new URL(href, window.location.href))) return event.preventDefault()
}
</script>
