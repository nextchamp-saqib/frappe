<template>
	<!-- the words the host's own work wrote for an agent: one line of what they are and when, the words on a press.
	     Where the host can open what they are about, the line does that and a chevron beside it opens the words. -->
	<div class="min-w-0 text-base">
		<div class="flex w-full min-w-0 items-center gap-2.5 text-ink-gray-5">
			<button
				type="button"
				class="flex min-w-0 items-center gap-2.5 rounded-4 text-left hover:text-ink-gray-7 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-outline-gray-3"
				:class="!opens && 'w-full'"
				:aria-expanded="open"
				:aria-label="opens ? __('Show the words') : null"
				@click="open = !open"
			>
				<span class="lucide-chevron-right size-3.5 flex-none transition-transform" :class="open && 'rotate-90'" aria-hidden="true" />
				<span v-if="!opens" class="min-w-0 truncate">{{ line }}</span>
			</button>
			<button
				v-if="opens"
				type="button"
				class="min-w-0 truncate rounded-4 text-left hover:text-ink-gray-7 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-outline-gray-3"
				@click="flow.options.openSource?.(source)"
			>
				{{ line }}
			</button>
		</div>
		<p v-if="open" class="m-0 mt-1.5 whitespace-pre-line pl-6 text-p-base text-ink-gray-6">{{ source.text }}</p>
	</div>
</template>

<script setup>
import { computed, inject, ref } from "vue"
import { __ } from "../translate.js"

const props = defineProps({ source: { type: Object, required: true }, ts: { type: [Number, String], default: null } })
const flow = inject("flow")
const open = ref(false)
// a host that knows what its words are says it; else the line they came with
const line = computed(() => flow.options?.sourceLine?.(props.source, props.ts) || props.source.line)
const opens = computed(() => Boolean(flow.options?.openSource && flow.options?.sourceOpens?.(props.source)))
</script>
