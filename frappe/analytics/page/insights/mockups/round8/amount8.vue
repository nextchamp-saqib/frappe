<script setup>
// A condition on a total, as one small editor (choice 41): above or below, and the amount, typed.
// Apply gives { op, value } to `done`.
import { computed, ref } from "vue";
import { TabButtons, TextInput } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import EditorStep from "../../builder_shell/editor_step.vue";

const props = defineProps({
	done: { type: Function, required: true },
	// "₹ " before the amount, or nothing
	money: { type: String, default: "" },
	value: { type: Object, default: null },
});
const op = ref(props.value?.op || "above");
const text = ref(props.value ? String(props.value.value) : "");
const OPS = [
	{ label: __("Above"), value: "above" },
	{ label: __("Below"), value: "below" },
];
const amount = computed(() => Number(String(text.value).replace(/[,\s₹$]/g, "")));
const why_not = computed(() =>
	!String(text.value).trim()
		? __("Type an amount")
		: Number.isFinite(amount.value)
		? ""
		: __("Type a number")
);
const apply = () => !why_not.value && props.done({ op: op.value, value: amount.value });
</script>

<template>
	<EditorStep :apply_label="__('Apply')" :why_not="why_not" @apply="apply">
		<div class="flex items-center gap-1.5" data-amount>
			<TabButtons v-model="op" :options="OPS" data-step-focus />
			<TextInput
				v-model="text"
				class="min-w-0 flex-1"
				size="sm"
				type="text"
				inputmode="numeric"
				:aria-label="__('Amount')"
				data-amount-input
			>
				<template v-if="money" #prefix>
					<span class="text-sm text-ink-gray-5">{{ money.trim() }}</span>
				</template>
			</TextInput>
		</div>
	</EditorStep>
</template>
