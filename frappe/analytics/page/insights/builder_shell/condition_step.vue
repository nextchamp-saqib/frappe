<script setup>
// The last step of a filter (grammar P6): how its field is matched, opened on its value now.
//   a list of values (a Select, a Link): how it is matched on top ("is", "is not", and where the
//     field takes them "contains", "does not contain", "is set", "is not set"); for "is" and "is
//     not" a checklist with search, "n chosen", Clear and Apply; Enter or Space ticks the
//     highlighted value, Ctrl or ⌘ Enter applies
//   a date: a list of periods; a pick applies. The list's own rows ask in the same step: "Last…"
//     a number and a unit, "Before…" and "After…" one day, "Between…" two, a date filter's "At
//     least … ago" a number and a unit. It opens on the list,
//     a value of an own row marked on that row with its words as the hint; the row opens its step
//     with the value filled
//   a number, a text: an operator in words and a value (two for "between"); typed or pasted with
//     its separators; Enter applies, and the foot says what is missing before it can
// "Is set" and "is not set" are offered where the field says `set`; what empty is, is the
// engine's (IS_SET_EMPTY_VALUES).
import { computed, inject, nextTick, onMounted, ref, watch } from "vue";
import { Button, Checkbox, DatePicker, Select, TextInput } from "frappe-ui";
import { useHost } from "@framework/ui/island";
import { translate as __ } from "@framework/ui/utils";

import ListState from "./list_state.vue";
import OptionList from "./option_list.vue";
import {
	checklist_key_action,
	key_action,
	no_match,
	page,
	search_groups,
	step,
} from "./option_list.js";
import { OPERATORS, parse_number } from "./item_summary.js";
import {
	AGO_UNITS,
	IS_SET,
	NOT_SET,
	UNITS,
	mark_own,
	own_step,
	period_groups,
	period_row,
	period_words,
	range_of_period,
	typed_period,
} from "./periods.js";

const props = defineProps({
	// { label, fieldtype, choices?: [value | { key, label }], periods?: period_groups(...),
	//   kind?: "list" | "date" | "number" | "text", contains?: a list takes words, set?: "is set",
	//   is_only?: a list is matched by "is" alone, and draws no row for how,
	//   hours?: "Last…" takes hours, words?: (value) => what the item says of a period,
	//   start?: { op, value } a new number condition opens on }
	field: { type: Object, required: true },
	// a list [..] or { not, values } or { op: "like", value }; a period's name or { between },
	// { before }, { after }, { last, unit, to_date }, { ago, unit }; { op, value, to }; on any { set }
	value: { default: null },
	// "Or…" at the foot: apply, and add a condition this may meet instead (grammar F1)
	or: { type: Boolean, default: false },
	// whether ← goes Back: not where the step is the picker's first
	back: { type: Boolean, default: true },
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

// is set, is not set: the same two words on every kind
// an amount of several currencies is compared in each row's own (critic 5 A-2): the result marks
// a filter on it, and a result's column says it before there is one (a filter from a column head)
const explore = inject("explore", null);
const each_currency = computed(() => {
	const name = props.field.fieldname;
	if (!explore || !name) return false;
	if ((explore.in_each_currency?.value?.filters || []).includes(name)) return true;
	const c = explore.result?.value?.columns?.find((x) => x.name === name);
	if (!c) return false;
	if (c.currency_by) return new Set(Object.values(c.currency_by.currencies || {})).size > 1;
	return Boolean(c.currency_field) && (c.currencies || []).length > 1;
});
const SET_OPS = props.field.set
	? [
			{ label: __("is set"), value: "set" },
			{ label: __("is not set"), value: "not set" },
	  ]
	: [];
const set_now = typeof props.value?.set === "boolean" ? (props.value.set ? "set" : "not set") : "";
const is_set_op = (o) => o === "set" || o === "not set";
const set_value = (o) => ({ set: o === "set" });
// what empty is, said: a number left empty is stored as 0, so 0 is empty too (the engine's rule)
const empty_words = (o) => {
	const number = kind.value === "number";
	if (o === "set")
		return number
			? __("Every row where {0} is filled in and not 0", [props.field.label])
			: __("Every row where {0} is filled in", [props.field.label]);
	return number
		? __("Every row where {0} is 0 or empty", [props.field.label])
		: __("Every row where {0} is empty", [props.field.label]);
};

// ── a list of values
const picked = ref(new Set(Array.isArray(props.value) ? props.value : props.value?.values || []));
const MATCH = [
	{ label: __("is"), value: "is" },
	...(props.field.is_only ? [] : [{ label: __("is not"), value: "not" }]),
	...(props.field.contains
		? [
				{ label: __("contains"), value: "like" },
				{ label: __("does not contain"), value: "not like" },
		  ]
		: []),
	...SET_OPS,
];
const match = ref(
	set_now ||
		(["like", "not like"].includes(props.value?.op) ? props.value.op : "") ||
		(props.value?.not ? "not" : "is")
);
const negate = computed(() => (match.value === "not" ? "not" : "is"));
const checklist = computed(() => match.value === "is" || match.value === "not");
const words = ref(["like", "not like"].includes(props.value?.op) ? props.value.value ?? "" : "");
// a new way of matching takes the focus to what it asks for
watch(match, () => nextTick(() => root.value?.querySelector("[data-match-body] input")?.focus()));
const search = ref("");
// opened on a choice, the chosen values come first, all of them in view, and the rest after
// (A1), with no heading over either (quiet screens, rule 5: a ticked box says it); the split is
// the one at open, so a tick does not move a row under the pointer
const chosen_at_open = new Set(picked.value);
// a tree's rows keep their depth, and a group's hint ("and all under it") always shows
const choice_rows = () =>
	(props.field.choices || []).map((c) =>
		typeof c === "object"
			? {
					key: c.key,
					label: c.label,
					hint: c.hint,
					depth: c.depth,
					hint_always: c.hint_always,
			  }
			: { key: c, label: String(c) }
	);
const values_level = computed(() => {
	const all = choice_rows();
	// the list says how it is ordered ("A to Z", "As the tree"), when the field says
	if (!chosen_at_open.size) return { groups: [{ label: props.field.order || "", items: all }] };
	// in the order the value holds them, as the bar says them; one the list does not hold now (a
	// Link's search found others) stays in view
	const chosen = [...chosen_at_open].map(
		(k) => all.find((o) => o.key === k) || { key: k, label: String(k) }
	);
	return {
		groups: [
			{ label: "", items: [...chosen, ...all.filter((o) => !chosen_at_open.has(o.key))] },
		],
	};
});
// the server searches a Link's records by more than their name: a search typed shows its answer
// alone, so a chosen row it did not find is not highlighted; until it answers, the rows named so
const answered = ref("");
// a search the server did not answer: it says so, and the chosen rows stay to untick
const search_failed = computed(
	() => props.field.failed != null && props.field.failed === search.value.trim()
);
const values_shown = computed(() => {
	const q = search.value.trim();
	if (!props.field.search) return search_groups(values_level.value, q);
	if (search_failed.value) {
		const all = values_level.value.groups.flatMap((g) => g.items);
		const chosen = [...picked.value].map(
			(k) => all.find((o) => o.key === k) || { key: k, label: String(k) }
		);
		return chosen.length ? [{ label: "", items: chosen }] : [];
	}
	if (!q) return values_level.value.groups.filter((g) => g.items.length);
	const found = { groups: [{ label: "", items: choice_rows() }] };
	return answered.value === q
		? found.groups.filter((g) => g.items.length)
		: search_groups(found, q);
});
const values_flat = computed(() => values_shown.value.flatMap((g) => g.items));
// the values asked of the server and not come yet: a loading row, not "No values yet"
const values_loading = computed(
	() => props.field.loading != null && !values_flat.value.length && !search_failed.value
);
const values_empty = computed(() =>
	search_failed.value
		? __("Nothing chosen yet")
		: search.value.trim()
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
	typed = setTimeout(() => {
		const t = q.trim();
		Promise.resolve(props.field.search(t)).then(() => {
			if (search.value.trim() === t) answered.value = t;
		});
	}, 250);
});
function retry_search() {
	const t = search.value.trim();
	Promise.resolve(props.field.search(t)).then(() => {
		if (search.value.trim() === t) answered.value = t;
	});
	search_input.value?.focus({ preventScroll: true });
}
function toggle(it) {
	const s = new Set(picked.value);
	s.has(it.key) ? s.delete(it.key) : s.add(it.key);
	picked.value = s;
}
// a row ticked by the pointer leaves the keys with the search: Enter, Ctrl Enter, typing
function click_toggle(it) {
	toggle(it);
	search_input.value?.focus({ preventScroll: true });
}
const search_input = ref(null);
const list_value = () => {
	if (is_set_op(match.value)) return set_value(match.value);
	if (!checklist.value) return { op: match.value, value: String(words.value).trim() };
	return negate.value === "not" ? { not: true, values: [...picked.value] } : [...picked.value];
};

// ── a date: the list, or one of its own steps ("between", "before", "after", "last", "ago")
// a field's periods can come after it opens (whether the site has a fiscal year)
const PERIODS = computed(() => props.field.periods || period_groups({}, __));
const own = ref(null);
const from = ref("");
const to = ref("");
const last_n = ref("");
const last_unit = ref("week");
const to_date = ref(false);
// an own row's step opens on the value now when it is of its kind, else empty
function fill_own(step) {
	const v = own_step(props.value) === step ? props.value : {};
	from.value = v.between?.[0] || v.after || "";
	to.value = v.between?.[1] || v.before || "";
	const n = v.last || v.ago;
	last_n.value = n ? String(n) : "";
	last_unit.value = v.unit || (step === "ago" ? "day" : "week");
	to_date.value = Boolean(v.to_date);
}
const UNIT_WORDS = {
	hour: __("hours"),
	day: __("days"),
	week: __("weeks"),
	month: __("months"),
	quarter: __("quarters"),
	year: __("years"),
};
const LAST_UNITS = [...(props.field.hours ? ["hour"] : []), ...UNITS].map((u) => ({
	label: UNIT_WORDS[u],
	value: u,
}));
const AGO_UNIT_OPTIONS = AGO_UNITS.map((u) => ({ label: UNIT_WORDS[u], value: u }));
// to date has no meaning for a day or an hour: the period is the day
const can_to_date = computed(() => !["day", "hour"].includes(last_unit.value));
const last_count = computed(() => {
	const t = String(last_n.value).trim();
	return /^\d+$/.test(t) && +t >= 1 && +t <= 1000 ? +t : null;
});
const back_row = ref(null);
const back_count = computed(() => {
	const t = String(last_n.value).trim();
	return /^\d+$/.test(t) && +t >= 1 && +t <= 24 ? +t : null;
});
const own_value = computed(() => {
	if (own.value === "back") return { ...back_row.value.of, back: back_count.value };
	if (own.value === "between") return { between: [from.value, to.value] };
	if (own.value === "before") return { before: to.value };
	if (own.value === "after") return { after: from.value };
	if (own.value === "ago") return { ago: last_count.value, unit: last_unit.value };
	return {
		last: last_count.value,
		unit: last_unit.value,
		to_date: can_to_date.value && to_date.value,
	};
});
// what the step will make, in the item's words: "Last 8 weeks to date", "Before 30-06-2026"
const host = useHost();
// the site's way of writing a date, in frappe-ui's DatePicker as dayjs reads it ("DD-MM-YYYY")
const date_format = (host.date_format || "yyyy-mm-dd").toUpperCase();
const day = (d) => (host.format ? host.format(d, { fieldtype: "Date" }) : d);
const own_words = computed(() =>
	why_not.value
		? ""
		: own.value === "back"
		? back_row.value.words(back_count.value)
		: period_words(range_of_period(own_value.value), { __, day, locale: host.locale })
);
const OWN_TITLE = {
	last: __("Days, weeks, months or years"),
	ago: __("At least how long ago"),
	before: __("Before a day"),
	after: __("After a day"),
	between: __("Between two days"),
};
// searched as every list of the picker is: "quarter", "fiscal"
const period_query = ref("");
// the own row that holds the value now says it: "Between…  1 Oct – 31 Oct 2026"
const marked_periods = computed(() =>
	mark_own(
		PERIODS.value,
		props.value,
		props.field.words ||
			((v) => period_words(range_of_period(v), { __, day, locale: host.locale }))
	)
);
// "last 8 weeks" typed is a row of its own, first: it applies as the Last… step would
const periods_shown = computed(() => {
	const groups = search_groups({ groups: marked_periods.value }, period_query.value);
	const typed = typed_period(period_query.value, { hours: props.field.hours });
	if (!typed) return groups;
	const label = period_words(range_of_period(typed), { __ });
	// a preset of the same words is the row already
	if (groups.some((g) => g.items.some((i) => i.label === label))) return groups;
	return [{ label: "", items: [{ key: `typed:${label}`, label, value: typed }] }, ...groups];
});
const period_flat = computed(() => periods_shown.value.flatMap((g) => g.items));
const no_period = computed(() => no_match({ noun: __("period") }, period_query.value, __));
// a value the list does not hold ({ other: its words }) is said above it, and nothing is marked
const other = props.value?.other || "";
const period_now = computed(() => {
	if (other) return null;
	if (set_now) return set_now === "set" ? IS_SET : NOT_SET;
	return period_row(props.value);
});
function pick_period(it) {
	// a greyed row says why in the foot; Enter on it picks nothing, as in every step's list
	if (!it || it.disabled) return;
	if (it.back) {
		back_row.value = it.back;
		last_n.value = it.back.n ? String(it.back.n) : "";
		own.value = "back";
		return nextTick(() => root.value?.querySelector("[data-own] input")?.focus());
	}
	if (it.value) return emit("done", it.value);
	if (it.key === IS_SET || it.key === NOT_SET) return emit("done", { set: it.key === IS_SET });
	const step = own_step(it.key);
	if (step) {
		fill_own(step);
		own.value = step;
		return nextTick(() => root.value?.querySelector("[data-own] input")?.focus());
	}
	emit("done", it.key);
}

// ── a text
const TEXT_OPS = [
	{ label: __("is"), value: "=" },
	{ label: __("is not"), value: "!=" },
	{ label: __("contains"), value: "like" },
	{ label: __("does not contain"), value: "not like" },
	...SET_OPS,
];
const text_op = ref(kind.value === "text" ? set_now || props.value?.op || "=" : "=");
const text = ref(kind.value === "text" ? props.value?.value ?? "" : "");

// ── a number
const OPS = [
	...Object.entries(OPERATORS).map(([value, label]) => ({ label: __(label), value })),
	...SET_OPS,
];
// a new condition opens on the field's own start (a funnel's stage: "at least 1"), else "more than"
const op = ref(set_now || props.value?.op || props.field.start?.op || ">");
const num = ref(props.value?.value ?? (props.value ? "" : props.field.start?.value ?? ""));
const num2 = ref(props.value?.to ?? "");
const number_value = computed(() => ({
	op: op.value,
	value: parse_number(num.value),
	to: op.value === "between" ? parse_number(num2.value) : undefined,
}));
const why_not = computed(() => {
	if (kind.value === "date" && own.value) {
		if (own.value === "back") {
			if (!String(last_n.value).trim()) return __("Type how many");
			return back_count.value ? "" : __("Type a whole number from 1 to 24");
		}
		if (own.value === "last" || own.value === "ago") {
			if (!String(last_n.value).trim()) return __("Type how many");
			return last_count.value ? "" : __("Type a whole number from 1 to 1000");
		}
		if (own.value === "before") return to.value ? "" : __("Pick a day");
		if (own.value === "after") return from.value ? "" : __("Pick a day");
		if (!from.value || !to.value) return __("Pick both dates");
		if (from.value > to.value) return __("The first date is after the second");
		return "";
	}
	if (kind.value === "text") {
		if (is_set_op(text_op.value)) return "";
		return String(text.value).trim() ? "" : __("Type a value");
	}
	if (kind.value === "list") {
		if (checklist.value && values_loading.value) return __("Loading the values…");
		if (checklist.value || is_set_op(match.value)) return "";
		return String(words.value).trim() ? "" : __("Type a value");
	}
	if (kind.value !== "number") return "";
	if (is_set_op(op.value)) return "";
	if (number_value.value.value == null)
		return String(num.value).trim() ? __("Type a number") : __("Type a value");
	if (op.value === "between" && number_value.value.to == null)
		return __("Type the second value");
	return "";
});

function apply() {
	if (why_not.value) return;
	if (kind.value === "list") emit("done", list_value());
	else if (kind.value === "number")
		emit("done", is_set_op(op.value) ? set_value(op.value) : number_value.value);
	else if (kind.value === "text")
		emit(
			"done",
			is_set_op(text_op.value)
				? set_value(text_op.value)
				: { op: text_op.value, value: String(text.value).trim() }
		);
	else if (own.value) emit("done", own_value.value);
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
	const row = values_flat.value[hl.value];
	const action = checklist_key_action(e, { query: search.value, depth: 1, has_row: !!row });
	if (action === "apply" || action === "pick") {
		e.preventDefault();
		return action === "apply" ? apply() : toggle(row);
	}
	list_keys(e, values_flat.value, hl.value, (k) => (hl.value = k), toggle, search.value);
}
const apply_key = /Mac|iPhone|iPad/.test(globalThis.navigator?.platform || "") ? "⌘" : "Ctrl";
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
// Periods, from an own row's step: the list as it opened, on the value now
function back_to_periods() {
	own.value = null;
	period_query.value = "";
	period_hl.value = period_at();
	nextTick(() => {
		list.value?.scroll_to(period_hl.value, "center");
		root.value?.querySelector("[data-step-focus]")?.focus({ preventScroll: true });
	});
}
// periods that come after the step opened (a fiscal year): the list lands on the value again
watch(PERIODS, () => {
	if (own.value || period_query.value) return;
	period_hl.value = period_at();
	nextTick(() => list.value?.scroll_to(period_hl.value, "center"));
});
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
		<!-- a list of values: how it is matched, then its values or its words -->
		<template v-if="kind === 'list'">
			<div
				v-if="MATCH.length > 1"
				class="flex flex-col border-b border-outline-gray-1 p-1.5"
			>
				<Select
					v-model="match"
					size="sm"
					:options="MATCH"
					side="bottom"
					:aria-label="__('How {0} is matched', [field.label])"
					data-match
				/>
			</div>
			<template v-if="checklist">
				<div
					class="flex items-center gap-2 border-b border-outline-gray-1 px-3"
					data-slot="search"
				>
					<span
						class="lucide-search size-4 shrink-0 text-ink-gray-5"
						aria-hidden="true"
					/>
					<input
						ref="search_input"
						v-model="search"
						type="text"
						role="combobox"
						aria-expanded="true"
						:aria-controls="uid"
						:aria-activedescendant="values_flat.length ? `${uid}-${hl}` : undefined"
						class="min-w-0 flex-1 border-0 bg-transparent px-0 py-2 text-base text-ink-gray-8 outline-none placeholder:text-ink-gray-4 focus:ring-0"
						:placeholder="__('Search')"
						:aria-label="__('Search {0}', [field.label])"
						autocomplete="off"
						data-step-focus
						@keydown="checklist_keys"
					/>
				</div>
				<!-- the picker's one loading row and failing row: a Link's values are asked of the
				server, and say so while they come (critic 6 #16) -->
				<ListState
					:loading="values_loading"
					:error="
						search_failed ? __('Could not load the values of {0}', [field.label]) : ''
					"
					:retry="retry_search"
				/>
				<OptionList
					v-if="!values_loading"
					:id="uid"
					ref="list"
					v-model:highlight="hl"
					:groups="values_shown"
					:checked="picked"
					:max_height="240"
					:empty_text="values_empty"
					@pick="click_toggle"
				/>
			</template>
			<div v-else class="flex flex-col gap-2 p-2" data-match-body>
				<TextInput
					v-if="!is_set_op(match)"
					v-model="words"
					size="sm"
					type="text"
					:placeholder="__('Value')"
					:aria-label="__('Value')"
					@keydown.enter.prevent="apply"
				/>
				<p v-else class="px-1 text-sm text-ink-gray-6">
					{{ empty_words(match) }}
				</p>
			</div>
			<!-- one foot, as frappe-ui MultiSelect's: what is chosen and the keys at its start (a
			hint that has no room is left out whole), Clear and Apply at its end. The key that
			applies comes first, so a 271px panel still says it beside "n chosen" (grammar A2,
			critic 5 B-9) -->
			<div
				class="mt-auto flex items-center gap-2 border-t border-outline-gray-1 p-1.5"
				data-step-foot
			>
				<span
					v-if="!checklist"
					class="min-w-0 flex-1 truncate px-1 text-sm text-ink-gray-5"
					aria-live="polite"
					>{{ why_not }}</span
				>
				<!-- one line, as MultiSelect's foot: a hint with no room goes whole to a hidden second
				     line, never cut, never a second line in view (critic 6 #20) -->
				<span
					v-else
					class="flex max-h-4 min-w-0 flex-1 flex-wrap items-center gap-x-3 overflow-hidden whitespace-nowrap px-1.5 text-xs leading-4 text-ink-gray-5"
					data-step-keys
				>
					<span v-if="picked.size" class="text-ink-gray-7" aria-live="polite">{{
						__("{0} chosen", [picked.size])
					}}</span>
					<span
						><kbd class="font-sans">{{ apply_key }} Enter</kbd> {{ __("Apply") }}</span
					>
					<span v-if="values_flat.length"
						><kbd class="font-sans">Enter</kbd> {{ __("Tick") }}</span
					>
					<span><kbd class="font-sans">Esc</kbd> {{ __("Close") }}</span>
				</span>
				<Button
					v-if="or"
					size="sm"
					variant="ghost"
					icon-left="lucide-split"
					:label="__('Or…')"
					:tooltip="__('Apply, and add a condition this may meet instead')"
					:disabled="!!why_not"
					@click="emit('or', list_value())"
				/>
				<Button
					v-if="checklist"
					size="sm"
					:label="__('Clear')"
					:disabled="!picked.size"
					@click="picked = new Set()"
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

		<!-- a date: a period, or two dates -->
		<template v-else-if="kind === 'date'">
			<template v-if="!own">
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
						:placeholder="__('Search')"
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
					:level="{ hints: 'always' }"
					:current="field.also_current ? [period_now, field.also_current] : period_now"
					:max_height="320"
					:empty_text="no_period"
					@pick="pick_period"
				/>
				<!-- a row that cannot be picked says why here, as step_picker.vue's foot does (N3) -->
				<p
					v-if="period_flat[period_hl]?.disabled && period_flat[period_hl]?.title"
					class="mt-auto shrink-0 border-t border-outline-gray-1 px-3 py-1.5 text-xs text-ink-gray-6"
					role="status"
					data-step-why
				>
					{{ period_flat[period_hl].title }}
				</p>
				<div
					v-else
					class="mt-auto flex h-7 shrink-0 items-center gap-3 overflow-hidden whitespace-nowrap border-t border-outline-gray-1 px-3 text-xs text-ink-gray-5"
					data-step-keys
				>
					<span v-if="period_flat.length"
						><kbd class="font-sans">Enter</kbd> {{ __("Pick") }}</span
					>
					<span v-if="back"><kbd class="font-sans">←</kbd> {{ __("Back") }}</span>
					<span><kbd class="font-sans">Esc</kbd> {{ __("Close") }}</span>
				</div>
			</template>
			<div
				v-else
				class="flex flex-col gap-2 p-2"
				:data-own="own"
				@keydown.enter.prevent="apply"
			>
				<p class="px-0.5 text-sm font-medium text-ink-gray-8">
					{{ own === "back" ? back_row.title : OWN_TITLE[own] }}
				</p>
				<TextInput
					v-if="own === 'back'"
					v-model="last_n"
					size="sm"
					type="text"
					inputmode="numeric"
					class="w-16"
					:aria-label="__('How many')"
				/>
				<template v-if="own === 'last' || own === 'ago'">
					<div class="flex items-center gap-2">
						<TextInput
							v-model="last_n"
							size="sm"
							type="text"
							inputmode="numeric"
							class="w-16 shrink-0"
							:aria-label="__('How many')"
						/>
						<Select
							side="bottom"
							v-model="last_unit"
							size="sm"
							class="min-w-0 flex-1"
							:options="own === 'ago' ? AGO_UNIT_OPTIONS : LAST_UNITS"
							:aria-label="__('Unit')"
						/>
						<span v-if="own === 'ago'" class="shrink-0 text-sm text-ink-gray-6">{{
							__("ago")
						}}</span>
					</div>
					<Checkbox
						v-if="own === 'last' && can_to_date"
						v-model="to_date"
						size="sm"
						:label="__('To date')"
					/>
				</template>
				<label
					v-if="own === 'between' || own === 'after'"
					class="flex flex-col gap-1.5 text-xs text-ink-gray-5"
				>
					{{ own === "after" ? __("After") : __("From") }}
					<DatePicker v-model="from" size="sm" :format="date_format" data-date-from />
				</label>
				<label
					v-if="own === 'between' || own === 'before'"
					class="flex flex-col gap-1.5 text-xs text-ink-gray-5"
				>
					{{ own === "before" ? __("Before") : __("To") }}
					<DatePicker v-model="to" size="sm" :format="date_format" data-date-to />
				</label>
			</div>
			<div
				v-if="own"
				class="mt-auto flex items-center gap-2 border-t border-outline-gray-1 p-1.5"
				data-step-foot
			>
				<span
					class="min-w-0 flex-1 truncate px-1 text-sm text-ink-gray-5"
					aria-live="polite"
					:data-own-words="own_words || undefined"
					>{{ why_not || own_words }}</span
				>
				<Button size="sm" :label="__('Periods')" @click="back_to_periods" />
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
					side="bottom"
					:aria-label="__('How {0} is matched', [field.label])"
				/>
				<p v-if="is_set_op(text_op)" class="px-1 text-sm text-ink-gray-6">
					{{ empty_words(text_op) }}
				</p>
				<TextInput
					v-else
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
			<div
				class="flex h-7 shrink-0 items-center gap-3 overflow-hidden whitespace-nowrap border-t border-outline-gray-1 px-3 text-xs text-ink-gray-5"
				data-step-keys
			>
				<span><kbd class="font-sans">Enter</kbd> {{ __("Apply") }}</span>
				<span><kbd class="font-sans">Esc</kbd> {{ __("Close") }}</span>
			</div>
		</template>

		<!-- a number -->
		<template v-else>
			<div class="flex flex-col gap-2 p-2">
				<Select
					v-model="op"
					size="sm"
					:options="OPS"
					side="bottom"
					:aria-label="__('How {0} is matched', [field.label])"
				/>
				<p v-if="is_set_op(op)" class="px-1 text-sm text-ink-gray-6">
					{{ empty_words(op) }}
				</p>
				<p
					v-else-if="each_currency"
					class="px-1 text-sm text-ink-gray-6"
					data-each-currency
				>
					{{ __("In each currency: each row is compared in its own") }}
				</p>
				<div v-if="!is_set_op(op)" class="flex items-center gap-2">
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
				<p v-if="field.note" class="px-1 text-sm text-ink-gray-5" data-step-note>
					{{ field.note }}
				</p>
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
			<div
				class="flex h-7 shrink-0 items-center gap-3 overflow-hidden whitespace-nowrap border-t border-outline-gray-1 px-3 text-xs text-ink-gray-5"
				data-step-keys
			>
				<span><kbd class="font-sans">Enter</kbd> {{ __("Apply") }}</span>
				<span><kbd class="font-sans">Esc</kbd> {{ __("Close") }}</span>
			</div>
		</template>
	</div>
</template>
