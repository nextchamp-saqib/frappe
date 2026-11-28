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

// the date range: a timespan on the date field the numbers read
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

// what is open: {kind: "pick", anchor} | {kind: "edit", anchor, index, field, date}
const open = ref(null);
// the step's sections tell when a picker closes: an empty step made for it then goes
const emit = defineEmits(["closed"]);
watch(open, (now, before) => before && !now && emit("closed"));
function edit(anchor, index, field, date = false) {
	if (props.readonly) return;
	open.value = { kind: "edit", anchor, index, field, date };
}
function picked(field) {
	const anchor = open.value?.anchor;
	const name = ex.take(field);
	const f = { ...field, fieldname: name };
	open.value = { kind: "edit", anchor, index: -1, field: f, date: is_date_field(f) };
}
// a rolling range the spec holds and no filter shows ("the last 12 months"), as a chart saved
// from a dashboard has; picking or clearing the date replaces it
const LAST = {
	day: (n) => (n === 1 ? __("Last 1 day") : __("Last {0} days", [n])),
	week: (n) => (n === 1 ? __("Last 1 week") : __("Last {0} weeks", [n])),
	month: (n) => (n === 1 ? __("Last 1 month") : __("Last {0} months", [n])),
};
const IN_MONTHS = { quarter: 3, year: 12 };
const kept_range = computed(() => {
	const r = step.value?.range;
	if (!r?.last) return null;
	if (IN_MONTHS[r.unit]) return LAST.month(r.last * IN_MONTHS[r.unit]);
	return LAST[r.unit]?.(r.last) || null;
});
function apply(condition) {
	const filters = [...step.value.filters];
	const { index } = open.value;
	if (open.value.date) step.value.range = null;
	if (index >= 0) filters[index] = condition;
	else filters.push(condition);
	step.value.filters = filters;
	open.value = null;
}
function remove(index) {
	if (open.value?.date) step.value.range = null;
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
			:name="
				date_index >= 0
					? value_words(step.filters[date_index])
					: kept_range || __('Any time')
			"
			:active="open?.kind === 'edit' && open.date && open.field.fieldname === date_field"
			data_row="date"
			@open="(el) => edit(el, date_index, field_of(date_field), true)"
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
		:lead="ex.date_field.value ? [ex.date_field.value] : []"
		@pick="picked"
		@close="open = null"
	/>
	<FilterMenu
		v-if="open?.kind === 'edit'"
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
