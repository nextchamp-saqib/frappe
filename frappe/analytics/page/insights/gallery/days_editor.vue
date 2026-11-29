<script setup>
// The gallery's editor step: a new column of the days between two dates (spec part 1), drawn as
// grammar P8 says. Each date is picked as a step of its own in the same popover.
import { computed, ref } from "vue";
import { Button, TextInput } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import EditorStep from "../builder_shell/editor_step.vue";
import { date_fields } from "./sample.js";

const props = defineProps({
	pick_field: { type: Function, required: true },
	done: { type: Function, required: true },
});

const from = ref(null);
const to = ref(null);
const name = ref("");
async function pick(which) {
	const now = which === "from" ? from : to;
	const it = await props.pick_field(date_fields(), now.value?.key);
	if (it) now.value = it;
}
const why_not = computed(() => {
	if (!from.value) return __("Pick the first date");
	if (!to.value) return __("Pick the second date");
	if (from.value.key === to.value.key) return __("Pick two different dates");
	return "";
});
const preview = computed(() => (why_not.value ? [] : ["12 days", "3 days", "0 days", "41 days"]));
const label = computed(
	() => name.value || (from.value && to.value ? `${from.value.label} to ${to.value.label}` : "")
);
</script>

<template>
	<EditorStep
		:preview="preview"
		:preview_label="__('First rows')"
		:why_not="why_not"
		:apply_label="__('Add column')"
		@apply="done({ from: from.key, to: to.key, label })"
	>
		<div class="flex flex-col gap-1.5">
			<span class="text-xs text-ink-gray-5">{{ __("From") }}</span>
			<Button
				class="!justify-start"
				:label="from ? from.label : __('Pick a date')"
				icon-left="lucide-calendar"
				icon-right="lucide-chevron-right"
				data-step-focus
				@click="pick('from')"
			/>
		</div>
		<div class="flex flex-col gap-1.5">
			<span class="text-xs text-ink-gray-5">{{ __("To") }}</span>
			<Button
				class="!justify-start"
				:label="to ? to.label : __('Pick a date')"
				icon-left="lucide-calendar"
				icon-right="lucide-chevron-right"
				@click="pick('to')"
			/>
		</div>
		<label class="flex flex-col gap-1.5 text-xs text-ink-gray-5">
			{{ __("Name") }}
			<TextInput v-model="name" size="sm" :placeholder="label || __('Days between')" />
		</label>
	</EditorStep>
</template>
