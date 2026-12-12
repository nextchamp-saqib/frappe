<script setup>
// The result under the chart: frappe-ui's List (ResultList) with each column written as the chart
// reads it (result_columns.js), and its foot: how many rows of how many, and Load More while a
// list of records has more. Explore, a saved chart that Explore cannot change, a list card, the
// rows behind a point and the Table chart (chart/result_table.vue) draw on it: one look, one foot.
import { computed, ref } from "vue";
import { Button } from "frappe-ui";
import { useHost } from "@framework/ui/island";
import { translate as __ } from "@framework/ui/utils";

import ResultList from "../builder_shell/result_list.vue";
import ScrollButtons from "../builder_shell/scroll_buttons.vue";
import { format_value } from "../chart/format.js";
import { list_columns, list_rows } from "./result_columns.js";

const props = defineProps({
	// the engine's columns and rows (objects for records, arrays for a grouped result)
	columns: { type: Array, default: () => [] },
	rows: { type: Array, default: () => [] },
	// "rows" | "loading" | "empty" | "failed"
	state: { type: String, default: "rows" },
	message: { type: String, default: "" },
	detail: { type: String, default: "" },
	actions: { type: Array, default: null },
	total: { type: Number, default: null },
	total_capped: { type: Boolean, default: false },
	// the step's sort, { by, order }, or its orders, a list of them (each head shows its arrow);
	// null: the list cannot be sorted from its head
	sort: { type: [Object, Array], default: null },
	sortable: { type: Boolean, default: false },
	// (column) => the head's menu (result_head.vue), by the engine's column
	head_menu: { type: Function, default: null },
	// the rows are records of this DocType: a row opens its form, and the list pages
	doctype: { type: String, default: null },
	more_loading: { type: Boolean, default: false },
	// the list pages though its rows open no form (a list on a step's rows, a card in Edit)
	pages: { type: Boolean, default: false },
	// the surface it sits on: "base", or "card" on a dashboard's card
	surface: { type: String, default: "base" },
	// the columns and rows are the list's own already ({key, label, type, format}): a Table chart
	// writes each cell by its own format (chart_config.js)
	listed: { type: Boolean, default: false },
	// a Table chart's totals and colour scale (result_list.vue)
	foot_row: { type: Object, default: null },
	cell_style: { type: Function, default: null },
	// a Table chart's row of filters, {column's key: text} (list_table.vue)
	filters: { type: Object, default: null },
	// false inside a frame of the caller's (a Table chart's card): the frame is the table's one
	framed: { type: Boolean, default: true },
	// a row is a button that emits `open` (row, the clicked column's key), as a Table's row drills in
	clickable: { type: Boolean, default: false },
	// the result's partial buckets (frappe.analytics.engine), said on the period's first and last row
	partial: { type: Object, default: null },
	// a Dataset's rows: "read from its query now, in 0.4 s", after the count
	read_from: { type: String, default: "" },
});
const emit = defineEmits(["sort", "more", "action", "open", "filter"]);
const host = useHost();
// a result wider than its box: its ‹ › sit in the foot, beside the count, over no head (#32)
const list = ref(null);
const sideways = ref({ left: false, right: false });

const columns = computed(() =>
	props.listed ? props.columns : list_columns(props.columns, { __, partial: props.partial })
);
const rows = computed(() =>
	props.listed
		? props.rows
		: list_rows(props.columns, props.rows, {
				locale: host.locale,
				day: (v, c) => format_value(v, c, host),
				partial: props.partial,
				__,
		  })
);
const sort = computed(() => {
	const list = []
		.concat(props.sort || [])
		.filter((s) => s?.by)
		.map((s) => ({ key: s.by, direction: s.order || "asc" }));
	return list.length > 1 ? list : list[0] || null;
});
function sorted({ key, direction }) {
	emit("sort", { by: key, order: direction });
}
function open(row, key) {
	if (props.clickable) return emit("open", row, key);
	if (!props.doctype || !row.name) return;
	host.navigate?.(
		`/desk/Form/${encodeURIComponent(props.doctype)}/${encodeURIComponent(row.name)}`
	);
}

// a capped count reads as Desk's list reads it: the bound is one past what it promises, "1,000+"
const count = computed(() => {
	const n = props.total ?? props.rows.length;
	return props.total_capped ? n - 1 : n;
});
const number = (n) => Number(n).toLocaleString(host.locale || undefined);
const has_more = computed(
	() =>
		(props.pages || Boolean(props.doctype)) &&
		props.total !== null &&
		(props.total_capped || props.rows.length < props.total)
);
</script>

<template>
	<div class="flex min-h-0 flex-1 flex-col" data-explore="table">
		<ResultList
			ref="list"
			class="flex-1"
			:own_buttons="false"
			:class="framed ? 'rounded-5 border border-outline-gray-1' : ''"
			:columns="columns"
			:rows="rows"
			:state="state"
			:message="message"
			:detail="detail"
			:actions="actions"
			:sort="sort"
			:sortable="sortable"
			:head_menu="head_menu"
			:open_rows="clickable || Boolean(doctype)"
			:locale="host.locale"
			:formats="host.number_formats"
			:surface="surface"
			:foot_row="foot_row"
			:cell_style="cell_style"
			:filters="filters"
			@sort="sorted"
			@open="open"
			@action="(k) => emit('action', k)"
			@sideways="(s) => (sideways = s)"
			@filter="(key, text) => emit('filter', key, text)"
		/>
		<div
			v-if="state === 'rows'"
			class="flex h-8 shrink-0 items-center justify-end gap-3 whitespace-nowrap pt-2 text-sm text-ink-gray-5"
			data-result-foot
		>
			<Button
				v-if="has_more"
				size="sm"
				:label="__('Load More')"
				:loading="more_loading"
				data-load-more
				@click="emit('more')"
			/>
			<span aria-live="polite"
				>{{
					__("{0} of {1}", [
						number(rows.length),
						number(count) + (total_capped ? "+" : ""),
					])
				}}<template v-if="read_from"> · {{ read_from }}</template></span
			>
			<ScrollButtons
				v-if="sideways.left || sideways.right"
				:left="sideways.left"
				:right="sideways.right"
				@slide="(way) => list?.slide(way)"
			/>
		</div>
	</div>
</template>
