<template>
	<!-- the thing asked about, beside the chat: what it holds -->
	<div ref="root" tabindex="-1" class="flex min-h-0 flex-1 flex-col outline-none" :data-ask-beside="tab.callId" @keydown.escape="close">
		<div class="min-h-0 flex-1 overflow-y-auto px-5 py-4">
			<div class="mb-3 flex min-w-0 items-baseline gap-2">
				<span class="min-w-0 flex-1 text-lg-medium text-ink-gray-9">{{ thing.title }}</span>
				<span v-if="line" class="flex-none whitespace-nowrap text-base tabular-nums text-ink-gray-5">{{ line }}</span>
			</div>
			<ThingParts :parts="thing.parts" />
		</div>
	</div>
</template>

<script setup>
import { computed, inject, nextTick, onMounted, ref } from "vue"

import ThingParts from "./ThingParts.vue"
import { standing } from "./thing.js"

// an `ask` tab of the workspace: {callId, card}
const props = defineProps({ tab: { type: Object, required: true } })
const flow = inject("flow")
const root = ref(null)
const card = computed(() => props.tab.card)
const thing = computed(() => card.value?.thing ?? {})
const line = computed(() => standing(thing.value))
// Escape closes the panel, and the keyboard goes back to the thing's line in the thread
function close() {
	// taken before the panel goes: a removed node's root is itself, not the chat's shadow root
	const node = root.value?.getRootNode?.() ?? document
	flow.closeFile(props.tab.path)
	nextTick(() => {
		node.querySelector?.(`[data-ask="${CSS.escape(props.tab.callId)}"] [data-thing-line]`)?.focus()
	})
}
// opened, the panel takes the keyboard, so Escape closes it
onMounted(() => nextTick(() => root.value?.focus({ preventScroll: true })))

</script>
