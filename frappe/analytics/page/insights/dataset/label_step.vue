<script setup>
// A column's label, set in its type picker (an editor step, grammar P8): the words a chart's axis,
// a picker and a table head show for it. Blank goes back to the label made from its name.
import { computed, onMounted, ref } from "vue";
import { TextInput } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import EditorStep from "../builder_shell/editor_step.vue";

const props = defineProps({
	label: { type: String, default: "" },
	// the label made from its name, which a blank one goes back to
	made: { type: String, default: "" },
	done: { type: Function, required: true },
});
const text = ref(props.label);
const box = ref(null);
onMounted(() => box.value?.querySelector("input")?.focus());
const why_not = computed(() => (text.value.trim().length > 140 ? __("At most 140 letters") : ""));
</script>

<template>
	<EditorStep :why_not="why_not" @apply="done(text.trim() || made)">
		<div ref="box" data-label-step>
			<TextInput v-model="text" :placeholder="made" :aria-label="__('Label')" />
		</div>
		<p class="text-p-sm text-ink-gray-5">
			{{ __("What a chart, a picker and a table call this column.") }}
		</p>
	</EditorStep>
</template>
