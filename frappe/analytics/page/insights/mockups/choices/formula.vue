<script setup>
// Choice 13: a formula over the chart's values (spec part 10), on UR22: collection rate each
// month, (billed − owed) ÷ billed × 100, drawn on the right axis over the two sums. Rename a
// value, or remove one the formula uses: the formula follows, breaks, or asks first.
//   A  the values are chips in the formula   B  plain text by the values' names
//   C  ready-made shapes in words
import { computed, reactive, ref } from "vue";
import { Button, Popover, TextInput } from "frappe-ui";
import { BarChart, ChartCard } from "frappe-ui/charts";
import { translate as __ } from "@framework/ui/utils";

import { evaluate, parse_text, text_of } from "../formula.js";
import { BILLED_OWED } from "../sample_next.js";
import { inr } from "../sample.js";
import FormulaEditor from "../kit/formula_editor.vue";
import Frame from "../kit/frame.vue";
import ItemRow from "../kit/item_row.vue";
import PickerPopover from "../kit/picker_popover.vue";
import Section from "../kit/section.vue";

const props = defineProps({ idea: { type: String, required: true } });
const MODE = { A: "chips", B: "text", C: "shapes" }[props.idea];

const state = reactive({
	values: [
		{ key: "billed", label: __("Billed"), of: __("Sum of Grand Total (Company Currency)") },
		{ key: "owed", label: __("Owed"), of: __("Sum of Outstanding Amount") },
	],
	formulas: [
		{
			key: "rate",
			label: __("Collection rate"),
			unit: "percent",
			tokens: [
				{ p: "(" },
				{ v: "billed" },
				{ op: "-" },
				{ v: "owed" },
				{ p: ")" },
				{ op: "/" },
				{ v: "billed" },
				{ op: "*" },
				{ n: "100" },
			],
			text: "(Billed - Owed) / Billed * 100",
			shape: { kind: "kept", a: "billed", b: "owed" },
		},
	],
});
const names = computed(() => Object.fromEntries(state.values.map((v) => [v.key, v.label])));
// B keeps the text as typed, and a rename re-writes the names in it (U5)
const tokens_of = (f) => (MODE === "text" ? parse_text(f.text, names.value).tokens : f.tokens);
const broken = (f) => {
	if (MODE === "text") return parse_text(f.text, names.value).error;
	return f.tokens.some((t) => t.v && !names.value[t.v])
		? __("A value it names was removed")
		: "";
};
const formula_text = (f) =>
	MODE === "text"
		? f.text.replace(/\*/g, "×").replace(/\//g, "÷").replace(/ - /g, " − ")
		: MODE === "shapes"
		? shape_words(f)
		: text_of(f.tokens, names.value);
function shape_words(f) {
	const A = names.value[f.shape.a];
	const B = names.value[f.shape.b];
	return {
		less: __("{0} less {1}", [A, B]),
		ratio: __("{0} ÷ {1}", [A, B]),
		share: __("{0} as a share of {1}", [A, B]),
		kept: __("{0} less {1}, as a share of {0}", [A, B]),
	}[f.shape.kind];
}

// ---- the chart
const rows = computed(() =>
	BILLED_OWED.map((r) => {
		const out = { month: r.month, billed: r.billed, owed: r.owed };
		for (const f of state.formulas) out[f.key] = broken(f) ? null : evaluate(tokens_of(f), r);
		return out;
	})
);
const shown_values = computed(() =>
	state.values.filter((v) => ["billed", "owed"].includes(v.key))
);
const series = computed(() => ({
	...Object.fromEntries(state.values.map((v) => [v.key, { label: v.label }])),
	...Object.fromEntries(
		state.formulas.map((f) => [
			f.key,
			{ label: f.label, type: "line", color: "var(--chart-categorical-7)" },
		])
	),
}));
const pct = (v) => (v == null ? "" : v.toFixed(0) + "%");
const num = (v) => (v == null ? "" : v.toLocaleString("en-IN", { maximumFractionDigits: 2 }));
// a formula in rupees shares the values' axis; a percent or a plain number goes on the right
const on_left = computed(() => state.formulas.filter((f) => f.unit === "amount"));
const on_right = computed(() => state.formulas.filter((f) => f.unit !== "amount"));

// ---- the picker: a new value, or the formula's editor
const open = ref(null);
const editor_level = (f) => ({
	title: f ? __("Formula") : __("A formula of the values"),
	editor: "formula",
	formula: f,
});
function value_root() {
	return {
		title: __("Values"),
		placeholder: __("Count, sum, or a formula…"),
		groups: [
			{
				label: __("Of Sales Invoice"),
				items: [
					{
						key: "count",
						label: __("Count"),
						icon: "lucide-hash",
						hint: __("not in this mockup"),
						disabled: true,
					},
					{
						key: "sum",
						label: __("Sum of…"),
						icon: "lucide-sigma",
						hint: __("not in this mockup"),
						disabled: true,
					},
				],
			},
			{
				label: __("Of the values above"),
				items: [
					{
						key: "formula",
						label: __("A formula…"),
						icon: "lucide-square-function",
						hint: __("+ − × ÷"),
						next: () => editor_level(null),
					},
				],
			},
		],
	};
}
function show_add(anchor) {
	if (open.value?.anchor === anchor) return (open.value = null);
	open.value = { anchor, root: value_root(), current: [], depth: 0, item: null };
}
function show_formula(f, anchor) {
	if (open.value?.anchor === anchor) return (open.value = null);
	open.value = {
		anchor,
		root: value_root(),
		current: ["formula"],
		depth: 1,
		item: f,
		level: editor_level(f),
	};
}
function on_pick({ value }) {
	if (!value) return;
	const o = open.value;
	if (o.item) Object.assign(o.item, value);
	else state.formulas.push({ key: "f" + Date.now(), ...value });
}
// the root's formula row goes on to the editor of the formula opened, not a new one
function root_for(o) {
	if (!o.item) return o.root;
	const r = value_root();
	r.groups[1].items[0].next = () => editor_level(o.item);
	return r;
}

// ---- rename a value, remove one (A4)
const renaming = ref(null); // { value, anchor }
const rename_label = ref("");
function open_value(v, anchor) {
	rename_label.value = v.label;
	renaming.value = renaming.value?.value === v ? null : { value: v, anchor };
}
function rename() {
	const r = renaming.value;
	const to = rename_label.value.trim();
	if (to && MODE === "text") {
		const from = r.value.label;
		for (const f of state.formulas) {
			// re-write the name through the parsed tokens, so "Billed" never hits "Billed later"
			const read = parse_text(f.text, names.value);
			if (!read.error && read.tokens.some((t) => t.v === r.value.key))
				f.text = text_of(read.tokens, { ...names.value, [r.value.key]: to })
					.replace(/×/g, "*")
					.replace(/÷/g, "/")
					.replace(/−/g, "-");
			else if (read.error) f.text = f.text.split(from).join(to);
		}
	}
	if (to) r.value.label = to;
	renaming.value = null;
}
const asking = ref(null);
const users = (v) =>
	state.formulas.filter((f) =>
		MODE === "text"
			? f.text.toLowerCase().includes(v.label.toLowerCase())
			: MODE === "shapes"
			? [f.shape.a, f.shape.b].includes(v.key)
			: f.tokens.some((t) => t.v === v.key)
	);
function remove_value(v) {
	if (users(v).length) return (asking.value = v);
	state.values.splice(state.values.indexOf(v), 1);
}
function confirm_remove() {
	const v = asking.value;
	const gone = users(v);
	state.formulas = state.formulas.filter((f) => !gone.includes(f));
	state.values.splice(state.values.indexOf(v), 1);
	asking.value = null;
}
const last = BILLED_OWED[BILLED_OWED.length - 1];
</script>

<template>
	<Frame :height="560" :result_width="520">
		<template #result>
			<div class="h-full p-3">
				<ChartCard class="analytics-mock-chart h-full">
					<BarChart
						class="h-full"
						:title="__('Billed, owed and the collection rate')"
						:subtitle="__('Last 12 months · Kaveri Traders')"
						:data="rows"
						x="month"
						:y="[...shown_values.map((v) => v.key), ...on_left.map((f) => f.key)]"
						:y2="on_right.map((f) => f.key)"
						:series-config="series"
						:y-axis="{ format: (v) => inr(v) }"
						:y2-axis="{
							format: on_right.some((f) => f.unit === 'percent') ? pct : num,
						}"
					/>
				</ChartCard>
			</div>
		</template>

		<Section :title="__('Source')" add="none">
			<ItemRow
				icon="lucide-file-text"
				:label="__('Sales Invoice')"
				:value="__('1,688 rows')"
				:removable="false"
			/>
		</Section>
		<Section :title="__('Group By')">
			<ItemRow icon="lucide-calendar" :label="__('Posting Date')" :value="__('Month')" />
		</Section>
		<Section :title="__('Values')" :adding="open && !open.item" @add="show_add">
			<template v-for="v in state.values" :key="v.key">
				<ItemRow
					icon="lucide-sigma"
					:label="v.label"
					:value="v.of"
					:active="renaming?.value === v"
					@open="(el) => open_value(v, el)"
					@remove="remove_value(v)"
				/>
				<div
					v-if="asking === v"
					class="flex flex-col gap-2 rounded-4 border border-outline-gray-2 p-2 text-sm"
					data-asking
				>
					<span class="text-ink-gray-8">{{
						__("Remove {0} and the formula {1}, which is made of it?", [
							v.label,
							users(v)
								.map((f) => f.label)
								.join(", "),
						])
					}}</span>
					<div class="flex justify-end gap-2">
						<Button size="sm" :label="__('Keep')" @click="asking = null" />
						<Button
							size="sm"
							variant="solid"
							theme="red"
							:label="__('Remove both')"
							@click="confirm_remove"
						/>
					</div>
				</div>
			</template>
			<ItemRow
				v-for="f in state.formulas"
				:key="f.key"
				icon="lucide-square-function"
				:label="f.label"
				:value="broken(f) ? '' : formula_text(f)"
				:broken="broken(f)"
				:active="open?.item === f"
				@open="(el) => show_formula(f, el)"
				@remove="state.formulas.splice(state.formulas.indexOf(f), 1)"
			/>
			<p v-if="state.formulas.some(broken)" class="text-sm text-ink-red-7">
				{{ __("The formula cannot be worked out: open it to fix it.") }}
			</p>
			<p class="text-sm text-ink-gray-5">
				{{ __("A click on a value renames it.") }}
			</p>
		</Section>

		<PickerPopover
			v-if="open"
			:key="open.anchor && (open.item?.key || 'new')"
			:anchor="open.anchor"
			:width="320"
			:root="root_for(open)"
			:current="open.current"
			:open_depth="open.depth"
			@pick="on_pick"
			@close="open = null"
		>
			<template #editor="{ level, done }">
				<FormulaEditor
					:mode="MODE"
					:formula="level.formula || { label: '', tokens: [], unit: '', text: '' }"
					:values="state.values"
					:sample="last"
					:sample_label="__('Nov 2026')"
					:is_new="!level.formula"
					@done="done"
				/>
			</template>
		</PickerPopover>

		<Popover
			v-if="renaming"
			:open="true"
			trigger="manual"
			:reference="renaming.anchor"
			side="bottom"
			align="start"
			@update:open="(v) => !v && (renaming = null)"
		>
			<template #trigger><span class="hidden" /></template>
			<div class="flex w-[272px] flex-col gap-2 p-2" data-rename>
				<span class="text-xs text-ink-gray-5">{{ __("Name") }}</span>
				<TextInput v-model="rename_label" size="sm" @keydown.enter.prevent="rename" />
				<span class="text-xs text-ink-gray-5">{{ renaming.value.of }}</span>
				<div class="flex justify-end">
					<Button size="sm" variant="solid" :label="__('Apply')" @click="rename" />
				</div>
			</div>
		</Popover>
	</Frame>
</template>
