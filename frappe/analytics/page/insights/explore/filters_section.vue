<script setup>
// The panel's Filters (grammar S1 to S3, I1 to I4, A1 to A3, P1 to P6). The period comes first:
// the date the numbers read and its period ("Any time" until one is picked; choice 9 keeps it the
// first filter). Then each condition, one item each, joined to the one before by "and", or by
// "or" where the step can hold one: a condition's "Or…" applies it and opens the picker for the
// condition it may meet instead (S3). The section's + opens the step picker on the fields, a pick
// goes on to its condition; a click on an item opens it on its condition now, with Back to its
// field.
//
// Mounted by Explore and by the metric screen. It reads inject("explore"): { step, fields,
// label_of, at, take, date_field, related, sources? }, one step of one source.
import { is_docstatus, value_words } from "../field_words.js";
import { computed, inject, nextTick, onBeforeUnmount, ref, watch, watchEffect } from "vue";
import { Tooltip } from "frappe-ui";
import { useHost } from "@framework/ui/island";
import { translate as __ } from "@framework/ui/utils";

import Item from "../builder_shell/item.vue";
import JoinedRows from "../builder_shell/joined_rows.vue";
import PickerPopover from "../builder_shell/picker_popover.vue";
import Section from "../builder_shell/section.vue";
import {
	condition_kind,
	condition_summary,
	condition_value,
	filter_kind,
	filter_of,
	UNDER,
} from "../builder_shell/conditions.js";
import { condition_level, fields_level, nouns, raw_value } from "../builder_shell/levels.js";
import {
	from_words,
	period_key,
	period_words,
	range_of_period,
} from "../builder_shell/periods.js";
import { currency_noun, currency_twins } from "../builder_shell/field_groups.js";
import { field_icon } from "../builder_shell/use_field_picker.js";
import { field_state } from "../builder_shell/named_fields.js";
import { use_named_fields } from "../builder_shell/use_named_fields.js";
import { value_formats } from "../builder_shell/result_format.js";
import { holds_filter, keep_filters, range_of_condition } from "./state.js";
import { is_related_pick, related_group, related_pick } from "./related_pick.js";
import { back_words } from "./year_before.js";

const props = defineProps({
	// shown, not changed: a reader of a saved metric (I4)
	readonly: { type: Boolean, default: false },
	readonly_note: { type: String, default: "" },
	// the filters may be joined by "or": a chart's are, a Metric's are not yet
	joins: { type: Boolean, default: false },
	// the period offers a year before to compare with: a chart's does (31 B)
	compare: { type: Boolean, default: false },
});
const emit = defineEmits(["closed"]);
const ex = inject("explore");
const host = useHost();

const step = computed(() => ex.step.value);
const date_field = computed(() => ex.date_field.value);
// a site where an app says what its fiscal year is (ticket 92): only there the list offers it
const fiscal = computed(() => Boolean(ex.sources?.value?.fiscal_year));
const self_doctype = computed(() =>
	step.value?.source?.type === "DocType" ? step.value.source.name : null
);

// a saved filter's field the pickers do not list (one Desk keeps out of reports, one the reader
// may not read) is asked for by name: it is named, never called gone (critic 6 #6)
const named = use_named_fields(
	() => step.value?.source,
	() => (step.value?.filters || []).map((f) => f[0]),
	() => ex.fields.value
);
const state_of = (name) => field_state(name, ex.fields.value, named.value, { filter: true });
function field_of(name) {
	if (name === "docstatus")
		// matched as a list of its three words, so it carries a list's icon
		return { fieldname: "docstatus", label: __("Document Status"), fieldtype: "Select" };
	const field = state_of(name).field || null;
	// a child row's document's status ("Stock Entry › Document Status") is matched the same way
	return field && is_docstatus(field) ? { ...field, fieldtype: "Select" } : field;
}
// a field the reader may not filter by: marked in red with why, and removed or changed by the
// person (I3, T6; critic 7 #2)
const refused = (name) => name !== "docstatus" && Boolean(state_of(name).refused);
// an amount with a twin in the company's currency says which it is, as the picker did (N4)
const twins = computed(() =>
	currency_twins(ex.fields.value, currency_noun(step.value?.source?.name), __)
);
const label_of = (name) => {
	const twin = twins.value.get(name);
	if (twin && !/\(Company Currency\)$/.test(field_of(name)?.label || ""))
		return __("{0} ({1})", [twin.label, twin.hint]);
	return field_of(name)?.label || ex.label_of(ex.at.value, name);
};

// a chart saved before the period was its own holds it as a timespan or Between filter on the
// date field: read as the period, written back as a range when changed
const date_index = computed(() =>
	(step.value?.filters || []).findIndex(
		(f) => f[0] === date_field.value && ["timespan", "between"].includes(f[1])
	)
);
const period_range = computed(() => {
	if (date_index.value >= 0) return range_of_condition(step.value.filters[date_index.value]);
	return step.value?.range || null;
});
const has_period = computed(() => Boolean(period_range.value || date_index.value >= 0));
// the item names the period ("Last 12 months"); the day it starts from is on hover (quiet
// screens, rule 2): "Last 12 months, from 01-12-2025" cut the field's name to "Posting…"
const period_name = computed(() =>
	period_words(period_range.value, { day, __, locale: host.locale })
);
const period_dates = computed(() => {
	const said = from_words(period_name.value, period_range.value, ex.result?.value?.covers, {
		__,
		day,
	});
	return said === period_name.value ? "" : said;
});
const items = computed(() =>
	(step.value?.filters || []).map((f, k) => ({ f, k })).filter(({ k }) => k !== date_index.value)
);

// a whole number says no ".00" (I2: "more than 3,00,000"); a day as the site writes it
const { fmt, day } = value_formats(host);
function summary(f) {
	const field = field_of(f[0]);
	const kind = filter_kind(field || { fieldtype: "Data" }, f);
	const label = (v) => {
		// a document's status and a Check in words (field_words.js, critic 7 #9)
		return value_words(field || { fieldname: f[0] }, v, __) ?? __(String(v));
	};
	// an amount of several currencies is compared in each row's own (critic 5 A-2)
	const each_currency = (ex.in_each_currency?.value?.filters || []).includes(f[0]);
	return condition_summary(f, kind, { label, fmt, day, __, each_currency });
}
// a filter on a field the source no longer has is shown with its reason, never dropped (I3)
function broken(f) {
	if (refused(f[0])) return __("You cannot read this field");
	if (field_of(f[0]) || state_of(f[0]).waiting) return "";
	if (step.value?.source?.type === "Result") return __("No longer in the result");
	return __("Not a field of {0} any more", [__(step.value?.source?.name || "")]);
}
// one the reader may not read: the result's refusal offers to remove it (critic 8 #12)
// only Explore's screen lists them; a metric's page and a card's editor do not
watchEffect(() => {
	if (!ex.refused_parts) return;
	ex.refused_parts.filters = items.value.flatMap(({ f, k }) =>
		refused(f[0]) ? [{ label: label_of(f[0]), remove: () => remove(k) }] : []
	);
});
onBeforeUnmount(() => delete ex.refused_parts?.filters);

// -- the picker: {anchor, opener, index (-1 adds, "period"), current, depth, value, kind}. A value
// the step cannot hold (a period the list does not offer, "is set") is { other: its words }: the
// step says it and marks nothing, and only a pick changes it.
const open = ref(null);
watch(open, (now, before) => before && !now && emit("closed"));
// the values of this step the engine refused to add up over currencies, by key
const refused_values = computed(() => {
	const r = ex.refused?.value;
	if (!r?.metrics) return new Set();
	// a refusal of an earlier step names it; one of its own does not
	const here = r.step ? ex.result_name?.(ex.at.value) === r.step : true;
	return new Set(here ? r.metrics : []);
});
const root = computed(() => {
	if (!open.value) return null;
	const level = with_period(
		with_named(
			fields_level(ex, {
				mode: "filter",
				accept: (f) => !f.each,
				placeholder: __("Filter by…"),
				fiscal: fiscal.value,
			})
		)
	);
	// a value of related records, filtered as it is: its new column comes with it, no grouping
	// first (ticket 215)
	const related = open.value.index === -1 && related_group(ex, (f) => !f.each);
	if (related) level.groups.push(related);
	// the way to a second step (grammar S5): a value of the grouped result, filtered in the
	// step after it; only when adding, so a filter being changed stays this step's
	if (ex.offers_next?.value && open.value.index === -1 && !level.loading)
		level.groups.push({
			label: __("The result's values"),
			items: ex.labels.value.map((label, k) => {
				const field = { fieldname: ex.value_keys.value[k], label, fieldtype: "Float" };
				// a value refused for adding currencies has no number to compare yet: it says so,
				// and the values that are not refused are offered as ever (critic 6 r2 #1)
				const refused = refused_values.value.has(field.fieldname);
				return {
					key: `result:${field.fieldname}`,
					label,
					hint: __("of the result"),
					icon: "lucide-sigma",
					result: field,
					disabled: refused,
					title: refused ? __("Adds amounts in several currencies") : undefined,
					next: refused
						? undefined
						: () => condition_level(field, { fiscal: fiscal.value }),
				};
			}),
		});
	return level;
});
// the date the numbers read goes on to the whole list of periods: it sets the step's period. The
// filter being edited is matched as it was made (a "contains" on a Link stays words). An amount
// with a twin in another currency says in which each record is compared.
function with_period(level) {
	const d = date_field.value;
	const { kind, current } = open.value;
	const all = [...level.groups.flatMap((g) => g.items), ...(level.search_only || [])];
	for (const row of all) {
		if (!row.field) continue;
		// a level counts every row up to each period's end by its date: that date is not filtered,
		// the period is picked instead (30 C)
		const level = row.key !== d && ex.level_dates?.value?.[row.key];
		if (level) {
			Object.assign(row, {
				disabled: true,
				next: undefined,
				title: __(
					"{0} is read at each month's end, so its dates are not filtered: pick the period instead.",
					[level]
				),
			});
			continue;
		}
		if (row.key === d)
			row.next = () =>
				with_compare(condition_level(row.field, { fiscal: fiscal.value, period: true }));
		else if (kind && row.key === current[0])
			row.next = () =>
				condition_level(row.field, {
					fiscal: fiscal.value,
					kind,
					doctype: row.field.via ? null : self_doctype.value,
				});
		const unit = compared_in(row.field.fieldname);
		const next = row.next;
		// a condition of a step that holds "or" offers "Or…" (S3); the period holds with every one
		const or = props.joins && !props.readonly && row.key !== d;
		if ((unit || or) && next)
			row.next = () => {
				const step = next();
				return {
					...step,
					...(or && step.kind === "condition" ? { or: true } : {}),
					...(unit ? { field: { ...step.field, note: unit } } : {}),
				};
			};
	}
	return level;
}

// -- a year before (choice 31 B): the period's list ends with what the chart compares with, and
// the Filters show it as "A year before" under the period, removed by its ×: the period list's name. Over time only: a chart
// with no date by a grain has no periods to match. A period that is not a date range has nothing
// to compare.
const compares = computed(
	() => props.compare && Boolean(step.value?.group?.some((g) => g.interval))
);
const grain = computed(() => {
	const g = step.value?.group?.find((x) => x.interval)?.interval;
	return (
		{
			Hourly: "hour",
			Daily: "day",
			Weekly: "week",
			Monthly: "month",
			Quarterly: "quarter",
			Yearly: "year",
		}[g] || "month"
	);
});
const BACK_ROWS = {
	hour: ["Hours before, beside it…", "The change on hours before…", "How many hours before"],
	day: ["Days before, beside it…", "The change on days before…", "How many days before"],
	week: ["Weeks before, beside it…", "The change on weeks before…", "How many weeks before"],
	month: ["Months before, beside it…", "The change on months before…", "How many months before"],
	quarter: [
		"Quarters before, beside it…",
		"The change on quarters before…",
		"How many quarters before",
	],
	year: ["Years before, beside it…", "The change on years before…", "How many years before"],
};
const COMPARE_ROWS = computed(() => {
	const [beside, change] = BACK_ROWS[grain.value];
	return [
		{ key: "compare:none", mode: null, label: "Nothing", icon: "lucide-minus" },
		{
			key: "compare:beside",
			mode: "beside",
			label: "A year before, beside it",
			icon: "lucide-calendar-sync",
		},
		{
			key: "compare:change",
			mode: "change",
			label: "The change on a year before",
			icon: "lucide-percent",
		},
		{
			key: "compare:beside_back",
			mode: "beside",
			back: true,
			label: beside,
			icon: "lucide-history",
		},
		{
			key: "compare:change_back",
			mode: "change",
			back: true,
			label: change,
			icon: "lucide-percent",
		},
	];
});
function compare_group() {
	const why = !period_range.value
		? __("Pick a period first: Any time has nothing to compare")
		: "";
	return {
		label: __("Compare with"),
		items: COMPARE_ROWS.value.map((r) => ({
			key: r.key,
			label: __(r.label),
			icon: r.icon,
			...(r.back
				? {
						back: {
							of: { compare: r.mode },
							n: step.value?.year_back || null,
							title: __(BACK_ROWS[grain.value][2]),
							words: (n) => back_words(n, grain.value, __),
						},
				  }
				: { value: { compare: r.mode } }),
			disabled: Boolean(why) && Boolean(r.mode),
			title: r.mode ? why : "",
		})),
	};
}
const compare_now = computed(() =>
	step.value?.year_before
		? `compare:${step.value.year_before}${step.value.year_back ? "_back" : ""}`
		: "compare:none"
);
function with_compare(level) {
	if (!compares.value) return level;
	return {
		...level,
		field: {
			...level.field,
			periods: [...level.field.periods, compare_group()],
			also_current: compare_now.value,
		},
	};
}
// "A year before" opens the comparison alone, on what it is now
function edit_compare(el) {
	if (props.readonly) return;
	open.value = {
		anchor: el,
		opener: el,
		index: "compare",
		current: [compare_now.value],
		depth: 0,
		value: null,
	};
}
const compare_root = computed(() => ({
	kind: "condition",
	title: __("Compare with"),
	or: false,
	value: null,
	field: {
		label: __("Compare with"),
		fieldtype: "Date",
		kind: "date",
		periods: [{ ...compare_group(), label: "" }],
		also_current: compare_now.value,
	},
}));
function set_compare(mode, back = null) {
	step.value.year_before = mode || null;
	step.value.year_back = mode ? back || null : null;
}
// a period that is no date range any more compares with nothing: state.js `reconcile` takes it
// and the note says so

// a filter on a field the list does not offer (named_fields.js) opens on its condition too: its
// field is a row of the list's search, found as the item's own (A1)
function with_named(level) {
	const name = open.value?.index >= 0 ? open.value.current[0] : null;
	const { field, refused } = name ? state_of(name) : {};
	if (
		!field ||
		refused ||
		name === "docstatus" ||
		ex.fields.value.some((f) => f.fieldname === name)
	)
		return level;
	const row = {
		key: name,
		label: field.label,
		icon: field_icon(field),
		field,
		next: () => condition_level(field, { fiscal: fiscal.value }),
	};
	level.search_only = [...(level.search_only || []), row];
	return level;
}

function compared_in(name) {
	const twin = twins.value.get(name);
	if (!twin) return "";
	return __("Each {0} is compared in its {1}", [
		nouns(step.value?.source).one,
		twin.hint.toLowerCase(),
	]);
}

function add({ anchor, opener }) {
	if (props.readonly) return;
	open.value = { anchor, opener, index: -1, current: [], depth: 0, value: null };
}
function edit(el, index) {
	if (props.readonly) return;
	const f = step.value.filters[index];
	const field = field_of(f[0]);
	const kind = field ? filter_kind(field, f) : null;
	open.value = {
		anchor: el,
		opener: el,
		index,
		current: [f[0]],
		depth: field ? 1 : 0,
		value: field ? condition_value(f, kind) ?? { other: summary(f).text } : null,
		kind: field && kind !== condition_kind(field) ? kind : null,
		under: f[1] === UNDER,
	};
}
function edit_period(el) {
	if (props.readonly) return;
	open.value = {
		anchor: el,
		opener: el,
		index: "period",
		current: [date_field.value],
		depth: 1,
		value: period_key(period_range.value) ?? {
			other: period_words(period_range.value, { day, __, locale: host.locale }),
		},
	};
}

function picked({ value, item, path, or = false }) {
	const compare = value?.compare !== undefined ? value : item?.value;
	if (compare && compare.compare !== undefined)
		return set_compare(compare.compare, compare.back);
	if (path[0]?.result) {
		const f = path[0].result;
		const filter = filter_of(f.fieldname, condition_kind(f), value, raw_value(f));
		return filter && ex.filter_result(filter);
	}
	if (is_related_pick(path)) return filter_related(path, value);
	const row = [...path].reverse().find((p) => p.field);
	if (!row) return;
	const name = ex.take(row.field);
	const field = { ...row.field, fieldname: name };
	const at = typeof open.value?.index === "number" ? open.value.index : -1;
	// the period item sets the period; a condition added on the period's date is a filter beside
	// it, both kept ("Last 3 months" and "after 31-03-2026"), never the period replaced without a
	// word (ticket 166's finding 3)
	// "At least … ago" is no period: it is a filter on the date, beside the period (ticket 215)
	if (name === date_field.value && open.value.index === "period" && !value?.ago)
		return set_period(range_of_period(value));
	const kind =
		open.value.kind && name === open.value.current[0]
			? open.value.kind
			: condition_kind(field);
	// a group of a tree holds what is under it, and a filter made so keeps it when edited
	const tree = field.tree || (open.value.under && name === open.value.current[0]);
	const filter = filter_of(name, kind, value, raw_value(field), { tree });
	// an Apply with nothing picked leaves a filter the step could not show as it was
	if (!filter && open.value.value?.other && kind !== "date") return;
	if (!filter) return at >= 0 && remove(at);
	const filters = [...step.value.filters];
	const joins = Array.from({ length: filters.length }, (_, i) =>
		i && step.value.joins?.[i] === "or" ? "or" : "and"
	);
	// the condition a filter's "Or…" asked for: right after it, joined by "or" (S3)
	const after = open.value.or_after;
	// a filter the step holds already, and with it, is not added twice (ticket 220, E4)
	if (at < 0 && after === undefined && holds_filter(filters, joins, filter)) return;
	let placed = at;
	if (at >= 0) filters[at] = filter;
	else if (after !== undefined && after < filters.length) {
		placed = after + 1;
		filters.splice(placed, 0, filter);
		joins.splice(placed, 0, "or");
	} else {
		placed = filters.length;
		filters.push(filter);
		joins.push("and");
	}
	Object.assign(step.value, props.joins ? { filters, joins } : { filters });
	if (or) open_or(placed, name);
}
// a related value picked: its column is made, and the picker opens again on its condition
function filter_related(path, value) {
	const field = related_pick(path, value, step.value.calculated);
	if (!field) return;
	const name = ex.take(field);
	const { anchor, opener } = open.value;
	nextTick(() => {
		open.value = { anchor, opener, index: -1, current: [name], depth: 1, value: null };
	});
}
// "Or…": the filter is applied, and the picker opens again under it for what it may meet instead
const section_el = ref(null);
function open_or(index, name) {
	// the nth item of its field, as two filters may name one field
	const nth = step.value.filters.slice(0, index).filter((f) => f[0] === name).length;
	nextTick(() => {
		const el = section_el.value?.$el?.querySelectorAll(
			`[data-focus-key="filter:${ex.at.value}:${name}"]`
		)[nth];
		if (!el) return;
		open.value = {
			anchor: el,
			opener: el,
			index: -1,
			current: [],
			depth: 0,
			value: null,
			or_after: index,
		};
	});
}
function set_period(range) {
	if (date_index.value >= 0) remove(date_index.value);
	step.value.range = range || null;
	if (range) step.value.date_field = date_field.value;
}
// a filter's join goes with it (keep_filters)
function remove(index) {
	Object.assign(
		step.value,
		keep_filters(step.value.filters, step.value.joins, (f, k) => (k === index ? null : f))
	);
}
// a saved "or" turns back to "and"; "or" is made by a condition's "Or…" (S3)
function toggle_join(k) {
	if (props.readonly || !props.joins || step.value.joins?.[k] !== "or") return;
	const filters = [...step.value.filters];
	const joins = Array.from({ length: filters.length }, (_, i) =>
		i && step.value.joins?.[i] === "or" ? "or" : "and"
	);
	// a period kept as a filter (a chart saved before the period was its own) is not drawn
	// between the rows: it goes last, joined by "and", so no "or" reaches it
	const d = date_index.value;
	if (d >= 0 && d < filters.length - 1) {
		filters.push(...filters.splice(d, 1));
		joins.splice(d, 1);
		joins.push("and");
		if (k > d) k--;
	}
	joins[k] = joins[k] === "or" ? "and" : "or";
	joins[0] = "and";
	Object.assign(step.value, { filters, joins });
}
// the joins stay where they are: a moved filter joins its new neighbours as the panel shows
function move(index, delta) {
	const filters = [...step.value.filters];
	const to = index + delta;
	if (to < 0 || to >= filters.length || to === date_index.value) return;
	[filters[index], filters[to]] = [filters[to], filters[index]];
	step.value.filters = filters;
}

const empty_words = computed(() => __("All {0}", [nouns(step.value?.source).many]));
// a head of the result's table asks to filter by its column (choice 18 C): the same step as +
// opens, on that field's condition, or on "The result's values" for a value, under the head
function filter_by(el, key) {
	if (props.readonly) return;
	if (key === "period") {
		edit_period(el);
		if (open.value) open.value.width = 272;
		return;
	}
	const value = ex.value_keys.value.includes(key);
	// a group in ranges or steps is filtered by the number it groups
	const ranges = step.value.calculated.find((c) => c.fieldname === key && c.ui?.ranges);
	open.value = {
		anchor: el,
		opener: el,
		index: -1,
		current: [value ? `result:${key}` : ranges ? ranges.ui.of : key],
		depth: 1,
		value: null,
		// a head is as wide as its column: the picker keeps its own width
		width: 272,
	};
}
const ask = inject("panel_ask", null);
watch(
	() => ask?.value,
	(q) => {
		if (q?.kind !== "filter" || q.step !== ex.at.value) return;
		ask.value = null;
		filter_by(q.anchor, q.key);
	}
);
defineExpose({ add_filter: (el) => add({ anchor: el, opener: el }), edit, filter_by });
</script>

<template>
	<Section
		ref="section_el"
		:title="__('Filters')"
		:add_label="__('Add a filter')"
		:adding="open?.index === -1"
		:count="(date_field ? 1 : 0) + items.length"
		:empty="empty_words"
		:readonly="readonly"
		:readonly_note="readonly_note"
		data-section-filters
		@add="add"
	>
		<Item
			v-if="date_field"
			:icon="'lucide-calendar'"
			:label="label_of(date_field)"
			:value="has_period ? period_name : __('Any time')"
			:about="period_dates"
			:removable="false"
			:readonly="readonly"
			:active="open?.index === 'period'"
			:focus_key="`filter:period:${ex.at.value}`"
			data-row="date"
			@open="edit_period"
		/>
		<Item
			v-if="date_field && compares && step.year_before"
			icon="lucide-calendar-sync"
			:label="back_words(step.year_back, grain, __)"
			:value="step.year_before === 'beside' ? __('beside it') : __('the change')"
			:readonly="readonly"
			:active="open?.index === 'compare'"
			:focus_key="`filter:compare:${ex.at.value}`"
			data-row="year_before"
			@open="edit_compare"
			@remove="set_compare(null)"
		/>
		<!-- the period holds with every filter: "and", never turned to "or" (grammar F2, S6); said
		after "Any time" too, as the item is drawn as every filter is (critic 4 F-21) -->
		<div v-if="date_field && items.length" class="-my-1 flex py-1" data-join-row>
			<Tooltip :text="__('The period holds with every filter')">
				<span class="h-5 px-1.5 text-xs leading-5 text-ink-gray-6" data-join="and">{{
					__("and")
				}}</span>
			</Tooltip>
		</div>
		<JoinedRows
			:rows="items"
			:joins="items.map(({ k }) => (joins ? step.joins?.[k] : 'and'))"
			:row_key="({ k }) => k"
			:readonly="readonly || !joins"
			@toggle="(i) => toggle_join(items[i].k)"
		>
			<template #row="{ row: { f, k } }">
				<Item
					:icon="field_of(f[0]) ? field_icon(field_of(f[0])) : 'lucide-circle-alert'"
					:label="label_of(f[0])"
					:value="summary(f)"
					:broken="broken(f)"
					:readonly="readonly"
					:active="open?.index === k"
					:focus_key="`filter:${ex.at.value}:${f[0]}`"
					:data-row="`filter:${f[0]}`"
					@open="(el) => edit(el, k)"
					@remove="remove(k)"
					@move="(d) => move(k, d)"
				/>
			</template>
		</JoinedRows>
	</Section>
	<PickerPopover
		v-if="open && root"
		:key="ex.fields.value.length ? 'ready' : 'loading'"
		:anchor="open.anchor"
		:opener="open.opener"
		:width="open.width || 'anchor'"
		:root="open.index === 'compare' ? compare_root : root"
		:current="open.current"
		:value="open.value"
		:open_depth="open.depth"
		@pick="picked"
		@close="open = null"
	/>
</template>
