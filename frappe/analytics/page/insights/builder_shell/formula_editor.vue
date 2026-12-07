<script setup>
// A Formula value's editor step (grammar U5 and P8, choice 13 pick A): its name, and one line of
// chips: the chart's other values by their labels, its own parts, signs, brackets and numbers.
// The box is formula_box.vue. The unit follows the formula until the
// person picks one. What it gives on the result's last row shows under it; the foot says in words
// why it cannot be applied yet. A part of its own is picked as a step of the same picker (P8).
// Tokens: explore/formula.js.
import { computed, onMounted, ref } from "vue";
import { Button, TabButtons, TextInput } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import EditorStep from "./editor_step.vue";
import FormulaBox from "./formula_box.vue";
import {
	evaluate,
	problem,
	said_names,
	shown_times,
	unit_of,
	unknown_name,
} from "../explore/formula.js";

const props = defineProps({
	// the formula it opens on, or null for a new one
	number: { type: Object, default: null },
	// the step's other values: [{ id, label, format }]
	values: { type: Array, required: true },
	// a part's words: "Sum of Grand Total"
	part_label: { type: Function, required: true },
	// a part's format ("currency", "number"), for the unit
	part_format: { type: Function, default: () => "number" },
	// picks a value of the step's source as a part of the formula's own; null when left
	pick_part: { type: Function, required: true },
	// what narrows the formula's own parts and not the step's values ("Only where…"), in words
	narrowed_by: { type: String, default: "" },
	// the result's last row: { label, value_of(token), currency? }, or one such per row of its
	// last period where a group keeps currencies apart (one per currency); or null
	sample: { type: [Object, Array], default: null },
	// (value, unit, currency) => its text, as the result's table writes it
	format_value: {
		type: Function,
		default: (x, unit) =>
			x.toLocaleString(undefined, { maximumFractionDigits: 2 }) +
			(unit === "percent" ? "%" : ""),
	},
	done: { type: Function, required: true },
	// a second button beside Apply ("Save as Metric"), given the formula as Apply gives it, so what
	// can be done to it is not a Back away (ticket 221)
	secondary_label: { type: String, default: "" },
	secondary: { type: Function, default: null },
});

const label = ref(props.number?.label || "");
const tokens = ref([...(props.number?.tokens || [])]);
const parts = ref([...(props.number?.parts || [])]);
const chosen = ref(props.number?.format || "");

const by_id = computed(() => new Map(props.values.map((v) => [v.id, v])));
const name = (t) =>
	t.v
		? by_id.value.get(t.v)?.label ?? __("(removed)")
		: props.part_label(parts.value[t.part]) || __("(removed)");

// -- the box
const box = ref(null);
// a number still being typed counts as typed
const typed = ref("");
// what a chip can name: the step's other values, then the formula's own parts. An own part that
// reads what a value of the step reads is offered once, as that value; one the formula narrows
// says by what, so two chips of one name never differ unsaid
const choices = computed(() => {
	const shown = new Set(props.values.map((v) => v.label));
	return [
		...props.values.map((v) => ({ key: `v:${v.id}`, label: v.label, token: { v: v.id } })),
		...parts.value
			.map((p, k) => ({
				key: `part:${k}`,
				label: props.part_label(p),
				hint: props.narrowed_by
					? __("only where {0}", [props.narrowed_by])
					: __("its own"),
				token: { part: k },
			}))
			.filter((c) => props.narrowed_by || !shown.has(c.label)),
	];
});
const gone = (t) => (t.v ? !by_id.value.has(t.v) : !parts.value[t.part]);
async function add_part() {
	const n = await props.pick_part();
	if (!n) return;
	parts.value.push(n);
	box.value?.push({ part: parts.value.length - 1 });
}

// -- the unit: an amount, a number or a percent, as the formula gives it until picked
const format_of = (t) =>
	t.v ? by_id.value.get(t.v)?.format || "number" : props.part_format(parts.value[t.part]);
// a number still being typed counts as typed
const line = computed(() =>
	/^\d+(\.\d+)?$/.test(typed.value.trim())
		? [...tokens.value, { n: typed.value.trim() }]
		: tokens.value
);
const guessed = computed(() => unit_of(line.value, format_of));
const UNITS = [
	{ label: __("Amount"), value: "currency" },
	{ label: __("Number"), value: "number" },
	{ label: __("Percent"), value: "percent" },
];
const unit = computed({
	get: () => chosen.value || guessed.value,
	set: (v) => (chosen.value = v === guessed.value ? "" : v),
});

// -- what it gives, and why it cannot be applied
const missing = computed(() =>
	tokens.value.some((t) =>
		t.v ? !by_id.value.has(t.v) : t.part !== undefined && !parts.value[t.part]
	)
);
const why_not = computed(() => {
	if (!label.value.trim()) return __("Give the formula a name.");
	if (missing.value) return __("A value it names was removed: take it out.");
	return (
		unknown_name(typed.value, said_names(choices.value), __("value"), __) ||
		problem(line.value, __)
	);
});
const samples = computed(() =>
	!props.sample ? [] : Array.isArray(props.sample) ? props.sample : [props.sample]
);
// in its unit, each row in its own currency: "₹ 18,34,09,368.70 · $ 5,417,856.23" (U5)
const preview = computed(() => {
	if (!samples.value.length || problem(line.value, __) || missing.value) return [];
	if (line.value.some((t) => t.part !== undefined)) return [];
	const many = samples.value.length > 1;
	return samples.value.map((s) => {
		const x = evaluate(line.value, s.value_of);
		const text =
			x === null
				? __("cannot be worked out (÷ 0, or a value has no number)")
				: props.format_value(
						x * shown_times(line.value, unit.value, format_of),
						unit.value,
						s.currency || null
				  );
		// one per currency says whose it is when its text does not
		return many && !(unit.value === "currency" && s.currency) ? `${s.label}: ${text}` : text;
	});
});
const preview_label = computed(() =>
	samples.value.length === 1 ? samples.value[0].label || "" : ""
);

function apply(then = props.done) {
	if (why_not.value) return;
	box.value?.flush_number();
	// parts the line no longer names go, and the rest are named by their new place
	const used = [...new Set(tokens.value.filter((t) => t.part !== undefined).map((t) => t.part))];
	const out = {
		...(props.number || {}),
		kind: "formula",
		label: label.value.trim(),
		tokens: tokens.value.map((t) =>
			t.part !== undefined ? { part: used.indexOf(t.part) } : t
		),
		parts: used.map((k) => parts.value[k]),
	};
	if (chosen.value) out.format = chosen.value;
	else delete out.format;
	if (!out.parts.length) delete out.parts;
	then(out);
}

const root = ref(null);
// a new formula starts at its name; one reopened starts in its line, so Backspace acts at once
onMounted(() =>
	setTimeout(() => {
		if (props.number) box.value?.focus();
		else root.value?.querySelector("input")?.focus({ preventScroll: true });
	})
);
</script>

<template>
	<div ref="root" class="flex min-w-0 flex-1 flex-col" data-formula-editor>
		<EditorStep
			:preview="preview"
			:preview_label="preview_label"
			:why_not="why_not"
			:apply_label="number ? __('Apply') : __('Add formula')"
			:secondary_label="secondary ? secondary_label : ''"
			@apply="apply()"
			@secondary="apply(secondary)"
		>
			<label class="flex flex-col gap-1.5">
				<span class="text-xs text-ink-gray-5">{{ __("Name") }}</span>
				<TextInput
					v-model="label"
					size="sm"
					:placeholder="__('Name the formula')"
					data-formula-name
				/>
			</label>
			<FormulaBox
				ref="box"
				v-model:tokens="tokens"
				v-model:typed="typed"
				:choices="choices"
				:name="name"
				:missing="gone"
				:placeholder="__('Type a value\'s name, a sign, a number')"
				@apply="apply"
			>
				<template #add>
					<Button
						size="sm"
						variant="ghost"
						icon-left="lucide-plus"
						:label="__('Value of its own…')"
						:tooltip="__('A count or a sum the formula uses, not shown on its own')"
						data-formula-part
						@click="add_part"
					/>
				</template>
			</FormulaBox>
			<div class="flex flex-col gap-1.5">
				<span class="text-xs text-ink-gray-5">{{
					chosen ? __("Show as") : __("Show as (follows the formula)")
				}}</span>
				<TabButtons v-model="unit" :options="UNITS" fluid data-formula-unit />
			</div>
		</EditorStep>
	</div>
</template>
