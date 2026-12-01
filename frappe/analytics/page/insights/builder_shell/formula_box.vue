<script setup>
// The formula box (grammar U5, choice 13 pick A): one line of chips, signs, brackets and numbers.
// Typing a name and Enter makes its chip; a sign, a bracket or a number typed is one; Backspace in
// the empty box takes the last part off; Enter in the empty box applies. The chips a box names are
// its `choices` (a Formula value's other values; a new column's fields), drawn as buttons under
// it, with the box's own ways to add one in the `add` slot. Tokens: explore/formula.js.
import { computed, nextTick, ref } from "vue";
import { Button, ItemListRow } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import { SIGN, read_typed, text_of } from "../explore/formula.js";
import { with_mark, without_mark } from "./field_groups.js";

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
const pool = computed(() => props.search || props.choices);
const said = (c) => with_mark(c.label, c.hint).toLowerCase();
// what is typed and not read yet, and the word being typed (critic 6 #8): one reading for every
// key, button and paste, read_typed's
const reading = computed(() => read_typed(typed.value, pool.value, { final: false }));
const suggestions = computed(() => {
	const q = reading.value.word.toLowerCase();
	if (!q || /^[\d.]+$/.test(q)) return [];
	// the name typed whole first, then a name's start
	const rank = (v) => (v.label.toLowerCase() === q ? 2 : said(v).startsWith(q) ? 1 : 0);
	return pool.value.filter((v) => said(v).includes(q)).sort((a, b) => rank(b) - rank(a));
});
// a twin's hint, on its chip and its button as on its row (critic 6 #38): "Grand Total" alone
// would read as either
const same_token = (a, b) => (a.v ? a.v === b.v : a.part !== undefined && a.part === b.part);
function twin_hint(t) {
	const c = pool.value.find((x) => same_token(x.token, t));
	if (!c?.hint) return "";
	return pool.value.some((x) => x !== c && x.label === c.label) ? c.hint : "";
}
// a name that carries its twin's mark already says it once (critic 7 #19)
const chip_words = (t) => with_mark(props.name(t), twin_hint(t));
const chip_name = (t) => without_mark(props.name(t), twin_hint(t));
function done(parts, rest = "") {
	if (parts.length) tokens.value = [...tokens.value, ...parts];
	typed.value = rest;
	hl.value = 0;
	nextTick(() => input.value?.focus());
}
// one write for all the parts a key adds: the model is the owner's, and reads the old tokens
// until the owner draws again, so a second write in the same key would drop the first
function push(...parts) {
	done(parts);
}
// the text read as parts, as far as it reads: a word it cannot read stays typed with all after
// it, signs too, so nothing typed is dropped and the foot names that word
function take(text) {
	const r = read_typed(text, pool.value);
	done(r.tokens, r.rest);
}
// a suggestion takes the place of the word being typed; what follows it is read on
function choose(s) {
	const r = reading.value;
	const after = read_typed(r.rest.trimStart().slice(r.word.length), pool.value);
	done([...r.tokens, { ...s.token }, ...after.tokens], after.rest);
}
function keys(e) {
	const ch = e.key;
	// a sign or a bracket that goes on a name a choice has is part of it: "Grand Total (INR)"
	const q = (reading.value.rest + ch).trim().toLowerCase();
	const in_name =
		reading.value.rest.trim() &&
		!/^[\d.]+$/.test(reading.value.rest.trim()) &&
		pool.value.some((c) => said(c).includes(q));
	if (ch.length === 1 && "+-*/×÷−()".includes(ch) && !in_name) {
		e.preventDefault();
		take(typed.value + ch);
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
		if (suggestions.value.length) choose(suggestions.value[hl.value]);
		else if (typed.value.trim()) take(typed.value);
		else emit("apply");
	}
}
// a pasted formula is read as typed whole: "Count + 1" is a chip, a sign and a number
function paste(e) {
	e.preventDefault();
	const t = e.target;
	const text = e.clipboardData?.getData("text") || "";
	const at = t.selectionStart ?? typed.value.length;
	take(typed.value.slice(0, at) + text + typed.value.slice(t.selectionEnd ?? at));
}
const words = computed(() => (tokens.value.length ? text_of(tokens.value, chip_words) : ""));
const is_named = (t) => t.v || t.part !== undefined;

defineExpose({
	push,
	flush_number: () => typed.value.trim() && take(typed.value),
	focus: () => input.value?.focus({ preventScroll: true }),
});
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
					:title="chip_words(t)"
					data-chip
					>{{ chip_name(t)
					}}<span v-if="twin_hint(t)" class="ml-1 text-ink-gray-5">{{
						twin_hint(t)
					}}</span></span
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
				@paste="paste"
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
				@click="choose(s)"
			>
				<template #prefix
					><span :class="s.icon || 'lucide-sigma'" class="size-4 text-ink-gray-5"
				/></template>
				{{ s.label }}
				<template #suffix
					><span class="text-xs text-ink-gray-5">{{ s.hint || "" }}</span></template
				>
			</ItemListRow>
		</div>
		<div class="flex flex-wrap gap-1">
			<Button
				v-for="c in choices"
				:key="c.key"
				size="sm"
				class="max-w-full"
				:label="chip_words(c.token)"
				:tooltip="chip_words(c.token)"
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
				@click="take(typed + op)"
			/>
			<Button size="sm" variant="ghost" label="(" @click="take(typed + '(')" />
			<Button size="sm" variant="ghost" label=")" @click="take(typed + ')')" />
			<slot name="add" />
		</div>
	</div>
</template>
