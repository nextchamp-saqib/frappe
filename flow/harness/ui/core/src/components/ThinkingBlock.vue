<template>
	<div>
		<!-- row metrics and typography mirror ThoughtStep exactly: when this block
		     merges into a tool group it swaps components without moving a pixel -->
		<button class="flow-row group flex w-full cursor-pointer items-baseline gap-2.5 py-2 text-left md:py-2.5" @click="open = !open">
			<StepLabel :icon="ThoughtIcon" opens :open="open">
				<span class="flow-step-text text-base text-ink-gray-6 group-hover:text-ink-gray-8" :class="live ? 'flow-shimmer' : ''">{{
					live ? __("Thinking") : __("Thought")
				}}</span>
			</StepLabel>
		</button>
		<div
			v-if="open"
			class="flow-thought mt-2 border-l-2 border-outline-gray-2 pl-3 text-base leading-relaxed text-ink-gray-6"
		>
			<span v-if="block.redacted" class="italic">{{ __("Thinking is encrypted for this model.") }}</span>
			<MarkdownContent v-else :text="block.thinking" />
		</div>
	</div>
</template>

<script setup>

import { usePanelOpen } from "../panels.js"
import { __ } from "../translate.js"
import StepLabel from "./StepLabel.vue"
import MarkdownContent from "./MarkdownContent.vue"
import ThoughtIcon from "./ThoughtIcon.vue"

const props = defineProps({
	id: { type: String, required: true },
	block: { type: Object, required: true },
	live: { type: Boolean, default: false },
})

const open = usePanelOpen(() => props.id)
</script>
