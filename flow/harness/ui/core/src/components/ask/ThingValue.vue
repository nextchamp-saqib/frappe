<template>
	<!-- one value of a thing: taken values are underlined, dotted, and say where they came from; a doubt is
	     said beside the value it is about -->
	<span class="min-w-0">
		<span
			:class="cell.taken ? 'underline decoration-ink-gray-4 decoration-dotted underline-offset-4' : ''"
			:title="cell.taken ? __('Taken from {0}', [cell.taken]) : null"
			>{{ cell.text }}</span
		>
		<span v-if="cell.doubt && !inTable" class="mt-0.5 flex items-baseline gap-1 text-sm text-ink-amber-8">
			<span class="lucide-triangle-alert size-3 flex-none translate-y-px" aria-hidden="true" />
			<span>{{ doubtWords }}</span>
		</span>
		<span
			v-else-if="cell.doubt"
			class="lucide-triangle-alert ml-1 inline-block size-3 text-ink-amber-6"
			role="img"
			:aria-label="doubtWords"
			:title="doubtWords"
		/>
		<span v-if="cell.taken && showTaken" class="block text-sm text-ink-gray-6">{{ __("Taken from {0}", [cell.taken]) }}</span>
	</span>
</template>

<script setup>
import { computed } from "vue"

import { __ } from "../../translate.js"

// a value is a string, or {text, taken: where it came from, doubt: what is doubtful about it}
const props = defineProps({
	value: { type: [String, Number, Object], default: "" },
	inTable: { type: Boolean, default: false },
	showTaken: { type: Boolean, default: false },
})
const cell = computed(() => (props.value && typeof props.value === "object" ? props.value : { text: props.value ?? "" }))
const doubtWords = computed(() => (typeof cell.value.doubt === "string" ? cell.value.doubt : __("Check this")))
</script>
