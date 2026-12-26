<template>
	<!-- the foot of what is not held yet: it brings the runs before the first one when the reader comes near the top, or on a click -->
	<div v-if="flow.state.earlier.more" ref="root" class="flex h-9 items-center justify-center">
		<button
			type="button"
			class="flex items-center gap-1.5 rounded-4 px-2 py-1 text-sm text-ink-gray-5 hover:text-ink-gray-7 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-outline-gray-3 max-md:min-h-11"
			:aria-disabled="flow.state.earlier.loading || null"
			:aria-busy="flow.state.earlier.loading || null"
			@click="more"
		>
			<span v-if="flow.state.earlier.loading" class="lucide-loader-circle size-3.5 animate-spin" aria-hidden="true" />
			{{ flow.state.earlier.loading ? __("Loading earlier turns") : __("Earlier turns") }}
		</button>
	</div>
</template>

<script setup>
import { inject, nextTick, onBeforeUnmount, ref, watch } from "vue"

import { __ } from "../translate.js"

// how far above the view the row is when it starts to load, in px: the reader meets rows, not the loader
const NEAR = 600
const props = defineProps({ scroller: { type: Object, default: null } })
const flow = inject("flow")
const root = ref(null)

// a row in view, and where it stands in the view: the user's message nearest the bottom of the view, whose key holds as rows are added
// (a turn's own rows are keyed by their place in it and may be drawn again), else the last row. A row below the new ones moves by the
// height added; one above them (a host's opening, first in the thread) never moves and would hold nothing
function inView() {
	const el = props.scroller
	if (!el) return null
	const box = el.getBoundingClientRect()
	let last = null
	let said = null
	for (const row of el.querySelectorAll("[data-item]")) {
		const at = row.getBoundingClientRect().top - box.top
		if (at >= box.height) break
		if (at < 0) continue
		last = { key: row.dataset.item, at }
		if (row.dataset.item.startsWith("u:")) said = last
	}
	return said ?? last
}

// the row again, drawn or not again since
function rowOf(el, key) {
	return [...el.querySelectorAll("[data-item]")].find((row) => row.dataset.item === key) ?? null
}

// the page loads above the view and the reader stays on the words they read: that row is put back where it stood, and once more
// when the rows below the new ones have settled (markdown and code draw after their first frame)
let busy = false
async function more() {
	if (busy) return
	busy = true
	let came = false
	try {
		const el = props.scroller
		let held = null
		came = await flow.loadEarlier({ arrives: () => (held = inView()) })
		if (came && el && held) {
			const hold = () => {
				const row = rowOf(el, held.key)
				if (row) el.scrollTop += row.getBoundingClientRect().top - el.getBoundingClientRect().top - held.at
			}
			await nextTick()
			hold()
			// a browser that keeps the place by itself does this part, and the reader may be scrolling again
			if (!globalThis.CSS?.supports?.("overflow-anchor", "auto")) requestAnimationFrame(() => requestAnimationFrame(hold))
		}
	} finally {
		busy = false
	}
	// still near the top (a short thread, a long one never scrolled): the next page comes at once; a page that failed waits for the click
	// (only while there is hardly more than a view to scroll: a long one waits for the reader to come back to the top)
	if (!came) return
	await nextTick()
	if (near() && props.scroller.scrollHeight <= props.scroller.clientHeight * 2) more()
}

function near() {
	const el = props.scroller
	const mark = root.value
	if (!el || !mark || flow.state.earlier.loading || flow.state.loading) return false
	return mark.getBoundingClientRect().bottom > el.getBoundingClientRect().top - NEAR
}

let watcher = null
const check = async () => {
	if (near()) await more()
}
// the row is watched against the scroller (not the window, which would not see it above a view it is clipped by)
watch(
	[() => props.scroller, root],
	([el, mark]) => {
		watcher?.disconnect()
		watcher = null
		if (!el || !mark) return
		watcher = new IntersectionObserver(check, { root: el, rootMargin: `${NEAR}px 0px 0px 0px` })
		watcher.observe(mark)
	},
	{ immediate: true, flush: "post" },
)
onBeforeUnmount(() => watcher?.disconnect())
</script>
