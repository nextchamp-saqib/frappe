<script setup>
// Custom Expression: a value made of two values. Label, the value as two picked
// parts with an operator between them, and a format. The parts are picked with the value picker,
// beside the part's button; the engine computes it as a formula over the two (state.js `to_spec`).
import { computed, ref, watch } from "vue";
import { Button, Dialog, FormControl, Select } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import ValuePicker from "./value_picker.vue";
import { OPERATORS, value_label } from "../explore/state.js";

const props = defineProps({
	open: { type: Boolean, default: false },
	// the expression to change, or null for a new one
	number: { type: Object, default: null },
	own: { type: Array, default: () => [] },
	self: { type: String, default: null },
	label_of: { type: Function, default: (f) => f },
});
const emit = defineEmits(["update:open", "save"]);

const label = ref("");
const top = ref(null);
const below = ref(null);
const op = ref("/");
const format = ref("Number");

const picking = ref(null); // {part: "top" | "below", anchor}

watch(
	() => props.open,
	(open) => {
		if (!open) return;
		const n = props.number;
		const { divide_by, op: o, format: f, label: l, percent: p, show_as, ...first } = n || {};
		top.value = n ? first : null;
		below.value = divide_by || null;
		op.value = o || "/";
		format.value = f || (p ? "Percent" : "Number");
		label.value = l || "";
		picking.value = null;
	},
	{ immediate: true }
);

const part_label = (p) => (p ? value_label(p, props.label_of, __) : __("Pick a value"));
const operators = Object.entries(OPERATORS).map(([value, label]) => ({ value, label }));
const formats = [
	{ value: "Number", label: __("Number") },
	{ value: "Currency", label: __("Currency") },
	{ value: "Percent", label: __("Percent") },
];
const shaped = computed(() => ({
	kind: "field",
	...top.value,
	divide_by: below.value,
	...(op.value !== "/" ? { op: op.value } : {}),
	// a ratio in Percent is the ratio × 100 ("25%" for a quarter)
	...(op.value === "/" && format.value === "Percent" ? { percent: true } : {}),
	...(!["Number", "Percent"].includes(format.value) ||
	(format.value === "Percent" && op.value !== "/")
		? { format: format.value }
		: {}),
}));
const placeholder = computed(() =>
	top.value && below.value ? value_label(shaped.value, props.label_of, __) : ""
);

function picked(n) {
	if (picking.value.part === "top") top.value = n;
	else below.value = n;
	picking.value = null;
}
function confirm() {
	const out = { ...shaped.value };
	if (label.value.trim()) out.label = label.value.trim().replace(/[{}]/g, "");
	emit("save", out);
	emit("update:open", false);
}
</script>

<template>
	<Dialog
		:open="open"
		size="md"
		:dismissible="false"
		:title="__('Custom Expression')"
		:actions="[
			{ label: __('Cancel'), onClick: ({ close }) => close() },
			{
				label: __('Confirm'),
				variant: 'solid',
				disabled: !top || !below,
				onClick: confirm,
			},
		]"
		data-explore="custom-expression"
		@update:open="(v) => emit('update:open', v)"
	>
		<div class="flex flex-col gap-4">
			<FormControl
				v-model="label"
				:label="__('Label')"
				:placeholder="placeholder"
				data-expression="label"
			/>
			<div class="flex flex-col gap-1.5">
				<span class="text-xs text-ink-gray-5">{{ __("Value") }}</span>
				<div class="flex items-center gap-2">
					<Button
						class="min-w-0 flex-1 !justify-between"
						:label="part_label(top)"
						icon-right="lucide-chevron-down"
						data-expression="top"
						@click="(e) => (picking = { part: 'top', anchor: e.currentTarget })"
					/>
					<Select
						v-model="op"
						class="!w-16 shrink-0"
						:options="operators"
						data-expression="op"
					/>
					<Button
						class="min-w-0 flex-1 !justify-between"
						:label="part_label(below)"
						icon-right="lucide-chevron-down"
						data-expression="below"
						@click="(e) => (picking = { part: 'below', anchor: e.currentTarget })"
					/>
				</div>
			</div>
			<FormControl
				v-model="format"
				type="select"
				:label="__('Format')"
				:options="formats"
				data-expression="format"
			/>
		</div>
	</Dialog>
	<ValuePicker
		v-if="picking"
		:key="picking.part"
		:anchor="picking.anchor"
		:own="own"
		:self="self"
		:expression="false"
		@pick="picked"
		@close="picking = null"
	/>
</template>
