<script setup>
// How many of a step's groups show (grammar U9): all, or the first N, with the rest as one row
// "Other" where it can be one number. One editor for the Order section's Show and the Chart tab's
// Slices, which are one setting. Apply gives `{limit, other}` to `done`.
import { computed, ref } from "vue";
import { Switch, TabButtons, TextInput } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import EditorStep from "../builder_shell/editor_step.vue";

const props = defineProps({
	step: { type: Object, required: true },
	// why the rest cannot be one row, Other; empty when it can
	other_why: { type: String, default: "" },
	// a filter on the result comes first: the first N are of the groups it keeps
	after: { type: Boolean, default: false },
	done: { type: Function, required: true },
});

const draft = ref({
	some: Boolean(props.step.limit),
	limit: props.step.limit || 10,
	other: Boolean(props.step.other),
});
const SHOW = [
	{ label: __("All"), value: "all" },
	{ label: __("The first"), value: "some" },
];
const why_not = computed(() => {
	const d = draft.value;
	if (!d.some) return "";
	const n = Number(d.limit);
	return Number.isInteger(n) && n >= 1 ? "" : __("Type how many show: a whole number from 1");
});
function apply() {
	const d = draft.value;
	if (why_not.value) return;
	props.done(
		d.some
			? { limit: Number(d.limit), other: Boolean(d.other) && !props.other_why }
			: { limit: null, other: false }
	);
}
</script>

<template>
	<EditorStep :apply_label="__('Apply')" :why_not="why_not" @apply="apply">
		<div class="flex items-center gap-1.5">
			<TabButtons
				fluid
				class="min-w-0 flex-1"
				:model-value="draft.some ? 'some' : 'all'"
				:options="SHOW"
				:aria-label="__('Show')"
				data-step-focus
				@update:model-value="(v) => (draft.some = v === 'some')"
			/>
			<TextInput
				v-if="draft.some"
				v-model="draft.limit"
				size="sm"
				type="text"
				inputmode="numeric"
				class="w-20"
				:aria-label="__('How many')"
				data-show-limit
			/>
		</div>
		<p v-if="draft.some && after" class="text-sm text-ink-gray-5" data-show-after>
			{{ __("Taken from the groups the filter on the result keeps") }}
		</p>
		<div v-if="draft.some" class="flex flex-col gap-1">
			<Switch
				v-model="draft.other"
				size="sm"
				:label="__('The rest as one row, Other')"
				:disabled="Boolean(other_why)"
				data-show-other
			/>
			<p v-if="other_why" class="text-sm text-ink-gray-5">{{ other_why }}</p>
		</div>
	</EditorStep>
</template>
