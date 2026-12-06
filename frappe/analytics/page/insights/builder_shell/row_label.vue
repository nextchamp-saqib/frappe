<script setup>
// A row's name in a picker, with its grey hint at the right when it has one (grammar P3); the hint
// gives way before the name. A linked record's field reads as its field, with the record as its
// hint: "Posting Date   Inter Company Invoice Ref…". The field is what tells such rows apart, so
// it is never the part cut (164 second round).
import { computed } from "vue";
import { path_parts } from "./option_list.js";

const props = defineProps({
	label: { type: [String, Number], default: "" },
	hint: { type: String, default: "" },
	// a hint that says how the row reads ("at month end"): the name gives way to it instead
	whole_hint: { type: Boolean, default: false },
});
const parts = computed(() => path_parts(props.label));
const name = computed(() => (parts.value ? parts.value.field : String(props.label ?? "")));
const grey = computed(() => [parts.value?.record, props.hint].filter(Boolean).join(" · "));
</script>

<template>
	<span v-if="grey && whole_hint" class="flex min-w-0 items-center gap-2">
		<span class="min-w-0 truncate leading-tighter">{{ name }}</span>
		<span class="ml-auto shrink-0 whitespace-nowrap text-sm text-ink-gray-5">{{ grey }}</span>
	</span>
	<span v-else-if="grey" class="flex min-w-0 items-center gap-2">
		<span class="max-w-full shrink-0 truncate leading-tighter">{{ name }}</span>
		<span class="ml-auto min-w-0 truncate text-sm text-ink-gray-5">{{ grey }}</span>
	</span>
	<span v-else class="block truncate leading-tighter">{{ name }}</span>
</template>
