<script setup>
// The panel's Group By: one row a field, a date with its period ("Month"). + picks a field from
// the capped picker (Links, search across levels, Related records at the foot). A click on a date
// row picks its period; on another row, another field. On a later step (Group By again) a number
// groups in ranges: the range editor opens, and a click on the row opens it again.
import { computed, inject, ref, watch } from "vue";
import { translate as __ } from "@framework/ui/utils";

import ListMenu from "../builder_shell/list_menu.vue";
import PanelRow from "../builder_shell/panel_row.vue";
import PanelSection from "../builder_shell/panel_section.vue";
import Picker from "../builder_shell/picker.vue";
import Ranges from "../builder_shell/ranges.vue";
import SideMenu from "../builder_shell/side_menu.vue";
import { field_icon, split_level } from "../builder_shell/use_field_picker.js";
import { INTERVALS, is_numeric, range_words, ranges_column } from "./state.js";

const ex = inject("explore");
const step = computed(() => ex.step.value);
const levels = computed(() => split_level(ex.fields.value));
// a date groups by a period even where its value alone does not (Created On)
const groupable = (f) => f.can_group !== false || is_date(f);
const is_date = (f) => f && (f.is_date || ["Date", "Datetime"].includes(f.fieldtype));
const field_of = (name) =>
	ex.fields.value.find((f) => f.fieldname === name) || {
		fieldname: name,
		label: ex.label_of(ex.at.value, name),
	};
const interval_label = (v) => __(INTERVALS.find((i) => i.value === v)?.label || "");

// -- ranges: a number of a result, grouped in ranges, is a new column (state.js ranges_column)
const DEFAULT_RANGES = [
	[1, 5],
	[6, 20],
	[21, ""],
];
const in_ranges = (f) =>
	step.value?.source.type === "Result" &&
	f &&
	!is_date(f) &&
	!f.calculated &&
	is_numeric(f.fieldtype);
const ranges_of = (name) =>
	step.value?.calculated.find((c) => c.fieldname === name && c.ui?.ranges);
// the ranges a field had, when it is picked again
const ranges_on = (of) => step.value?.calculated.find((c) => c.ui?.ranges && c.ui.of === of);
function set_ranges(of, label, ranges) {
	const c = ranges_column(of, label, ranges, __);
	step.value.calculated = [
		...step.value.calculated.filter((x) => x.fieldname !== c.fieldname),
		c,
	];
	return c.fieldname;
}
function row_value(g) {
	if (g.interval) return interval_label(g.interval);
	const c = ranges_of(g.field);
	// a range keeps the label it was saved with ("No orders"), else says its ends
	return c ? c.ui.ranges.map((r) => r[2] || range_words(r, __)).join(", ") : "";
}

// {kind: "add" | "replace" | "period", anchor, index}
const open = ref(null);
// the step's sections tell when a picker closes: an empty step made for it then goes
const emit = defineEmits(["closed"]);
watch(open, (now, before) => before && !now && emit("closed"));
function set_group(group) {
	step.value.group = group;
	if (!group.length) {
		step.value.sort = null;
		step.value.limit = null;
	} else {
		step.value.compare = null;
		// a sort on a column the result no longer has
		step.value.sort = null;
	}
}
function picked(field) {
	let name = ex.take(field);
	const f = ex.fields.value.find((x) => x.fieldname === name) || field;
	const ranged = in_ranges(f);
	// its own label: the result's column keeps "Count"
	if (ranged)
		name = set_ranges(
			name,
			__("{0} in ranges", [f.label]),
			ranges_on(name)?.ui.ranges || DEFAULT_RANGES
		);
	const g = { field: name };
	// one period at a time: a second date groups by its value
	if (is_date(f) && !step.value.group.some((x) => x.interval)) g.interval = "Monthly";
	const group = [...step.value.group];
	if (open.value.kind === "replace") group[open.value.index] = g;
	else group.push(g);
	set_group(group);
	const index = open.value.kind === "replace" ? open.value.index : group.length - 1;
	open.value = ranged ? { kind: "ranges", anchor: open.value.anchor, index } : null;
}
function remove(k) {
	const c = ranges_of(step.value.group[k]?.field);
	set_group(step.value.group.filter((_, i) => i !== k));
	// a range column goes with its group; its ranges come back when the field is picked again
	if (c && !step.value.group.some((g) => g.field === c.fieldname))
		step.value.calculated = step.value.calculated.filter((x) => x !== c);
}
function row_open(el, k, g) {
	if (ranges_of(g.field)) {
		open.value = { kind: "ranges", anchor: el, index: k };
		return;
	}
	open.value = g.interval
		? { kind: "period", anchor: el, index: k }
		: { kind: "replace", anchor: el, index: k };
}
// an hour only of a Datetime: a Date holds days
const holds_time = (name) =>
	field_of(name).fieldtype === "Datetime" || ["creation", "modified"].includes(name);
const period_rows = computed(() => [
	...INTERVALS.filter(
		(i) => !i.datetime || holds_time(step.value.group[open.value?.index]?.field)
	).map((i) => ({ key: i.value, label: __(i.label) })),
	{ key: "__field", label: __("Field"), into: true },
]);
const sub = ref(null);
function period(row, el) {
	if (row.key === "__field") {
		sub.value = el;
		return;
	}
	const group = [...step.value.group];
	group[open.value.index] = { ...group[open.value.index], interval: row.key };
	set_group(group);
	open.value = null;
}
</script>

<template>
	<PanelSection
		:title="__('Group By')"
		can_add
		:adding="open?.kind === 'add'"
		data_section="group_by"
		@add="(el) => (open = { kind: 'add', anchor: el })"
	>
		<template v-if="step?.group.length">
			<PanelRow
				v-for="(g, k) in step.group"
				:key="k"
				:name="field_of(g.field).label"
				:icon="ranges_of(g.field) ? 'lucide-hash' : field_icon(field_of(g.field))"
				:value="row_value(g)"
				removable
				:active="open?.index === k && open.kind !== 'add'"
				:data_row="`group:${g.field}`"
				@open="(el) => row_open(el, k, g)"
				@remove="remove(k)"
			/>
		</template>
	</PanelSection>
	<Picker
		v-if="open && (open.kind === 'add' || open.kind === 'replace')"
		:key="open.kind + open.index"
		:anchor="open.anchor"
		:own="levels.own"
		:deeper="levels.deeper"
		:related="ex.related.value"
		:self="step?.source.type === 'DocType' ? step.source.name : null"
		:accept="groupable"
		with_related
		:lead="ex.date_field.value ? [ex.date_field.value] : []"
		@pick="picked"
		@close="open = null"
	/>
	<Ranges
		v-if="open?.kind === 'ranges' && ranges_of(step.group[open.index]?.field)"
		:key="`ranges:${open.index}`"
		:anchor="open.anchor"
		:ranges="ranges_of(step.group[open.index].field).ui.ranges"
		:label="field_of(ranges_of(step.group[open.index].field).ui.of).label"
		@update="
			(r) => {
				const c = ranges_of(step.group[open.index].field);
				set_ranges(c.ui.of, c.label, r);
			}
		"
		@close="open = null"
	/>
	<template v-if="open?.kind === 'period'">
		<SideMenu :anchor="open.anchor" :width="220" @close="(open = null), (sub = null)">
			<ListMenu
				:groups="[{ items: period_rows }]"
				:searchable="false"
				:cut="10"
				:open_key="sub ? '__field' : step.group[open.index]?.interval"
				@pick="period"
				@into="period"
			/>
		</SideMenu>
		<Picker
			v-if="sub"
			:anchor="sub"
			:own="levels.own"
			:deeper="levels.deeper"
			:related="ex.related.value"
			:self="step?.source.type === 'DocType' ? step.source.name : null"
			:accept="groupable"
			with_related
			@pick="(f) => ((open = { ...open, kind: 'replace' }), (sub = null), picked(f))"
			@close="sub = null"
		/>
	</template>
</template>
