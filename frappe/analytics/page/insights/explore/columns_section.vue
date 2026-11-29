<script setup>
// The panel's Columns, while the step is a list of rows (grammar S1 to S3, I1, A1): one item a
// column of the table, in its order. + adds a field; a click on a column opens the picker on it,
// and a pick puts the new field in its place; × takes it out; Alt+↑ and Alt+↓ move it.
import { computed, inject, ref } from "vue";
import { translate as __ } from "@framework/ui/utils";

import Item from "../builder_shell/item.vue";
import PickerPopover from "../builder_shell/picker_popover.vue";
import Section from "../builder_shell/section.vue";
import { fields_level } from "../builder_shell/levels.js";
import { field_icon } from "../builder_shell/use_field_picker.js";

const props = defineProps({
	placement: { type: String, default: "beside" },
});
const ex = inject("explore");
const step = computed(() => ex.step.value);
// what the table shows: the step's own choice, else the source's default columns
const columns = computed(
	() => step.value?.columns || (ex.shown_rows.value?.columns || []).map((c) => c.name)
);
const field_of = (name) => ex.fields.value.find((f) => f.fieldname === name) || null;
const label_of = (name) => {
	if (name === "name") return __("ID");
	if (name === "parent") return __(step.value?.source.parent_doctype || "Parent");
	return field_of(name)?.label || ex.label_of(ex.at.value, name);
};

const open = ref(null); // {anchor, opener, index, current}
const root = computed(() =>
	open.value
		? fields_level(ex, {
				mode: "pick",
				accept: (f) => !f.each,
				placeholder: __("Add a column…"),
		  })
		: null
);
function set(cols) {
	step.value.columns = cols;
}
function picked({ path }) {
	const row = [...path].reverse().find((p) => p.field);
	if (!row) return;
	const name = ex.take(row.field);
	const k = open.value.index;
	// a field already shown moves to where it was picked
	const cols = columns.value
		.map((c, i) => (i === k ? name : c))
		.filter((c, i) => c !== name || i === k);
	if (k < 0) cols.push(name);
	set(cols);
}
function move(k, delta) {
	const cols = [...columns.value];
	const to = k + delta;
	if (to < 0 || to >= cols.length) return;
	[cols[k], cols[to]] = [cols[to], cols[k]];
	set(cols);
}
</script>

<template>
	<Section
		:title="__('Columns')"
		:add_label="__('Add a column')"
		:adding="open?.index === -1"
		:count="columns.length"
		:empty="__('The ID only')"
		data-section-columns
		@add="({ anchor, opener }) => (open = { anchor, opener, index: -1, current: [] })"
	>
		<Item
			v-for="(c, k) in columns"
			:key="c"
			:icon="field_of(c) ? field_icon(field_of(c)) : 'lucide-type'"
			:label="label_of(c)"
			:removable="columns.length > 1"
			:active="open?.index === k"
			:focus_key="`column:${c}`"
			:data-row="`column:${c}`"
			@open="(el) => (open = { anchor: el, opener: el, index: k, current: [c] })"
			@remove="set(columns.filter((x) => x !== c))"
			@move="(d) => move(k, d)"
		/>
	</Section>
	<PickerPopover
		v-if="open && root"
		:key="ex.fields.value.length ? 'ready' : 'loading'"
		:anchor="open.anchor"
		:opener="open.opener"
		:placement="placement"
		:width="placement === 'below' ? 'anchor' : 288"
		:root="root"
		:current="open.current"
		@pick="picked"
		@close="open = null"
	/>
</template>
