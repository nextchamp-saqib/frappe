<script setup>
// The formula box (grammar U5, choice 13 pick A): one line of chips, signs, brackets and numbers.
// Typing a name and Enter makes its chip; a sign, a bracket or a number typed is one; Backspace in
// the empty box takes the last part off; Enter in the empty box applies. The chips a box names are
// its `choices` (a Formula value's other values; a new column's fields), drawn as buttons under
// it, with the box's own ways to add one in the `add` slot. Tokens: explore/formula.js.
import { computed, nextTick, ref } from "vue";
import { Button, ItemListRow } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import { SIGN, text_of } from "../explore/formula.js";

const props = defineProps({
	// what a chip can name, drawn as buttons under the box: [{ key, label, token, hint? }]
	choices: { type: Array, required: true },
	// what typing a name finds, when more than the buttons (a new column's every number field):
	// one box, one behaviour, whatever it names (critic 5 C-7)
	search: { type: Array, default: null },
	// a chip's words, and whether what it names is still there
	name: { type: Function, required: true },
	missing: { type: Function, default: () => false },
	placeholder: { type: String, default: "" },
	label: { type: String, default: "" },
});
const tokens = defineModel("tokens", { type: Array, required: true });
// a number still being typed: the box's owner reads it as the last part
const typed = defineModel("typed", { type: String, default: "" });
const emit = defineEmits(["apply"]);

const input = ref(null);
const hl = ref(0);
// what typing finds a choice by: its name and its hint, as the field's own label writes a twin
// ("Total (Company Currency)", critic 5 C-7)
const said = (c) => (c.hint ? `${c.label} (${c.hint})` : c.label).toLowerCase();
const suggestions = computed(() => {
	const q = typed.value.trim().toLowerCase();
	if (!q || /^[\d.]+$/.test(q)) return [];
	const all = (props.search || props.choices).filter((v) => said(v).includes(q));
	// a name's start first
	return all.sort((a, b) => said(b).startsWith(q) - said(a).startsWith(q));
});
// one write for all the parts a key adds: the model is the owner's, and reads the old tokens
// until the owner draws again, so a second write in the same key would drop the first
function push(...parts) {
	tokens.value = [...tokens.value, ...parts];
	typed.value = "";
	hl.value = 0;
	nextTick(() => input.value?.focus());
}
// a number still being typed, as its part
function typed_number() {
	const n = typed.value.trim();
	return /^\d+(\.\d+)?$/.test(n) ? [{ n }] : [];
}
function flush_number() {
	const n = typed_number();
	if (n.length) push(...n);
}
function keys(e) {
	const ch = e.key;
	// a sign or a bracket that goes on a name a choice has is part of it: "Grand Total (INR)"
	const q = (typed.value + ch).trim().toLowerCase();
	const in_name =
		!/^[\d.]+$/.test(typed.value.trim()) &&
		typed.value.trim() &&
		(props.search || props.choices).some((c) => said(c).includes(q));
	if (ch.length === 1 && "+-*/×÷−()".includes(ch) && !in_name) {
		e.preventDefault();
		// a word that names nothing stays typed, so the box says so: a sign never drops it (C-29)
		if (typed.value.trim() && !typed_number().length) return;
		const part = "()".includes(ch)
			? { p: ch }
			: { op: { "×": "*", "÷": "/", "−": "-" }[ch] || ch };
		push(...typed_number(), part);
	} else if (ch === "Backspace" && !typed.value && tokens.value.length) {
		e.preventDefault();
		e.stopPropagation();
		tokens.value = tokens.value.slice(0, -1);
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
		else emit("apply");
	}
}
const words = computed(() => (tokens.value.length ? text_of(tokens.value, props.name) : ""));
const is_named = (t) => t.v || t.part !== undefined;

defineExpose({ push, flush_number, focus: () => input.value?.focus({ preventScroll: true }) });
</script>

<template>
	<div class="flex flex-col gap-1.5">
		<span class="text-xs text-ink-gray-5">{{ label || __("Formula") }}</span>
		<div
			class="flex min-h-[3.25rem] cursor-text flex-wrap items-center gap-1 rounded-4 bg-surface-gray-2 px-1.5 py-1 focus-within:ring-2 focus-within:ring-outline-gray-3"
			data-formula-input
			@click="input?.focus()"
		>
			<template v-for="(t, k) in tokens" :key="k">
				<span
					v-if="is_named(t)"
					class="inline-block h-6 max-w-full truncate rounded-3 bg-surface-white px-1.5 text-base leading-6 shadow-sm"
					:class="missing(t) ? 'text-ink-red-7' : 'text-ink-gray-8'"
					:title="name(t)"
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
				:placeholder="tokens.length ? '' : placeholder"
				:aria-label="words ? __('Formula: {0}', [words]) : label || __('Formula')"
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
					><span :class="s.icon || 'lucide-sigma'" class="size-4 text-ink-gray-5"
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
				class="max-w-full"
				:label="c.label"
				:tooltip="c.label"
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
				@click="push(...typed_number(), { op })"
			/>
			<Button
				size="sm"
				variant="ghost"
				label="("
				@click="push(...typed_number(), { p: '(' })"
			/>
			<Button
				size="sm"
				variant="ghost"
				label=")"
				@click="push(...typed_number(), { p: ')' })"
			/>
			<slot name="add" />
		</div>
	</div>
</template>
