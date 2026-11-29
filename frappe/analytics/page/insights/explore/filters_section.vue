<script setup>
// The panel's Filters: the date range first (the step's date field, "Any time" until one is
// picked), then each condition, a label over its value. + picks a field and opens its value.
import { computed, inject, ref, watch } from "vue";
import { useHost } from "@framework/ui/island";
import { translate as __ } from "@framework/ui/utils";

import FilterMenu from "../builder_shell/filter_menu.vue";
import PanelRow from "../builder_shell/panel_row.vue";
import PanelSection from "../builder_shell/panel_section.vue";
import Picker from "../builder_shell/picker.vue";
import { split_level } from "../builder_shell/use_field_picker.js";
import { condition_of_range, range_of_condition } from "./state.js";

const props = defineProps({
	// shown, not changed: a reader of a saved metric
	readonly: { type: Boolean, default: false },
});
const ex = inject("explore");
const host = useHost();

const step = computed(() => ex.step.value);
const date_field = computed(() => ex.date_field.value);
const is_date_field = (f) => f && (f.is_date || ["Date", "Datetime"].includes(f.fieldtype));
const field_of = (name) =>
	name === "docstatus"
		? { fieldname: "docstatus", label: __("Document Status"), fieldtype: "Int" }
		: ex.fields.value.find((f) => f.fieldname === name) || {
				fieldname: name,
				label: ex.label_of(ex.at.value, name),
				fieldtype: "Data",
		  };

// the period: the step's time range on the date field the numbers read. A chart saved before the
// period was its own holds it as a timespan or Between filter on that field, shown here too.
const date_index = computed(() =>
	(step.value?.filters || []).findIndex(
		(f) => f[0] === date_field.value && ["timespan", "between"].includes(f[1])
	)
);
const rows = computed(() =>
	(step.value?.filters || []).map((f, k) => ({ f, k })).filter(({ k }) => k !== date_index.value)
);

const PRESET = (v) =>
	String(v || "")
		.split(" ")
		.map((w) => w.charAt(0).toUpperCase() + w.slice(1))
		.join(" ");
const DOCSTATUS = { 0: __("Draft"), 1: __("Submitted"), 2: __("Cancelled") };
function value_words([field, op, value]) {
	if (op === "timespan") return __(PRESET(value));
	if (op === "between" && Array.isArray(value)) {
		const day = (v) => (host.format ? host.format(v, { fieldtype: "Date" }) : v);
		return `${day(value[0])} – ${day(value[1])}`;
	}
	if (field === "docstatus" && op === "=") return DOCSTATUS[value] ?? String(value);
	const f = field_of(field);
	if (f.fieldtype === "Check" && op === "=") return Number(value) ? __("Yes") : __("No");
	if (op === "is") return value === "set" ? __("Set") : __("Not Set");
	const v = Array.isArray(value) ? value.join(", ") : String(value ?? "");
	if (op === "=") return v;
	if (op === "like") return `${__("Like")} ${v.replace(/^%|%$/g, "")}`;
	return `${op} ${v}`;
}

// what is open: {kind: "pick", anchor} | {kind: "edit", anchor, index, field, date} |
// {kind: "period", anchor, field}
const open = ref(null);
// the step's sections tell when a picker closes: an empty step made for it then goes
const emit = defineEmits(["closed"]);
watch(open, (now, before) => before && !now && emit("closed"));
function edit(anchor, index, field, date = false) {
	if (props.readonly) return;
	open.value = { kind: "edit", anchor, index, field, date };
}
function edit_period(anchor) {
	if (props.readonly) return;
	open.value = { kind: "period", anchor, field: field_of(date_field.value) };
}
const period_condition = computed(() =>
	date_index.value >= 0
		? step.value.filters[date_index.value]
		: condition_of_range(step.value?.range, date_field.value)
);
function without_date_filter() {
	return step.value.filters.filter((_, k) => k !== date_index.value);
}
function apply_period(condition) {
	const range = range_of_condition(condition);
	if (range) {
		step.value.filters = without_date_filter();
		step.value.range = range;
		step.value.date_field = date_field.value;
	}
	open.value = null;
}
function remove_period() {
	step.value.filters = without_date_filter();
	step.value.range = null;
	open.value = null;
}
function picked(field) {
	const anchor = open.value?.anchor;
	const name = ex.take(field);
	const f = { ...field, fieldname: name };
	if (name === date_field.value) return edit_period(anchor);
	open.value = { kind: "edit", anchor, index: -1, field: f, date: is_date_field(f) };
}
// a span up to today with no preset of its own ("the last 12 months"), as a chart saved from a
// dashboard has
const LAST = {
	hour: (n) => (n === 1 ? __("Last 1 hour") : __("Last {0} hours", [n])),
	day: (n) => (n === 1 ? __("Last 1 day") : __("Last {0} days", [n])),
	week: (n) => (n === 1 ? __("Last 1 week") : __("Last {0} weeks", [n])),
	month: (n) => (n === 1 ? __("Last 1 month") : __("Last {0} months", [n])),
};
const IN_MONTHS = { quarter: 3, year: 12 };
const period_words = computed(() => {
	if (period_condition.value) return value_words(period_condition.value);
	const r = step.value?.range;
	if (!r?.last) return __("Any time");
	if (IN_MONTHS[r.unit]) return LAST.month(r.last * IN_MONTHS[r.unit]);
	return LAST[r.unit]?.(r.last) || __("Any time");
});
function apply(condition) {
	const filters = [...step.value.filters];
	const { index } = open.value;
	if (index >= 0) filters[index] = condition;
	else filters.push(condition);
	step.value.filters = filters;
	open.value = null;
}
function remove(index) {
	if (index >= 0) step.value.filters = step.value.filters.filter((_, k) => k !== index);
	open.value = null;
}
const levels = computed(() => split_level(ex.fields.value));
</script>

<template>
	<PanelSection
		:title="__('Filters')"
		:can_add="!readonly"
		:adding="open?.kind === 'pick'"
		data_section="filters"
		@add="(el) => (open = { kind: 'pick', anchor: el })"
	>
		<PanelRow
			v-if="date_field"
			:label="field_of(date_field).label"
			:name="period_words"
			:active="open?.kind === 'period'"
			data_row="date"
			@open="edit_period"
		/>
		<PanelRow
			v-for="{ f, k } in rows"
			:key="k"
			:label="field_of(f[0]).label"
			:name="value_words(f)"
			:removable="!readonly"
			:active="open?.kind === 'edit' && open.index === k"
			:data_row="`filter:${f[0]}`"
			@open="(el) => edit(el, k, field_of(f[0]), ['timespan', 'between'].includes(f[1]))"
			@remove="remove(k)"
		/>
	</PanelSection>
	<Picker
		v-if="open?.kind === 'pick'"
		:anchor="open.anchor"
		:own="levels.own"
		:deeper="levels.deeper"
		:related="ex.related.value"
		:self="step?.source.type === 'DocType' ? step.source.name : null"
		:accept="(f) => !f.each"
		:lead="ex.date_field.value ? [ex.date_field.value] : []"
		@pick="picked"
		@close="open = null"
	/>
	<FilterMenu
		v-if="open?.kind === 'period'"
		:anchor="open.anchor"
		:field="open.field"
		date
		period
		:condition="period_condition"
		@apply="apply_period"
		@remove="remove_period"
		@close="open = null"
	/>
	<FilterMenu
		v-else-if="open?.kind === 'edit'"
		:key="`${open.index}:${open.field.fieldname}`"
		:anchor="open.anchor"
		:field="open.field"
		:date="open.date"
		:condition="open.index >= 0 ? step.filters[open.index] : null"
		@apply="apply"
		@remove="remove(open.index)"
		@close="open = null"
	/>
</template>
