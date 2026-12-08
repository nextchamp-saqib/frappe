<script setup>
// A condition on a value (choice 41 B), one step of the value's list: above or below, and the
// amount, typed. Apply gives { op: "above" | "below", value } to `done`.
import { computed, ref } from "vue";
import { TabButtons, TextInput } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import EditorStep from "../builder_shell/editor_step.vue";
import { parse_number } from "../builder_shell/item_summary.js";

const props = defineProps({
	done: { type: Function, required: true },
	// the condition it holds now: { op, value }
	value: { type: Object, default: null },
	// the value's one currency mark ("₹"), before the amount
	money: { type: String, default: "" },
});
const op = ref(props.value?.op || "above");
const text = ref(props.value ? String(props.value.value) : "");
const OPS = [
	{ label: __("Above"), value: "above" },
	{ label: __("Below"), value: "below" },
];
const amount = computed(() => parse_number(text.value));
const why_not = computed(() =>
	!String(text.value).trim()
		? __("Type an amount")
		: amount.value === null
		? __("Type a number")
		: ""
);
const apply = () => !why_not.value && props.done({ op: op.value, value: amount.value });
</script>

<template>
	<EditorStep :apply_label="__('Apply')" :why_not="why_not" @apply="apply">
		<div class="flex items-center gap-1.5" data-keep-only>
			<TabButtons v-model="op" :options="OPS" data-step-focus />
			<TextInput
				v-model="text"
				class="min-w-0 flex-1"
				size="sm"
				type="text"
				inputmode="decimal"
				:aria-label="__('Amount')"
				data-keep-amount
			>
				<template v-if="money" #prefix>
					<span class="text-sm text-ink-gray-5">{{ money }}</span>
				</template>
			</TextInput>
		</div>
	</EditorStep>
</template>
