<script setup>
// The editor step of a Formula value (spec part 10): its name and how it is made of the chart's
// other values, in one of three ways (choice 13):
//   chips   the values are chips in one line, with signs, brackets and numbers between them
//   text    plain text that names the values, read back by their names
//   shapes  a shape in words ("A less B, as a share of A") and the values for A and B
// It shows what the formula gives on the last month, and says in words why it cannot be read.
import { computed, nextTick, onMounted, ref } from "vue";
import { Button, ItemListRow, Select, TabButtons, TextInput } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import { inr } from "../sample.js";
import { SIGN, evaluate, parse_text, problem, text_of } from "../formula.js";

const props = defineProps({
	mode: { type: String, default: "chips" },
	// the formula as it is: { label, tokens, unit, shape? }
	formula: { type: Object, required: true },
	// the chart's other values: [{ key, label }]
	values: { type: Array, required: true },
	// the last period's row of the values, for the preview
	sample: { type: Object, required: true },
	sample_label: { type: String, default: "" },
	is_new: { type: Boolean, default: true },
});
const emit = defineEmits(["done"]);

const names = computed(() => Object.fromEntries(props.values.map((v) => [v.key, v.label])));
const label = ref(props.formula.label || "");
// the unit follows the formula until the person picks one: a sum or difference of amounts is
// an amount, × 100 of a ratio a percent, any other ratio a number
const chosen = ref(props.formula.unit || "");
const UNITS = [
	{ label: __("Amount (₹)"), value: "amount" },
	{ label: __("Number"), value: "number" },
	{ label: __("Percent"), value: "percent" },
];

// ---- chips
const tokens = ref([...(props.formula.tokens || [])]);
const typed = ref("");
const input = ref(null);
const suggestions = computed(() => {
	const q = typed.value.trim().toLowerCase();
	if (!q || /^[\d.]+$/.test(q)) return [];
	return props.values.filter((v) => v.label.toLowerCase().includes(q));
});
const hl = ref(0);
function push(t) {
	tokens.value.push(t);
	typed.value = "";
	hl.value = 0;
	nextTick(() => input.value?.focus());
}
function flush_number() {
	if (/^\d+(\.\d+)?$/.test(typed.value.trim())) push({ n: typed.value.trim() });
}
function keys(e) {
	const ch = e.key;
	if ("+-*/×÷−()".includes(ch) && ch.length === 1) {
		e.preventDefault();
		flush_number();
		if ("()".includes(ch)) push({ p: ch });
		else push({ op: { "×": "*", "÷": "/", "−": "-" }[ch] || ch });
	} else if (ch === "Backspace" && !typed.value) {
		e.preventDefault();
		tokens.value.pop();
	} else if (ch === "ArrowDown" && suggestions.value.length) {
		e.preventDefault();
		hl.value = (hl.value + 1) % suggestions.value.length;
	} else if (ch === "ArrowUp" && suggestions.value.length) {
		e.preventDefault();
		hl.value = (hl.value - 1 + suggestions.value.length) % suggestions.value.length;
	} else if (ch === "Enter") {
		e.preventDefault();
		if (suggestions.value.length) push({ v: suggestions.value[hl.value].key });
		else if (typed.value.trim()) flush_number();
		else apply();
	}
}

// ---- text
const text = ref(props.formula.text ?? text_of(props.formula.tokens || [], names.value));
const read = computed(() => parse_text(text.value, names.value));

// ---- shapes
const SHAPES = [
	{ value: "less", label: __("A less B") },
	{ value: "ratio", label: __("A ÷ B") },
	{ value: "share", label: __("A as a share of B") },
	{ value: "kept", label: __("A less B, as a share of A") },
];
const shape = ref(props.formula.shape?.kind || "kept");
const a = ref(props.formula.shape?.a || props.values[0]?.key);
const b = ref(props.formula.shape?.b || props.values[1]?.key);
const value_options = computed(() => props.values.map((v) => ({ label: v.label, value: v.key })));
function shape_tokens() {
	const A = { v: a.value };
	const B = { v: b.value };
	const t = {
		less: [A, { op: "-" }, B],
		ratio: [A, { op: "/" }, B],
		share: [A, { op: "/" }, B, { op: "*" }, { n: "100" }],
		kept: [
			{ p: "(" },
			A,
			{ op: "-" },
			B,
			{ p: ")" },
			{ op: "/" },
			A,
			{ op: "*" },
			{ n: "100" },
		],
	}[shape.value];
	return t;
}

const current = computed(() =>
	props.mode === "text"
		? read.value.tokens
		: props.mode === "shapes"
		? shape_tokens()
		: tokens.value
);
const guessed = computed(() => {
	const t = current.value;
	const divides = t.some((x) => x.op === "/");
	if (divides && t.some((x) => x.n === "100")) return "percent";
	return divides || t.some((x) => x.op === "*") ? "number" : "amount";
});
const unit = computed({
	get: () => chosen.value || guessed.value,
	set: (v) => (chosen.value = v),
});
const wrong = computed(() => {
	if (!label.value.trim()) return __("Give the formula a name.");
	if (props.mode === "text" && read.value.error) return read.value.error;
	return problem(current.value);
});
const preview = computed(() => {
	if (problem(current.value) || (props.mode === "text" && read.value.error)) return "";
	const x = evaluate(current.value, props.sample);
	if (x === null) return __("cannot be worked out (÷ 0)");
	if (unit.value === "percent") return x.toFixed(1) + "%";
	if (unit.value === "amount") return inr(x);
	return x.toLocaleString("en-IN", { maximumFractionDigits: 2 });
});
const shown_wrong = ref(false);
function apply() {
	if (wrong.value) return (shown_wrong.value = true);
	emit("done", {
		label: label.value.trim(),
		tokens: current.value,
		unit: unit.value,
		text: props.mode === "text" ? text.value : undefined,
		shape: props.mode === "shapes" ? { kind: shape.value, a: a.value, b: b.value } : undefined,
	});
}
const root = ref(null);
// a new formula starts at its name; one reopened starts in its formula, after the picker's own
// focus (on Back) has run, so Backspace acts on the formula at once
onMounted(() =>
	setTimeout(() => {
		const r = root.value;
		if (!r) return;
		const at = props.formula.label
			? r.querySelector("[data-formula-input] input") ||
			  r.querySelector("input[data-formula-input], [data-formula-input] input, select")
			: r.querySelector("input");
		at?.focus({ preventScroll: true });
	})
);
</script>

<template>
	<div ref="root" class="flex flex-col" data-formula-editor>
		<div class="flex flex-col gap-3 p-3">
			<label class="flex flex-col gap-1.5">
				<span class="text-xs text-ink-gray-5">{{ __("Name") }}</span>
				<TextInput
					v-model="label"
					size="sm"
					:placeholder="__('Name the formula')"
					@keydown.enter.prevent="apply"
				/>
			</label>

			<!-- chips -->
			<div v-if="mode === 'chips'" class="flex flex-col gap-1.5">
				<span class="text-xs text-ink-gray-5">{{ __("Formula") }}</span>
				<div
					class="flex min-h-[3.25rem] cursor-text flex-wrap items-center gap-1 rounded-4 bg-surface-gray-2 px-1.5 py-1 focus-within:ring-2 focus-within:ring-outline-gray-3"
					data-formula-input
					@click="input?.focus()"
				>
					<template v-for="(t, k) in tokens" :key="k">
						<span
							v-if="t.v"
							class="inline-flex h-6 items-center rounded-3 bg-surface-white px-1.5 text-base text-ink-gray-8 shadow-sm"
							data-chip
							>{{ names[t.v] ?? __("(removed)") }}</span
						>
						<span v-else class="px-0.5 text-base text-ink-gray-6">{{
							t.op ? SIGN[t.op] : t.p || t.n
						}}</span>
					</template>
					<input
						ref="input"
						v-model="typed"
						type="text"
						class="h-6 min-w-[4rem] flex-1 border-0 bg-transparent p-0 text-base text-ink-gray-8 outline-none placeholder:text-ink-gray-4 focus:ring-0"
						:placeholder="
							tokens.length ? '' : __('Type a value\'s name, a sign, a number')
						"
						:aria-label="__('Formula')"
						@keydown="keys"
					/>
				</div>
				<div v-if="suggestions.length" class="rounded-4 border border-outline-gray-1 p-1">
					<ItemListRow
						v-for="(s, k) in suggestions"
						:key="s.key"
						as="div"
						class="cursor-pointer"
						:active="k === hl"
						@mousemove="hl = k"
						@click="push({ v: s.key })"
					>
						<template #prefix
							><span class="lucide-sigma size-4 text-ink-gray-5"
						/></template>
						{{ s.label }}
						<template #suffix
							><span class="text-xs text-ink-gray-5">Enter</span></template
						>
					</ItemListRow>
				</div>
				<div class="flex flex-wrap gap-1">
					<Button
						v-for="v in values"
						:key="v.key"
						size="sm"
						:label="v.label"
						@click="push({ v: v.key })"
					/>
					<Button
						v-for="(s, op) in SIGN"
						:key="op"
						size="sm"
						variant="ghost"
						:label="s"
						:aria-label="s"
						@click="push({ op })"
					/>
					<Button size="sm" variant="ghost" label="(" @click="push({ p: '(' })" />
					<Button size="sm" variant="ghost" label=")" @click="push({ p: ')' })" />
				</div>
			</div>

			<!-- text -->
			<div v-else-if="mode === 'text'" class="flex flex-col gap-1.5">
				<span class="text-xs text-ink-gray-5">{{ __("Formula") }}</span>
				<TextInput
					v-model="text"
					size="sm"
					data-formula-input
					:placeholder="__('e.g. (Billed - Owed) / Billed * 100')"
					@keydown.enter.prevent="apply"
				/>
				<div class="flex flex-wrap items-center gap-1 text-sm text-ink-gray-5">
					<span>{{ __("Values:") }}</span>
					<button
						v-for="v in values"
						:key="v.key"
						type="button"
						class="rounded-3 px-1 text-ink-gray-7 underline decoration-outline-gray-3 underline-offset-2 hover:text-ink-gray-9"
						@click="text = (text ? text.replace(/\s*$/, ' ') : '') + v.label"
					>
						{{ v.label }}
					</button>
				</div>
			</div>

			<!-- shapes -->
			<div v-else class="flex flex-col gap-2">
				<label class="flex flex-col gap-1.5">
					<span class="text-xs text-ink-gray-5">{{ __("Shape") }}</span>
					<Select v-model="shape" size="sm" :options="SHAPES" />
				</label>
				<div class="grid grid-cols-[1.5rem_1fr] items-center gap-x-2 gap-y-1.5">
					<span class="text-sm font-medium text-ink-gray-6">A</span>
					<Select v-model="a" size="sm" :options="value_options" />
					<span class="text-sm font-medium text-ink-gray-6">B</span>
					<Select v-model="b" size="sm" :options="value_options" />
				</div>
				<p class="text-sm text-ink-gray-5">{{ text_of(shape_tokens(), names) }}</p>
			</div>

			<div class="flex flex-col gap-1.5">
				<span class="text-xs text-ink-gray-5">{{ __("Show as") }}</span>
				<TabButtons v-model="unit" :options="UNITS" fluid />
			</div>
			<div
				class="flex h-8 items-center justify-between rounded-4 bg-surface-gray-1 px-2 text-sm"
				data-preview
			>
				<span class="text-ink-gray-5">{{ sample_label }}</span>
				<span
					class="tabular-nums"
					:class="preview ? 'text-ink-gray-8' : 'italic text-ink-gray-4'"
					>{{ preview || __("not yet a formula") }}</span
				>
			</div>
		</div>
		<div class="flex items-center gap-2 border-t border-outline-gray-1 p-1.5">
			<span
				class="min-w-0 flex-1 px-1 text-sm"
				:class="
					(shown_wrong || (mode === 'text' && read.error)) && wrong
						? 'text-ink-red-7'
						: 'text-ink-gray-5'
				"
				data-problem
			>
				{{ (shown_wrong || (mode === "text" && read.error)) && wrong ? wrong : "" }}
			</span>
			<Button
				size="sm"
				variant="solid"
				:label="is_new ? __('Add formula') : __('Apply')"
				@click="apply"
			/>
		</div>
	</div>
</template>
