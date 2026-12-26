<template>
	<!-- the thing asked about: one line that opens to itself, in the thread or, when that is too tall, beside the chat -->
	<div
		ref="root"
		class="min-w-0 rounded-8 border border-outline-gray-2 bg-surface-white"
		:class="(open && !beside) || flow.options?.thingView ? 'w-full' : 'w-full max-w-[34rem]'"
	>
		<button
			type="button"
			data-thing-line
			class="flex w-full min-w-0 items-center gap-2.5 rounded-8 px-3 py-2 text-left hover:bg-surface-gray-1 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-outline-gray-3"
			:aria-expanded="beside ? null : open"
			:disabled="!opens"
			@click="toggle"
		>
			<span class="size-4 flex-none text-ink-gray-6" :class="ICONS[thing.kind] ?? 'lucide-file-text'" aria-hidden="true" />
			<!-- the title and its state wrap as one: on a phone the state goes under the title rather than cutting it -->
			<span class="flex min-w-0 flex-1 flex-wrap items-baseline gap-x-2.5">
				<span class="min-w-0 break-words text-base-medium text-ink-gray-8">{{ thing.title }}</span>
				<span v-if="line" class="whitespace-nowrap text-sm tabular-nums text-ink-gray-6">{{ line }}</span>
			</span>
			<span v-if="!open && doubtCount" class="flex-none text-sm text-ink-amber-8">
				{{ doubtCount === 1 ? __("1 to check") : __("{0} to check", [doubtCount]) }}
			</span>
			<span
				v-if="opens"
				class="size-4 flex-none text-ink-gray-6 transition-transform"
				:class="beside ? 'lucide-panel-right' : ['lucide-chevron-right', open ? 'rotate-90' : '']"
				aria-hidden="true"
			/>
		</button>
		<div v-if="open && !beside" ref="body" class="border-t border-outline-gray-1 px-3 pb-3 pt-2.5">
			<ThingParts :parts="thing.parts" />
		</div>
	</div>
</template>

<script setup>
import { computed, inject, nextTick, ref } from "vue"

import ThingParts from "./ThingParts.vue"
import { ICONS, doubts, standing } from "./thing.js"
import { __ } from "../../translate.js"

// `card` is the ask as the app sent it; `id` the call it is for
const props = defineProps({
	card: { type: Object, required: true },
	id: { type: String, required: true },
})
const flow = inject("flow")
const root = ref(null)
const thing = computed(() => props.card.thing ?? {})
const opens = computed(() => !!thing.value.parts?.length)
const doubtCount = computed(() => doubts(thing.value))
const line = computed(() => standing(thing.value))

// beside: the app said so (a long table), or open in the thread it would take more than half of it
const tooTall = ref(false)
const beside = computed(() => thing.value.open === "beside" || tooTall.value)
const open = ref(false)

function measure() {
	const el = root.value
	if (!el) return
	const thread = el.closest("[data-flow-thread]")
	const room = (thread?.clientHeight || window.innerHeight) / 2
	if (el.offsetHeight > room) {
		tooTall.value = true
		open.value = false
		return true
	}
	return false
}

function toggle() {
	if (!opens.value) return
	if (beside.value) return flow.openAsk(props.id, props.card)
	open.value = !open.value
	if (open.value)
		nextTick(() => {
			if (measure()) return flow.openAsk(props.id, props.card)
			// opened in the thread, its last line and the answer under it stay above the reply box
			// (the thread's scroll padding is the box's height)
			const ask = root.value?.closest("[data-ask]") ?? root.value
			ask?.scrollIntoView?.({ block: "nearest", behavior: "smooth" })
		})
}

</script>
