<script setup>
// An editor step of the Chart tab (grammar P8): a text (a title, an axis's title), a number (where
// the axis starts, the slices before Others), a series' mark and axis, or a reference line's
// label and value. Its parts are small labelled controls; the foot says why it cannot be applied
// yet, beside Apply. `done` gets the value: a text, a number or null, {type, axis}, {label, value}.
import { computed, ref } from "vue";
import { TabButtons, TextInput, Textarea } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import EditorStep from "./editor_step.vue";
import { read_number } from "./chart_options.js";

const props = defineProps({
	// text | long_text | number | series | line
	kind: { type: String, required: true },
	title: { type: String, default: "" },
	value: { default: null },
	placeholder: { type: String, default: "" },
	// a number's least, and the words for no number ("Follows the data")
	least: { type: Number, default: null },
	most: { type: Number, default: null },
	// series: the marks it may take, and why it may not take the right axis ("" when it may)
	marks: { type: Array, default: () => ["bar", "line", "area"] },
	axis_why_not: { type: String, default: "" },
	// series: what a pick of the axis does beside it ("" for the general words)
	axis_note: { type: String, default: "" },
	// a line: why it is not drawn as set ("" when it is)
	line_note: { type: String, default: "" },
	apply_label: { type: String, default: "" },
	done: { type: Function, required: true },
});

const text = ref(
	props.kind === "number"
		? props.value ?? ""
		: props.kind === "line"
		? props.value?.label || ""
		: props.value || ""
);
const at = ref(props.kind === "line" ? props.value?.value ?? "" : "");
const mark = ref(props.value?.type || props.marks[0]);
const axis = ref(props.value?.axis || "y");

const MARK = { bar: __("Bar"), line: __("Line"), area: __("Area") };
const mark_options = computed(() => props.marks.map((m) => ({ label: MARK[m], value: m })));
const axis_options = computed(() => [
	{ label: __("Left"), value: "y" },
	{ label: __("Right"), value: "y2", disabled: !!props.axis_why_not },
]);

const why_not = computed(() => {
	if (props.kind === "number" && String(text.value).trim() !== "") {
		const n = read_number(text.value);
		if (n === null) return __("Type a number, or leave it empty");
		if (props.least !== null && n < props.least) return __("At least {0}", [props.least]);
		if (props.most !== null && n > props.most) return __("At most {0}", [props.most]);
	}
	// as long as the saved options take (spec.py's reader)
	const longest = props.kind === "long_text" ? 1000 : 140;
	if (
		["text", "long_text", "line"].includes(props.kind) &&
		String(text.value).trim().length > longest
	)
		return __("At most {0} characters", [longest]);
	if (props.kind === "line" && read_number(at.value) === null)
		return String(at.value).trim()
			? __("Type a number for where it sits")
			: __("Type where it sits");
	return "";
});

function apply() {
	if (why_not.value) return;
	if (props.kind === "number")
		return props.done(String(text.value).trim() === "" ? null : read_number(text.value));
	if (props.kind === "series") return props.done({ type: mark.value, axis: axis.value });
	if (props.kind === "line")
		return props.done({ label: String(text.value).trim(), value: read_number(at.value) });
	props.done(String(text.value).trim());
}
</script>

<template>
	<EditorStep
		:why_not="why_not"
		:apply_label="apply_label || __('Apply')"
		:data-option-editor="kind"
		@apply="apply"
	>
		<p v-if="title" class="text-sm font-medium text-ink-gray-8">{{ title }}</p>
		<TextInput
			v-if="kind === 'text'"
			v-model="text"
			size="sm"
			:placeholder="placeholder"
			data-step-focus
		/>
		<Textarea
			v-else-if="kind === 'long_text'"
			v-model="text"
			size="sm"
			:rows="3"
			:placeholder="placeholder"
			data-step-focus
		/>
		<TextInput
			v-else-if="kind === 'number'"
			v-model="text"
			size="sm"
			inputmode="decimal"
			:placeholder="placeholder"
			data-step-focus
		/>
		<template v-else-if="kind === 'series'">
			<div class="flex flex-col gap-1.5">
				<span class="text-xs text-ink-gray-5">{{ __("Drawn as") }}</span>
				<TabButtons v-model="mark" :options="mark_options" fluid data-step-focus />
			</div>
			<div class="flex flex-col gap-1.5">
				<span class="text-xs text-ink-gray-5">{{ __("Read against") }}</span>
				<TabButtons v-model="axis" :options="axis_options" fluid />
				<p class="text-sm text-ink-gray-5">
					{{
						axis_why_not ||
						axis_note ||
						__(
							"A number of another unit (a count beside amounts) reads best on the right axis."
						)
					}}
				</p>
			</div>
		</template>
		<template v-else-if="kind === 'line'">
			<label class="flex flex-col gap-1.5">
				<span class="text-xs text-ink-gray-5">{{ __("At") }}</span>
				<TextInput
					v-model="at"
					size="sm"
					inputmode="decimal"
					:placeholder="__('A number on the value axis')"
					data-step-focus
				/>
			</label>
			<label class="flex flex-col gap-1.5">
				<span class="text-xs text-ink-gray-5">{{ __("Label") }}</span>
				<TextInput v-model="text" size="sm" :placeholder="__('Target')" />
			</label>
			<p v-if="line_note" class="text-sm text-ink-gray-5" data-line-note>{{ line_note }}</p>
		</template>
	</EditorStep>
</template>
