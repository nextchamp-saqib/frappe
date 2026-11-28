<script setup>
// Related records, from the picker's foot: the lists that point at this record, then what to
// bring from one (Count, the first or latest of its date, Sum of…, Average of…), each a menu
// further left. A pick is a field with the new column that makes it.
import { computed, ref, watch } from "vue";
import { translate as __ } from "@framework/ui/utils";

import ListMenu from "./list_menu.vue";
import SideMenu from "./side_menu.vue";
import { related_field, related_values } from "./use_field_picker.js";

const props = defineProps({
	anchor: { type: Object, default: null },
	rows: { type: Array, default: () => [] },
	via: { type: String, default: null },
	via_label: { type: String, default: null },
	accept: { type: Function, default: () => true },
});
const emit = defineEmits(["pick", "close"]);

const list = ref(null); // {row, anchor}
const values = ref(null); // related_values of list.row
const more = ref(null); // {kind: "sum" | "avg", anchor}

watch(list, async (l) => {
	values.value = null;
	more.value = null;
	if (!l) return;
	try {
		values.value = await related_values(l.row.entry, props.via, props.via_label);
	} catch {
		values.value = { rows: [], search: [], sums: [], averages: [], error: true };
	}
});

const as_field = (r) => related_field(r.make());
const fits = (r) => props.accept(as_field(r));
const value_rows = computed(() => {
	const v = values.value;
	if (!v) return [];
	const rows = v.rows.filter(fits).map((r) => ({ ...r, pick: true }));
	if (v.sums.some(fits))
		rows.push({ key: "sum", label: __("Sum of…"), icon: "lucide-sigma", into: true });
	if (v.averages.some(fits))
		rows.push({ key: "avg", label: __("Average of…"), icon: "lucide-sigma", into: true });
	return rows;
});
const search_rows = computed(() => (values.value?.search || []).filter(fits));
const more_rows = computed(() => {
	const v = values.value;
	if (!v || !more.value) return [];
	return (more.value.kind === "sum" ? v.sums : v.averages).filter(fits);
});

function pick_value(r) {
	if (r.make) emit("pick", as_field(r));
}
</script>

<template>
	<SideMenu :anchor="anchor" @close="emit('close')">
		<ListMenu
			:groups="[{ items: rows }]"
			:placeholder="__('Search')"
			:open_key="list?.row.key || null"
			@into="(row, el) => (list = { row, anchor: el })"
			@pick="(row, el) => (list = { row, anchor: el })"
		/>
	</SideMenu>
	<SideMenu v-if="list" :key="list.row.key" :anchor="list.anchor" @close="list = null">
		<ListMenu
			:groups="[{ items: value_rows }]"
			:search_only="search_rows"
			:loading="!values"
			:placeholder="__('Search {0} fields', [list.row.entry.doctype])"
			:open_key="more?.kind || null"
			@pick="pick_value"
			@into="(row, el) => (more = { kind: row.key, anchor: el })"
		/>
	</SideMenu>
	<SideMenu v-if="list && more" :key="more.kind" :anchor="more.anchor" @close="more = null">
		<ListMenu :groups="[{ items: more_rows }]" @pick="pick_value" />
	</SideMenu>
</template>
