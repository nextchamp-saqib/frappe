<script setup>
// A Formula value's editor step (grammar U5 and P8, choice 13 pick A): its name, and one line of
// chips: the chart's other values by their labels, its own parts, signs, brackets and numbers.
// Typing a value's name and Enter makes its chip; a sign, a bracket or a number typed is one;
// Backspace in the empty box takes the last part off. The unit follows the formula until the
// person picks one. What it gives on the result's last row shows under it; the foot says in words
// why it cannot be applied yet. A part of its own is picked as a step of the same picker (P8).
// Tokens: explore/formula.js.
import { computed, nextTick, onMounted, ref } from "vue";
import { Button, ItemListRow, TabButtons, TextInput } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import EditorStep from "./editor_step.vue";
import { SIGN, evaluate, problem, text_of, unit_of } from "../explore/formula.js";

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
	// the result's last row: { label, value_of(token) }, or null
	sample: { type: Object, default: null },
	format_value: {
		type: Function,
		default: (x, unit) =>
			x.toLocaleString(undefined, { maximumFractionDigits: 2 }) +
			(unit === "percent" ? "%" : ""),
	},
	done: { type: Function, required: true },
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

// -- typing
const typed = ref("");
const input = ref(null);
const hl = ref(0);
// what a chip can name: the step's other values, then the formula's own parts
const choices = computed(() => [
	...props.values.map((v) => ({ key: `v:${v.id}`, label: v.label, token: { v: v.id } })),
	...parts.value.map((p, k) => ({
		key: `part:${k}`,
		label: props.part_label(p),
		hint: __("its own"),
		token: { part: k },
	})),
]);
const suggestions = computed(() => {
	const q = typed.value.trim().toLowerCase();
	if (!q || /^[\d.]+$/.test(q)) return [];
	const all = choices.value.filter((v) => v.label.toLowerCase().includes(q));
	// a name's start first
	return all.sort(
		(a, b) => b.label.toLowerCase().startsWith(q) - a.label.toLowerCase().startsWith(q)
	);
});
function push(t) {
	tokens.value.push(t);
	typed.value = "";
	hl.value = 0;
	nextTick(() => input.value?.focus());
}
function flush_number() {
	const n = typed.value.trim();
	if (/^\d+(\.\d+)?$/.test(n)) push({ n });
}
function keys(e) {
	const ch = e.key;
	// a sign or a bracket that goes on a name a value has is part of it: "Grand Total (INR)"
	const q = (typed.value + ch).trim().toLowerCase();
	const in_name =
		!/^[\d.]+$/.test(typed.value.trim()) &&
		typed.value.trim() &&
		choices.value.some((c) => c.label.toLowerCase().includes(q));
	if (ch.length === 1 && "+-*/×÷−()".includes(ch) && !in_name) {
		e.preventDefault();
		flush_number();
		if ("()".includes(ch)) push({ p: ch });
		else push({ op: { "×": "*", "÷": "/", "−": "-" }[ch] || ch });
	} else if (ch === "Backspace" && !typed.value && tokens.value.length) {
		e.preventDefault();
		e.stopPropagation();
		tokens.value.pop();
	} else if (ch === "ArrowDown" && suggestions.value.length) {
		e.preventDefault();
		hl.value = (hl.value + 1) % suggestions.value.length;
	} else if (ch === "ArrowUp" && suggestions.value.length) {
		e.preventDefault();
		hl.value = (hl.value - 1 + suggestions.value.length) % suggestions.value.length;
	} else if (ch === "Enter") {
		e.preventDefault();
		e.stopPropagation();
		if (suggestions.value.length) push({ ...suggestions.value[hl.value].token });
		else if (typed.value.trim()) flush_number();
		else apply();
	}
}
async function add_part() {
	const n = await props.pick_part();
	if (!n) return;
	parts.value.push(n);
	push({ part: parts.value.length - 1 });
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
	return problem(line.value, __);
});
const preview = computed(() => {
	if (!props.sample || problem(line.value, __) || missing.value) return [];
	if (line.value.some((t) => t.part !== undefined)) return [];
	const x = evaluate(line.value, props.sample.value_of);
	if (x === null) return [__("cannot be worked out (÷ 0, or a value has no number)")];
	return [props.format_value(x, unit.value)];
});
const words = computed(() => (tokens.value.length ? text_of(tokens.value, name) : ""));

function apply() {
	if (why_not.value) return;
	flush_number();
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
	props.done(out);
}

const root = ref(null);
// a new formula starts at its name; one reopened starts in its line, so Backspace acts at once
onMounted(() =>
	setTimeout(() => {
		const at = props.number ? input.value : root.value?.querySelector("input");
		at?.focus({ preventScroll: true });
	})
);
</script>

<template>
	<div ref="root" class="flex min-w-0 flex-1 flex-col" data-formula-editor>
		<EditorStep
			:preview="preview"
			:preview_label="sample?.label || ''"
			:why_not="why_not"
			:apply_label="number ? __('Apply') : __('Add formula')"
			@apply="apply"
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
			<div class="flex flex-col gap-1.5">
				<span class="text-xs text-ink-gray-5">{{ __("Formula") }}</span>
				<div
					class="flex min-h-[3.25rem] cursor-text flex-wrap items-center gap-1 rounded-4 bg-surface-gray-2 px-1.5 py-1 focus-within:ring-2 focus-within:ring-outline-gray-3"
					data-formula-input
					@click="input?.focus()"
				>
					<template v-for="(t, k) in tokens" :key="k">
						<span
							v-if="t.v || t.part !== undefined"
							class="inline-flex h-6 max-w-full items-center truncate rounded-3 bg-surface-white px-1.5 text-base shadow-sm"
							:class="
								(t.v ? by_id.has(t.v) : parts[t.part])
									? 'text-ink-gray-8'
									: 'text-ink-red-7'
							"
							data-chip
							>{{ name(t) }}</span
						>
						<span v-else class="px-0.5 text-base text-ink-gray-6">{{
							t.op ? SIGN[t.op] : t.p ?? t.n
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
						:aria-label="words ? __('Formula: {0}', [words]) : __('Formula')"
						data-formula-typed
						@keydown="keys"
					/>
				</div>
				<div
					v-if="suggestions.length"
					class="rounded-4 border border-outline-gray-1 p-1"
					role="listbox"
				>
					<ItemListRow
						v-for="(s, k) in suggestions"
						:key="s.key"
						as="div"
						class="cursor-pointer"
						role="option"
						:aria-selected="k === hl"
						:active="k === hl"
						@mousemove="hl = k"
						@click="push({ ...s.token })"
					>
						<template #prefix
							><span class="lucide-sigma size-4 text-ink-gray-5"
						/></template>
						{{ s.label }}
						<template #suffix
							><span class="text-xs text-ink-gray-5">{{
								k === hl ? __("Enter") : s.hint || ""
							}}</span></template
						>
					</ItemListRow>
				</div>
				<div class="flex flex-wrap gap-1">
					<Button
						v-for="c in choices"
						:key="c.key"
						size="sm"
						:label="c.label"
						data-formula-value
						@click="push({ ...c.token })"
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
					<Button
						size="sm"
						variant="ghost"
						icon-left="lucide-plus"
						:label="__('Value of its own…')"
						:tooltip="__('A count or a sum the formula uses, not shown on its own')"
						data-formula-part
						@click="add_part"
					/>
				</div>
			</div>
			<div class="flex flex-col gap-1.5">
				<span class="text-xs text-ink-gray-5">{{
					chosen ? __("Show as") : __("Show as (follows the formula)")
				}}</span>
				<TabButtons v-model="unit" :options="UNITS" fluid data-formula-unit />
			</div>
		</EditorStep>
	</div>
</template>
