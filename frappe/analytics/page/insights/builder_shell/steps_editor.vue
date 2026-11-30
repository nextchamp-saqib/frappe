<script setup>
// A number grouped in steps of a size, as an editor step (grammar P8): the size, where the steps
// start and, if the person wants, where they end; the rest is one group, "… and more". The grey
// line shows the groups it makes. Apply gives the ranges as state.js `ranges_column` takes them.
import { computed, ref } from "vue";
import { TextInput } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import EditorStep from "./editor_step.vue";
import { site_number, steps_problem, steps_ranges } from "../explore/ranges.js";
import { useHost } from "@framework/ui/island";

const props = defineProps({
	// { size, from, to } it holds now
	steps: { type: Object, default: null },
	done: { type: Function, required: true },
});

const num = site_number(useHost());
const draft = ref({ size: "", from: 0, to: "", ...(props.steps || {}) });
const why_not = computed(() => steps_problem(draft.value, __));
const preview = computed(() =>
	why_not.value ? [] : steps_ranges(draft.value, __, num).map((r) => r[2])
);
function apply() {
	if (!why_not.value) props.done(steps_ranges(draft.value, __, num));
}
</script>

<template>
	<EditorStep
		:why_not="why_not"
		:apply_label="__('Apply')"
		:preview="preview"
		:preview_label="__('Its groups')"
		@apply="apply"
	>
		<label class="flex flex-col gap-1.5">
			<span class="text-xs text-ink-gray-5">{{ __("Each step") }}</span>
			<TextInput
				v-model="draft.size"
				size="sm"
				inputmode="decimal"
				data-step-focus
				data-steps-size
			/>
		</label>
		<div class="grid grid-cols-2 gap-1.5">
			<label class="flex flex-col gap-1.5">
				<span class="text-xs text-ink-gray-5">{{ __("From") }}</span>
				<TextInput v-model="draft.from" size="sm" inputmode="decimal" data-steps-from />
			</label>
			<label class="flex flex-col gap-1.5">
				<span class="text-xs text-ink-gray-5">{{ __("To") }}</span>
				<TextInput v-model="draft.to" size="sm" inputmode="decimal" data-steps-to />
			</label>
		</div>
		<p v-if="draft.to === '' || draft.to === null" class="text-xs text-ink-gray-5">
			{{ __("With no end: ten steps, then the rest as one group") }}
		</p>
	</EditorStep>
</template>
