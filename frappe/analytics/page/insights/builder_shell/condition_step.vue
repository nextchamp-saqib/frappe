<script setup>
// The last step of a filter (grammar P6): how its field is matched, opened on its value now.
//   a list of values (a Select, a Link): "is" or "is not", a checklist with search, "n chosen",
//     Clear and Apply; Space ticks the highlighted value, Enter applies
//   a date: a list of periods; a pick applies, "Between…" asks for two dates in the same step
//   a number: an operator in words and a value (two for "between"); typed or pasted with its
//     separators; Enter applies, and the foot says what is missing before it can
import { computed, nextTick, onMounted, ref, watch } from "vue";
import { Button, Select, TabButtons, TextInput } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import OptionList from "./option_list.vue";
import { key_action, no_match, page, search_groups, step } from "./option_list.js";
import { OPERATORS, parse_number } from "./item_summary.js";
import { BETWEEN, period_groups } from "./periods.js";

const props = defineProps({
	// { label, fieldtype, choices?: [value | { key, label }], periods?: period_groups(...),
	//   kind?: "list" | "date" | "number" | "text" }
	field: { type: Object, required: true },
	// a list [..] or { not, values }; a period's name or { between: [from, to] }; { op, value, to }
	value: { default: null },
	// "Or…" at the foot: apply, and add a condition this may meet instead (grammar F1)
	or: { type: Boolean, default: false },
});
const emit = defineEmits(["done", "or", "back"]);

const kind = computed(() => {
	if (props.field.kind) return props.field.kind;
	const t = props.field.fieldtype;
	if (t === "Date" || t === "Datetime") return "date";
	if (["Currency", "Float", "Int", "Percent"].includes(t)) return "number";
	return "list";
});
const uid = `cs${Math.random().toString(36).slice(2, 8)}`;
const root = ref(null);
const list = ref(null);

// ── a list of values
const picked = ref(new Set(Array.isArray(props.value) ? props.value : props.value?.values || []));
const negate = ref(props.value?.not ? "not" : "is");
// a group takes in what is under it, one group a condition
const tree_many = computed(() =>
	props.field.tree && negate.value !== "not" && picked.value.size > 1
		? __("A group takes in what is under it: pick one, and Or… for the next")
		: ""
);
const IS = [
	{ label: __("is"), value: "is" },
	{ label: __("is not"), value: "not" },
];
const search = ref("");
// opened on a choice, the chosen values come first, all of them in view, and the rest after
// (A1); the split is the one at open, so a tick does not move a row under the pointer
const chosen_at_open = new Set(picked.value);
const values_level = computed(() => {
	const all = (props.field.choices || []).map((c) =>
		typeof c === "object"
			? { key: c.key, label: c.label, hint: c.hint }
			: { key: c, label: String(c) }
	);
	// a chosen value the list does not hold now (a Link's search found others) stays in view
	for (const k of chosen_at_open)
		if (!all.some((o) => o.key === k)) all.unshift({ key: k, label: String(k) });
	if (!chosen_at_open.size) return { groups: [{ label: "", items: all }] };
	return {
		groups: [
			{ label: __("Chosen"), items: all.filter((o) => chosen_at_open.has(o.key)) },
			{ label: __("The rest"), items: all.filter((o) => !chosen_at_open.has(o.key)) },
		],
	};
});
// the server already searched a Link's records, by more than their name: shown as it answered
const values_shown = computed(() =>
	props.field.search
		? values_level.value.groups.filter((g) => g.items.length)
		: search_groups(values_level.value, search.value)
);
const values_flat = computed(() => values_shown.value.flatMap((g) => g.items));
const values_empty = computed(() =>
	search.value.trim()
		? __('No {0} named "{1}"', [props.field.label, search.value.trim()])
		: __("No values yet")
);
const hl = ref(0);
watch(search, () => (hl.value = 0));
// a Link's values come from the server as the search is typed
let typed = null;
watch(search, (q) => {
	if (!props.field.search) return;
	clearTimeout(typed);
	typed = setTimeout(() => props.field.search(q.trim()), 250);
});
function toggle(it) {
	const s = new Set(picked.value);
	s.has(it.key) ? s.delete(it.key) : s.add(it.key);
	picked.value = s;
}
const list_value = () =>
	negate.value === "not" ? { not: true, values: [...picked.value] } : [...picked.value];

// ── a date
const PERIODS = props.field.periods || period_groups({}, __);
const between = ref(!!props.value?.between);
const from = ref(props.value?.between?.[0] || "");
const to = ref(props.value?.between?.[1] || "");
// searched as every list of the picker is: "quarter", "fiscal"
const period_query = ref("");
const periods_shown = computed(() => search_groups({ groups: PERIODS }, period_query.value));
const period_flat = computed(() => periods_shown.value.flatMap((g) => g.items));
const no_period = computed(() => no_match({ noun: __("period") }, period_query.value, __));
// a value the list does not hold ({ other: its words }) is said above it, and nothing is marked
const other = props.value?.other || "";
const period_now = computed(() =>
	props.value?.between ? BETWEEN : other ? null : props.value || "Any time"
);
function pick_period(it) {
	if (!it) return;
	if (it.key === BETWEEN) {
		between.value = true;
		return nextTick(() => root.value?.querySelector("input")?.focus());
	}
	emit("done", it.key);
}

// ── a text
const TEXT_OPS = [
	{ label: __("is"), value: "=" },
	{ label: __("is not"), value: "!=" },
	{ label: __("contains"), value: "like" },
	{ label: __("does not contain"), value: "not like" },
];
const text_op = ref(kind.value === "text" ? props.value?.op || "=" : "=");
const text = ref(kind.value === "text" ? props.value?.value ?? "" : "");

// ── a number
const OPS = Object.entries(OPERATORS).map(([value, label]) => ({ label: __(label), value }));
const op = ref(props.value?.op || ">");
const num = ref(props.value?.value ?? "");
const num2 = ref(props.value?.to ?? "");
const number_value = computed(() => ({
	op: op.value,
	value: parse_number(num.value),
	to: op.value === "between" ? parse_number(num2.value) : undefined,
}));
const why_not = computed(() => {
	if (kind.value === "date" && between.value) {
		if (!from.value || !to.value) return __("Pick both dates");
		if (from.value > to.value) return __("The first date is after the second");
		return "";
	}
	if (kind.value === "text") return String(text.value).trim() ? "" : __("Type a value");
	if (kind.value === "list") return tree_many.value;
	if (kind.value !== "number") return "";
	if (number_value.value.value == null)
		return String(num.value).trim() ? __("Type a number") : __("Type a value");
	if (op.value === "between" && number_value.value.to == null)
		return __("Type the second value");
	return "";
});

function apply() {
	if (why_not.value) return;
	if (kind.value === "list") emit("done", list_value());
	else if (kind.value === "number") emit("done", number_value.value);
	else if (kind.value === "text")
		emit("done", { op: text_op.value, value: String(text.value).trim() });
	else if (between.value) emit("done", { between: [from.value, to.value] });
}

// keys of the two lists: the checklist's search and the period list take ↑ ↓ Enter
function list_keys(e, flat, highlight, set, on_pick, query = "") {
	const action = key_action(e, { query, depth: 1 });
	if (!action) return;
	if (action === "back") {
		e.preventDefault();
		return emit("back");
	}
	if (action === "into") return;
	e.preventDefault();
	if (action === "pick") return on_pick(flat[highlight]);
	if (action === "page_down" || action === "page_up") {
		const k = page(flat, highlight, action === "page_down" ? 1 : -1);
		set(k);
		return list.value?.scroll_to(k);
	}
	const delta = action === "down" || action === "first" ? 1 : -1;
	const from_k = action === "first" ? -1 : action === "last" ? 0 : highlight;
	const k = step(flat, from_k, delta);
	if (k >= 0) {
		set(k);
		list.value?.scroll_to(k);
	}
}
function checklist_keys(e) {
	if (e.key === " " && !search.value && values_flat.value[hl.value]) {
		e.preventDefault();
		return toggle(values_flat.value[hl.value]);
	}
	if (e.key === "Enter") {
		e.preventDefault();
		return apply();
	}
	list_keys(e, values_flat.value, hl.value, (k) => (hl.value = k), toggle, search.value);
}
// on a value the list does not hold nothing is highlighted, so Enter does not replace it
const period_at = () =>
	other
		? -1
		: Math.max(
				period_flat.value.findIndex((p) => p.key === period_now.value),
				0
		  );
const period_hl = ref(period_at());
function period_keys(e) {
	list_keys(
		e,
		period_flat.value,
		period_hl.value,
		(k) => (period_hl.value = k),
		pick_period,
		period_query.value
	);
}
// a search cleared is the list as it opened
watch(
	period_query,
	(q) => (period_hl.value = q ? Math.max(step(period_flat.value, -1, 1), 0) : period_at())
);

onMounted(() => {
	nextTick(() => {
		list.value?.scroll_to_current?.();
		const el =
			root.value?.querySelector("[data-step-focus]") || root.value?.querySelector("input");
		el?.focus({ preventScroll: true });
	});
});
</script>

<template>
	<div ref="root" class="flex min-w-0 flex-1 flex-col" data-condition :data-kind="kind">
		<p
			v-if="other"
			class="border-b border-outline-gray-1 px-3 py-2 text-sm text-ink-gray-6"
			data-condition-now
		>
			{{ __("Now: {0}", [other]) }}
		</p>
		<!-- a list of values -->
		<template v-if="kind === 'list'">
			<div class="border-b border-outline-gray-1 p-1.5">
				<TabButtons v-model="negate" :options="IS" />
			</div>
			<div
				class="flex items-center gap-2 border-b border-outline-gray-1 px-3"
				data-slot="search"
			>
				<span class="lucide-search size-4 shrink-0 text-ink-gray-5" aria-hidden="true" />
				<input
					v-model="search"
					type="text"
					role="combobox"
					aria-expanded="true"
					:aria-controls="uid"
					:aria-activedescendant="values_flat.length ? `${uid}-${hl}` : undefined"
					class="min-w-0 flex-1 border-0 bg-transparent px-0 py-2 text-base text-ink-gray-8 outline-none placeholder:text-ink-gray-4 focus:ring-0"
					:placeholder="__('Search {0}', [field.label])"
					:aria-label="__('Search {0}', [field.label])"
					autocomplete="off"
					data-step-focus
					@keydown="checklist_keys"
				/>
			</div>
			<OptionList
				:id="uid"
				ref="list"
				v-model:highlight="hl"
				:groups="values_shown"
				:checked="picked"
				:max_height="240"
				:empty_text="values_empty"
				@pick="toggle"
			/>
			<p
				v-if="tree_many"
				class="mt-auto border-t border-outline-gray-1 px-2.5 py-1.5 text-sm text-ink-gray-6"
				role="status"
				data-step-why
			>
				{{ tree_many }}
			</p>
			<div
				class="flex items-center gap-2 border-t border-outline-gray-1 p-1.5"
				:class="{ 'mt-auto': !tree_many }"
				data-step-foot
			>
				<span
					class="min-w-0 flex-1 truncate px-1 text-sm text-ink-gray-5"
					aria-live="polite"
					>{{
						picked.size
							? __("{0} chosen", [picked.size])
							: __("Any {0}", [field.label])
					}}</span
				>
				<Button
					v-if="or"
					size="sm"
					variant="ghost"
					icon-left="lucide-split"
					:label="__('Or…')"
					:tooltip="__('Apply, and add a condition this may meet instead')"
					:disabled="!!tree_many"
					@click="emit('or', list_value())"
				/>
				<Button
					size="sm"
					:label="__('Clear')"
					:disabled="!picked.size"
					@click="picked = new Set()"
				/>
				<Button
					size="sm"
					variant="solid"
					:label="__('Apply')"
					:disabled="!!tree_many"
					@click="apply"
				/>
			</div>
		</template>

		<!-- a date: a period, or two dates -->
		<template v-else-if="kind === 'date'">
			<template v-if="!between">
				<div
					class="flex items-center gap-2 border-b border-outline-gray-1 px-3"
					data-slot="search"
				>
					<span
						class="lucide-search size-4 shrink-0 text-ink-gray-5"
						aria-hidden="true"
					/>
					<input
						v-model="period_query"
						type="text"
						role="combobox"
						aria-expanded="true"
						:aria-controls="uid"
						:aria-activedescendant="
							period_flat.length ? `${uid}-${period_hl}` : undefined
						"
						class="min-w-0 flex-1 border-0 bg-transparent px-0 py-2 text-base text-ink-gray-8 outline-none placeholder:text-ink-gray-4 focus:ring-0"
						:placeholder="__('Search the periods')"
						:aria-label="__('Search the periods')"
						autocomplete="off"
						data-step-focus
						@keydown="period_keys"
					/>
				</div>
				<OptionList
					:id="uid"
					ref="list"
					v-model:highlight="period_hl"
					:groups="periods_shown"
					:current="period_now"
					:max_height="320"
					:empty_text="no_period"
					@pick="pick_period"
				/>
				<div
					class="mt-auto flex h-7 shrink-0 items-center gap-3 overflow-hidden whitespace-nowrap border-t border-outline-gray-1 px-3 text-xs text-ink-gray-5"
					data-step-keys
				>
					<span v-if="period_flat.length"
						><kbd class="font-sans">Enter</kbd> {{ __("Pick") }}</span
					>
					<span><kbd class="font-sans">←</kbd> {{ __("Back") }}</span>
					<span><kbd class="font-sans">Esc</kbd> {{ __("Close") }}</span>
				</div>
			</template>
			<div v-else class="flex flex-col gap-2 p-2" @keydown.enter.prevent="apply">
				<label class="flex flex-col gap-1.5 text-xs text-ink-gray-5">
					{{ __("From") }}
					<TextInput v-model="from" size="sm" type="date" />
				</label>
				<label class="flex flex-col gap-1.5 text-xs text-ink-gray-5">
					{{ __("To") }}
					<TextInput v-model="to" size="sm" type="date" />
				</label>
			</div>
			<div
				v-if="between"
				class="mt-auto flex items-center gap-2 border-t border-outline-gray-1 p-1.5"
				data-step-foot
			>
				<span class="min-w-0 flex-1 truncate px-1 text-sm text-ink-gray-5">{{
					why_not
				}}</span>
				<Button size="sm" :label="__('Periods')" @click="between = false" />
				<Button
					size="sm"
					variant="solid"
					:label="__('Apply')"
					:disabled="!!why_not"
					@click="apply"
				/>
			</div>
		</template>

		<!-- a text: how it is matched, and the words -->
		<template v-else-if="kind === 'text'">
			<div class="flex flex-col gap-2 p-2">
				<Select
					v-model="text_op"
					size="sm"
					:options="TEXT_OPS"
					:aria-label="__('How {0} is matched', [field.label])"
				/>
				<TextInput
					v-model="text"
					size="sm"
					type="text"
					:placeholder="__('Value')"
					:aria-label="__('Value')"
					data-step-focus
					@keydown.enter.prevent="apply"
				/>
			</div>
			<div
				class="mt-auto flex items-center gap-2 border-t border-outline-gray-1 p-1.5"
				data-step-foot
			>
				<span
					class="min-w-0 flex-1 truncate px-1 text-sm text-ink-gray-5"
					aria-live="polite"
					>{{ why_not }}</span
				>
				<Button
					size="sm"
					variant="solid"
					:label="__('Apply')"
					:disabled="!!why_not"
					@click="apply"
				/>
			</div>
		</template>

		<!-- a number -->
		<template v-else>
			<div class="flex flex-col gap-2 p-2">
				<Select
					v-model="op"
					size="sm"
					:options="OPS"
					:aria-label="__('How {0} is matched', [field.label])"
				/>
				<div class="flex items-center gap-2">
					<TextInput
						v-model="num"
						size="sm"
						type="text"
						inputmode="decimal"
						class="min-w-0 flex-1"
						:placeholder="__('Value')"
						:aria-label="__('Value')"
						data-step-focus
						@keydown.enter.prevent="apply"
					/>
					<template v-if="op === 'between'">
						<span class="text-sm text-ink-gray-5">{{ __("and") }}</span>
						<TextInput
							v-model="num2"
							size="sm"
							type="text"
							inputmode="decimal"
							class="min-w-0 flex-1"
							:aria-label="__('Second value')"
							@keydown.enter.prevent="apply"
						/>
					</template>
				</div>
			</div>
			<div
				class="mt-auto flex items-center gap-2 border-t border-outline-gray-1 p-1.5"
				data-step-foot
			>
				<span
					class="min-w-0 flex-1 truncate px-1 text-sm text-ink-gray-5"
					aria-live="polite"
					>{{ why_not }}</span
				>
				<Button
					v-if="or"
					size="sm"
					variant="ghost"
					icon-left="lucide-split"
					:label="__('Or…')"
					:disabled="!!why_not"
					@click="emit('or', number_value)"
				/>
				<Button
					size="sm"
					variant="solid"
					:label="__('Apply')"
					:disabled="!!why_not"
					@click="apply"
				/>
			</div>
		</template>
	</div>
</template>
