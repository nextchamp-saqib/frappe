<script setup>
// A value made of two values, as an editor step (grammar P8): the first value, how they combine
// (÷ × + −), the second, and how the result reads. Each value is picked as a step of its own in
// the same picker, with Back to here. Apply gives the number as state.js holds a Custom
// Expression: the first part, `divide_by` the second, `op`, and `percent` or `format`.
import { computed, ref } from "vue";
import { Button, Select, TextInput } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import EditorStep from "./editor_step.vue";
import { OPERATORS, value_label } from "../explore/state.js";

const props = defineProps({
	// the expression it opens on, or null
	number: { type: Object, default: null },
	// the list a part is picked from (levels.js values_level without this editor)
	parts: { type: Function, required: true },
	pick_field: { type: Function, required: true },
	done: { type: Function, required: true },
	label_of: { type: Function, default: (f) => f },
});

const {
	divide_by,
	op: o,
	format: f,
	label: l,
	percent: p,
	show_as,
	kind,
	...first
} = props.number || {};
const top = ref(props.number ? { kind: "field", ...first } : null);
const below = ref(divide_by || null);
const op = ref(o || "/");
const format = ref(f || (p ? "Percent" : "Number"));
const label = ref(l || "");

const words = (n) => (n ? value_label(n, props.label_of, __) : __("Pick a value"));
const OPS = Object.entries(OPERATORS).map(([value, label]) => ({ value, label }));
const FORMATS = [
	{ value: "Number", label: __("Number") },
	{ value: "Currency", label: __("Amount") },
	{ value: "Percent", label: __("Percent") },
];
async function pick(part) {
	const row = await props.pick_field(props.parts(), null);
	if (!row?.number) return;
	if (part === "top") top.value = { ...row.number };
	else below.value = { ...row.number };
}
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
	...(show_as ? { show_as } : {}),
}));
const why_not = computed(() => {
	if (!top.value) return __("Pick the first value");
	if (!below.value) return __("Pick the second value");
	if (top.value.kind === "saved" || below.value.kind === "saved")
		return __("A saved metric cannot be part of an expression yet");
	return "";
});
function apply() {
	if (why_not.value) return;
	const out = { ...shaped.value };
	if (label.value.trim()) out.label = label.value.trim().replace(/[{}]/g, "");
	props.done(out);
}
</script>

<template>
	<EditorStep
		:why_not="why_not"
		:preview="top && below ? [words(shaped)] : []"
		:apply_label="__('Apply')"
		@apply="apply"
	>
		<div class="flex flex-col gap-1.5">
			<span class="text-xs text-ink-gray-5">{{ __("First value") }}</span>
			<Button
				class="!justify-start"
				:label="words(top)"
				icon-right="lucide-chevron-right"
				data-step-focus
				@click="pick('top')"
			/>
		</div>
		<Select v-model="op" size="sm" :options="OPS" :aria-label="__('How the two combine')" />
		<div class="flex flex-col gap-1.5">
			<span class="text-xs text-ink-gray-5">{{ __("Second value") }}</span>
			<Button
				class="!justify-start"
				:label="words(below)"
				icon-right="lucide-chevron-right"
				@click="pick('below')"
			/>
		</div>
		<label class="flex flex-col gap-1.5 text-xs text-ink-gray-5">
			{{ __("Reads as") }}
			<Select v-model="format" size="sm" :options="FORMATS" />
		</label>
		<label class="flex flex-col gap-1.5 text-xs text-ink-gray-5">
			{{ __("Name") }}
			<TextInput
				v-model="label"
				size="sm"
				:placeholder="top && below ? words(shaped) : __('Its parts')"
			/>
		</label>
	</EditorStep>
</template>
