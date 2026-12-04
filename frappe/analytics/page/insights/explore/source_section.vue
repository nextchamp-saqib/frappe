<script setup>
// The panel's Source (grammar S1, I1, P1 to P4): the DocType the rows come from, one item. A click
// opens the step picker on the DocTypes: the rows of this one's tables first ("Items of Sales
// Invoice"), then the often explored, then every other by its module. A pick opens Explore on it;
// on a saved chart, the chart moves to it with what it can hold.
// With nothing chosen the item is empty with its placeholder, and the page holds the same picker
// (explore_screen.vue, T1).
import { computed, inject, ref } from "vue";
import { translate as __ } from "@framework/ui/utils";

import Item from "../builder_shell/item.vue";
import PickerPopover from "../builder_shell/picker_popover.vue";
import Section from "../builder_shell/section.vue";
import { source_level } from "../builder_shell/levels.js";
import { source_icon } from "../builder_shell/use_field_picker.js";

const ex = inject("explore");
const open = ref(null);

const first = computed(() => ex.steps.value[0]?.source || null);
const label = computed(() => {
	const s = first.value;
	if (!s) return "";
	if (s.parent_doctype) return __("{0} of {1}", [__(s.name), __(s.parent_doctype)]);
	return __(s.label || s.name);
});
const tables = computed(() =>
	first.value && !first.value.parent_doctype
		? (ex.related.value || []).filter((r) => r.kind === "child")
		: []
);
const root = computed(() =>
	open.value
		? source_level(ex.sources.value, {
				current: first.value?.name || null,
				tables: tables.value,
				failed: ex.sources_failed.value,
				retry: () => ex.load_sources().catch(() => null),
				datasets: true,
		  })
		: null
);
const current = computed(() => {
	const s = first.value;
	if (!s) return [];
	if (s.type === "Dataset") return [`Dataset:${s.name}`];
	return [s.parent_doctype ? `Table:${s.name}` : `DocType:${s.name}`];
});
function show(el) {
	open.value = { anchor: el, opener: el };
	ex.load_sources().catch(() => null);
}
function picked({ item }) {
	const s = item?.source;
	if (!s) return;
	const here = first.value;
	if (
		here?.type === s.type &&
		here?.name === s.name &&
		(here.parent_doctype || null) === (s.parent_doctype || null)
	)
		return;
	// a saved chart stays itself on another source; Explore opens the source picked
	if (ex.chart_ref.value) ex.change_source(s);
	else ex.go_to_source(s.type, s.name, s.parent_doctype || null);
}
</script>

<template>
	<Section :title="__('Source')" :can_add="false" :count="1" data-section-source>
		<Item
			:icon="first ? source_icon(first) : 'lucide-file-text'"
			:label="label"
			:placeholder="__('Pick what to explore')"
			:removable="false"
			:active="Boolean(open)"
			focus_key="source"
			data-row="source"
			@open="show"
		/>
	</Section>
	<PickerPopover
		v-if="open && root"
		:key="root.loading ? 'loading' : 'ready'"
		:anchor="open.anchor"
		:opener="open.opener"
		width="anchor"
		:root="root"
		:current="current"
		@pick="picked"
		@close="open = null"
	/>
</template>
