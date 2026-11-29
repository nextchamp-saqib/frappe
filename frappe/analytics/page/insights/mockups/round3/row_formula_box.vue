<script setup>
// The formula box of a new column (choice 17), as an editor step of the step picker (grammar
// P8, builder_shell/editor_step.vue). It is choice 13's box over a row's fields instead of a
// chart's values: one line of chips, signs, words and numbers; typing a name and Enter makes its
// chip, Backspace takes the last part off. A field is a chip picked through the step picker
// ("Field…", or typed), a linked record's field too. The functions are the kinds the engine
// has (ticket 93). It shows the column on the first sample rows, how it is kept, and why it
// cannot be kept, in words.
//   nest        a function inside a function is kept as columns that feed each other (A)
//   conditions  an if is made of condition rows, with "and"/"or" between them (C, as 11C)
import { computed, nextTick, onMounted, ref } from "vue";
import { Button, ItemListRow, Select, TabButtons, TextInput } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import EditorStep from "../../builder_shell/editor_step.vue";
import { field_level } from "./fields3.js";
import {
	CMP,
	FUNCTIONS,
	SIGNS,
	kept_words,
	parse,
	store,
	tokens_of,
	type_of_field,
	value_of,
} from "./row_formula.js";

const props = defineProps({
	// the column it opens on ({ key, label, ...kind }), or null for a new one
	column: { type: Object, default: null },
	// chips to open on instead of a kept column (a case's formula, tried from the page)
	start: { type: Object, default: null },
	columns: { type: Array, default: () => [] },
	fields: { type: Object, required: true },
	rows: { type: Array, required: true },
	row_label: { type: Function, required: true },
	nest: { type: Boolean, default: true },
	conditions: { type: Boolean, default: false },
	pick_field: { type: Function, required: true },
	done: { type: Function, required: true },
});

const slug = (s) =>
	s
		.toLowerCase()
		.replace(/[^a-z0-9]+/g, "_")
		.replace(/^_|_$/g, "") || "new_column";
// the columns other than this one and the ones that feed it
const others = computed(() =>
	props.columns.filter((c) => c.key !== props.column?.key && c.part_of !== props.column?.key)
);

const label = ref(props.start?.label ?? props.column?.label ?? "");
const tokens = ref(
	props.start?.tokens
		? [...props.start.tokens]
		: props.column
		? tokens_of(props.column, props.columns)
		: []
);

// ---- C: an if as condition rows
// an if opens as rows when its conditions are fields against values; else it stays a formula,
// and the box says what to make a column first
function as_rows(t) {
	if (t[0]?.fn !== "if") return null;
	const p = parse(t, __);
	if (p.error) return null;
	const ctx0 = {
		key: "x",
		label: "x",
		fields: props.fields,
		columns: props.columns,
		nest: false,
	};
	return store(p.tree, ctx0, __).column;
}
const opened_as = props.conditions ? as_rows(tokens.value) : null;
const mode = ref(opened_as ? "words" : "formula");
const MODES = [
	{ label: __("A formula"), value: "formula" },
	{ label: __("Words by conditions"), value: "words" },
];
const OPS = Object.entries(CMP).map(([value, label]) => ({ value, label }));
const blank_branch = () => ({ conds: [{ path: "", op: "=", value: "" }], join: "and", then: "" });
const branches = ref([blank_branch()]);
const otherwise = ref("");
if (opened_as) rows_from(opened_as);
function rows_from(col) {
	if (!col?.if) return;
	branches.value = col.if.map((b) => {
		const leaf = b.when[0];
		if (leaf?.any)
			return {
				conds: leaf.any.map(([path, op, value]) => ({ path, op, value: String(value) })),
				join: "or",
				then: String(b.then),
			};
		return {
			conds: b.when.map(([path, op, value]) => ({ path, op, value: String(value) })),
			join: "and",
			then: String(b.then),
		};
	});
	otherwise.value = col.else !== undefined ? String(col.else) : "";
}
const lit = (v) => (v !== "" && !isNaN(Number(v)) ? { n: v } : { s: v });
const words_tokens = computed(() => {
	const out = [{ fn: "if" }, { p: "(" }];
	branches.value.forEach((b, k) => {
		if (k) out.push({ p: "," });
		b.conds.forEach((c, j) => {
			if (j) out.push({ lg: b.join });
			out.push(c.path ? { [col_of(c.path) ? "c" : "f"]: c.path } : { s: "" });
			out.push({ cmp: c.op }, lit(c.value));
		});
		out.push({ p: "," }, lit(b.then));
	});
	if (otherwise.value !== "") out.push({ p: "," }, lit(otherwise.value));
	out.push({ p: ")" });
	return out;
});
async function pick_cond(b, k, e) {
	const row = await props.pick_field(field_level(others.value, { __ }));
	if (row) b.conds[k].path = row.key;
	nextTick(() => e?.target?.closest?.("button")?.focus?.());
}

// ---- the line of chips
const shown_tokens = computed(() => (mode.value === "words" ? words_tokens.value : tokens.value));
const col_of = (key) => props.columns.find((c) => c.key === key);
const name_of = (t) =>
	t.f ? props.fields[t.f]?.label || t.f : t.c ? col_of(t.c)?.label || __("(removed)") : "";
const typed = ref("");
const input = ref(null);
const hl = ref(0);
const FN_ROWS = computed(() =>
	Object.entries(FUNCTIONS)
		.filter(([k]) => k !== "today" && !(props.conditions && k === "if"))
		.map(([fn, d]) => ({ key: "fn:" + fn, label: __(d.words), fn }))
);
const suggestions = computed(() => {
	const q = typed.value.trim().toLowerCase();
	if (!q || /^[\d.]+$/.test(q) || q.startsWith('"')) return [];
	const fns = FN_ROWS.value.filter((r) => r.label.toLowerCase().startsWith(q));
	const cols = others.value
		.filter((c) => !c.part_of && c.label.toLowerCase().includes(q))
		.map((c) => ({ key: "c:" + c.key, label: c.label, c: c.key }));
	const flds = Object.entries(props.fields)
		.filter(([, f]) => f.label.toLowerCase().includes(q))
		.map(([path, f]) => ({ key: "f:" + path, label: f.label, f: path }));
	return [...fns, ...cols, ...flds].slice(0, 6);
});
function focus_input() {
	nextTick(() => input.value?.focus({ preventScroll: true }));
}
function push(...t) {
	tokens.value.push(...t);
	typed.value = "";
	hl.value = 0;
	focus_input();
}
function take(s) {
	if (s.fn) push({ fn: s.fn }, { p: "(" });
	else if (s.c) push({ c: s.c });
	else push({ f: s.f });
}
// what is typed so far, as a word or a number, when a sign or Enter ends it
function flush() {
	const t = typed.value.trim();
	if (!t) return true;
	if (/^-?\d+(\.\d+)?$/.test(t)) return push({ n: t }), true;
	const q = t.match(/^"(.*)"?$/);
	if (q) return push({ s: q[1].replace(/"$/, "") }), true;
	if (t === "and" || t === "or") return push({ lg: t }), true;
	return false;
}
const SIGN_KEYS = { "+": "+", "-": "-", "*": "*", "/": "/", "×": "*", "÷": "/", "−": "-" };
function keys(e) {
	const ch = e.key;
	const in_text = typed.value.startsWith('"') && !/^".*"$/.test(typed.value.trim());
	if (in_text && ch !== "Enter" && ch !== '"') return;
	if (ch === '"' && in_text) {
		e.preventDefault();
		push({ s: typed.value.slice(1) });
	} else if (SIGN_KEYS[ch] || "(),=<>".includes(ch)) {
		e.preventDefault();
		if (!flush()) return;
		if (SIGN_KEYS[ch]) push({ op: SIGN_KEYS[ch] });
		else if ("(),".includes(ch)) push({ p: ch });
		else push({ cmp: ch });
	} else if (ch === " " && ["and", "or"].includes(typed.value.trim())) {
		e.preventDefault();
		flush();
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
		e.stopPropagation();
		if (suggestions.value.length) take(suggestions.value[hl.value]);
		else if (typed.value.trim()) flush();
		else apply();
	}
}
async function pick_into_line() {
	const row = await props.pick_field(field_level(others.value, { __ }));
	if (row) push(col_of(row.key) ? { c: row.key } : { f: row.key });
	else focus_input();
}

// ---- what it is kept as
const ctx = computed(() => ({
	key: props.column?.key || slug(label.value),
	label: label.value.trim() || __("New column"),
	fields: props.fields,
	columns: others.value,
	nest: props.nest,
}));
const read = computed(() => {
	const p = parse(shown_tokens.value, __);
	if (p.error) return { error: p.error, columns: [] };
	return store(p.tree, ctx.value, __);
});
const why_not = computed(() => {
	if (mode.value === "words") {
		for (const [k, b] of branches.value.entries()) {
			if (b.conds.some((c) => !c.path)) return __("Branch {0}: pick a field", [k + 1]);
			if (b.then === "") return __("Branch {0}: say what it gives", [k + 1]);
		}
	}
	if (read.value.error) return read.value.error;
	if (!label.value.trim()) return __("Name the column");
	const taken = others.value.find(
		(c) => c.label.toLowerCase() === label.value.trim().toLowerCase()
	);
	if (taken || props.fields[slug(label.value)])
		return __("A column is named {0} already", [label.value.trim()]);
	return "";
});
const preview = computed(() => {
	if (read.value.error) return [];
	const all = [...others.value, ...read.value.columns];
	return props.rows.slice(0, 4).map((r) => {
		const v = value_of(ctx.value.key, r, all, props.fields);
		if (v === null || v === "") return __("empty");
		if (typeof v !== "number") return String(v);
		// an arithmetic over amounts of one currency is in it (spec part 1, currency)
		const money = read.value.column?.arithmetic?.match(/\{(base_[a-z_]+)\}/);
		return (money ? "₹ " : "") + v.toLocaleString("en-IN", { maximumFractionDigits: 2 });
	});
});
function apply() {
	if (why_not.value) return;
	props.done({
		key: ctx.value.key,
		label: ctx.value.label,
		columns: read.value.columns,
	});
}
const root = ref(null);
onMounted(() =>
	setTimeout(() => {
		const at = label.value ? input.value : root.value?.querySelector("input");
		at?.focus({ preventScroll: true });
	})
);
const type_word = (t) => ({ number: __("number"), date: __("date"), text: __("text") }[t] || "");
</script>

<template>
	<div ref="root" class="contents" data-row-formula>
		<EditorStep
			:why_not="why_not"
			:apply_label="column ? __('Apply') : __('Add column')"
			:preview="preview"
			:preview_label="__('On {0} orders', [Math.min(rows.length, 4)])"
			@apply="apply"
		>
			<label class="flex flex-col gap-1.5">
				<span class="text-xs text-ink-gray-5">{{ __("Name") }}</span>
				<TextInput v-model="label" size="sm" :placeholder="__('Name the column')" />
			</label>

			<TabButtons v-if="conditions" v-model="mode" :options="MODES" fluid />

			<!-- the line of chips, as choice 13's -->
			<div v-if="mode === 'formula'" class="flex flex-col gap-1.5">
				<span class="text-xs text-ink-gray-5">{{ __("Formula") }}</span>
				<div
					class="flex min-h-[3.25rem] cursor-text flex-wrap items-center gap-1 rounded-4 bg-surface-gray-2 px-1.5 py-1 focus-within:ring-2 focus-within:ring-outline-gray-3"
					data-formula-input
					@click="input?.focus()"
				>
					<template v-for="(t, k) in tokens" :key="k">
						<span
							v-if="t.f || t.c"
							class="inline-flex h-6 max-w-full items-center gap-1 truncate rounded-3 bg-surface-white px-1.5 text-base text-ink-gray-8 shadow-sm"
							data-chip
							:title="name_of(t)"
						>
							<span
								class="size-3.5 shrink-0 text-ink-gray-5"
								:class="
									t.c
										? 'lucide-square-function'
										: fields[t.f]?.icon || 'lucide-type'
								"
							/>
							<span class="truncate">{{ name_of(t) }}</span>
						</span>
						<span
							v-else-if="t.fn"
							class="text-base font-medium text-ink-gray-8"
							data-fn
							>{{ __(FUNCTIONS[t.fn].label) }}</span
						>
						<span v-else-if="t.s !== undefined" class="text-base text-ink-green-7"
							>"{{ t.s }}"</span
						>
						<span v-else class="px-0.5 text-base text-ink-gray-6">{{
							t.op ? SIGNS[t.op] : t.cmp ? CMP[t.cmp] : t.lg || t.p || t.n
						}}</span>
					</template>
					<input
						ref="input"
						v-model="typed"
						type="text"
						class="h-6 min-w-[5rem] flex-1 border-0 bg-transparent p-0 text-base text-ink-gray-8 outline-none placeholder:text-ink-gray-4 focus:ring-0"
						:placeholder="tokens.length ? '' : __('Type a field, a function, a sign')"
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
						@click="take(s)"
					>
						<template #prefix
							><span
								class="size-4 text-ink-gray-5"
								:class="
									s.fn
										? 'lucide-parentheses'
										: s.c
										? 'lucide-square-function'
										: fields[s.f]?.icon
								"
						/></template>
						{{ s.label }}
						<template #suffix
							><span class="text-xs text-ink-gray-5">{{
								s.f
									? type_word(type_of_field(fields[s.f]))
									: s.c
									? __("new column")
									: ""
							}}</span></template
						>
					</ItemListRow>
				</div>
				<div class="flex flex-wrap gap-1" data-formula-buttons>
					<Button
						size="sm"
						icon-left="lucide-plus"
						:label="__('Field…')"
						data-pick-field
						@click="pick_into_line"
					/>
					<Button
						v-for="r in FN_ROWS"
						:key="r.key"
						size="sm"
						:label="__(FUNCTIONS[r.fn].label)"
						:tooltip="r.label"
						@click="take(r)"
					/>
				</div>
				<div class="flex flex-wrap gap-0.5">
					<Button
						v-for="(s, op) in SIGNS"
						:key="op"
						size="sm"
						variant="ghost"
						:label="s"
						:aria-label="s"
						@click="push({ op })"
					/>
					<Button
						v-for="p in ['(', ')', ',']"
						:key="p"
						size="sm"
						variant="ghost"
						:label="p"
						@click="push({ p })"
					/>
					<template v-if="!conditions">
						<Button
							v-for="(s, c) in CMP"
							:key="c"
							size="sm"
							variant="ghost"
							:label="s"
							@click="push({ cmp: c })"
						/>
						<Button
							size="sm"
							variant="ghost"
							:label="__('and')"
							@click="push({ lg: 'and' })"
						/>
						<Button
							size="sm"
							variant="ghost"
							:label="__('or')"
							@click="push({ lg: 'or' })"
						/>
					</template>
				</div>
				<p class="text-xs text-ink-gray-5">
					{{ __('A word in quotes: "Direct". Backspace takes the last part off.') }}
				</p>
			</div>

			<!-- C: an if as condition rows, "and" / "or" between them (11C) -->
			<div v-else class="flex flex-col gap-2" data-if-rows>
				<div
					v-for="(b, k) in branches"
					:key="k"
					class="flex flex-col gap-1.5 rounded-4 border border-outline-gray-1 p-2"
				>
					<span class="text-xs text-ink-gray-5">{{
						k ? __("Else, when") : __("When")
					}}</span>
					<template v-for="(c, j) in b.conds" :key="j">
						<button
							v-if="j"
							type="button"
							class="self-start rounded-3 px-1.5 text-sm text-ink-gray-6 underline decoration-outline-gray-3 underline-offset-2 hover:text-ink-gray-8"
							:aria-label="__('Join: {0}. Change', [b.join])"
							@click="b.join = b.join === 'and' ? 'or' : 'and'"
						>
							{{ b.join === "and" ? __("and") : __("or") }}
						</button>
						<div class="grid grid-cols-[1fr_3.25rem_1fr] gap-1">
							<Button
								size="sm"
								class="min-w-0 !justify-start"
								:icon-left="
									c.path
										? col_of(c.path)
											? 'lucide-square-function'
											: fields[c.path]?.icon
										: 'lucide-plus'
								"
								:label="
									c.path
										? (
												fields[c.path]?.label ||
												col_of(c.path)?.label ||
												c.path
										  )
												.split(' › ')
												.pop()
										: __('Field…')
								"
								:tooltip="
									c.path ? fields[c.path]?.label || col_of(c.path)?.label : ''
								"
								@click="(e) => pick_cond(b, j, e)"
							/>
							<Select
								v-model="c.op"
								size="sm"
								:options="OPS"
								:aria-label="__('How it compares')"
							/>
							<TextInput v-model="c.value" size="sm" :placeholder="__('Value')" />
						</div>
					</template>
					<Button
						size="sm"
						variant="ghost"
						class="self-start"
						icon-left="lucide-plus"
						:label="__('Condition')"
						@click="b.conds.push({ path: '', op: '=', value: '' })"
					/>
					<label class="flex items-center gap-2">
						<span class="w-12 text-sm text-ink-gray-6">{{ __("gives") }}</span>
						<TextInput
							v-model="b.then"
							size="sm"
							class="flex-1"
							:placeholder="__('A word or a number')"
						/>
					</label>
				</div>
				<Button
					size="sm"
					variant="ghost"
					class="self-start"
					icon-left="lucide-plus"
					:label="__('Another branch')"
					@click="branches.push(blank_branch())"
				/>
				<label class="flex items-center gap-2">
					<span class="w-12 text-sm text-ink-gray-6">{{ __("Else") }}</span>
					<TextInput
						v-model="otherwise"
						size="sm"
						class="flex-1"
						:placeholder="__('Empty: the group reads Not set')"
					/>
				</label>
			</div>

			<p v-if="!read.error && read.columns.length" class="text-xs text-ink-gray-5" data-kept>
				{{ kept_words(read.columns, __)
				}}{{ read.column?.type ? " · " + type_word(read.column.type) : "" }}
			</p>
		</EditorStep>
	</div>
</template>
