<script setup>
// The result as a table, on the island's table (list_table.vue). Text at the left, numbers at the
// right under a header at the right. Counts and amounts carry separators, an amount its own
// currency's sign. A long text is cut, whole on hover. No rows are said under
// its head; a load and a failure take the whole table's place. The table shares its width by list_fit.js's rule: an amount is never cut, its
// total neither; a text gives way first; it scrolls sideways only when that does not fit. A column that brings its
// own `format` (a Table chart's, chart_config.js) is written by it.
import { computed, ref } from "vue";
import { translate as __ } from "@framework/ui/utils";

import ListTable from "../list_table.vue";
import ResultState from "./result_state.vue";
import { cell_text, is_numeric } from "./result_format.js";

const props = defineProps({
	columns: { type: Array, required: true },
	rows: { type: Array, default: () => [] },
	// "rows" | "loading" | "empty" | "failed" | "refused"
	state: { type: String, default: "rows" },
	// the empty, failed or refused state's words and buttons (result_state.vue)
	message: { type: String, default: "" },
	detail: { type: String, default: "" },
	actions: { type: Array, default: null },
	// { key, direction: "asc" | "desc" }: a header click writes into the grouping's order (U2)
	sort: { type: Object, default: null },
	sortable: { type: Boolean, default: false },
	// (column) => the head's menu: frappe-ui Dropdown options, by the result's column
	head_menu: { type: Function, default: null },
	// a row opens its document
	open_rows: { type: Boolean, default: false },
	locale: { type: String, default: undefined },
	// the site's number formats: { number_format, currencies: { code: number_format } }
	formats: { type: Object, default: null },
	row_key: { type: String, default: "name" },
	// the surface it sits on: "base", or "card" (list_table.vue)
	surface: { type: String, default: "base" },
	// a row of totals under the rows, by column key: a text, or a line a currency (list_table.vue)
	foot_row: { type: Object, default: null },
	// (row, column) => a style for the cell: a colour scale's tint
	cell_style: { type: Function, default: null },
	// false: the caller draws the ‹ › of a result wider than its box (list_table.vue)
	own_buttons: { type: Boolean, default: true },
});
const emit = defineEmits(["sort", "open", "action", "sideways"]);
const table = ref(null);
defineExpose({ slide: (way) => table.value?.slide(way) });

const text = (r, c) =>
	c.format ? c.format(r[c.key], r) : cell_text(r[c.key], c, r, props.locale, props.formats);
// a number and a date are figures, never cut; a period's date neither, only its note; an ID or
// a code is read whole by its values (list_table.vue fits the columns, totals included)
const columns = computed(() =>
	props.columns.map((c) => ({
		key: c.key,
		label: c.label,
		width: c.width,
		figure: is_numeric(c) || c.type === "date",
		keep: c.keep_key ? (row) => row[c.keep_key] : undefined,
		align: is_numeric(c) ? "end" : undefined,
		format: (_, row) => text(row, c),
		blank: c.blank || __("empty"),
	}))
);
</script>

<template>
	<!-- a load and a failure take the place of the whole table, as a chart's card does (T4, T5):
	a head over no rows would say columns the result does not have yet -->
	<ResultState
		v-if="state === 'loading' || state === 'failed'"
		:kind="state"
		:message="message"
		:detail="detail"
		:actions="actions"
		data-result-list
		:data-state="state"
		@action="emit('action', $event)"
	/>
	<ListTable
		v-else
		ref="table"
		scroll
		:own_buttons="own_buttons"
		:columns="columns"
		:rows="state === 'rows' ? rows : []"
		:row_key="(r, i) => r[row_key] ?? i"
		:sort="sort"
		:sortable="sortable && state === 'rows'"
		:head_menu="
			head_menu && state === 'rows'
				? (c) => head_menu(props.columns.find((f) => f.key === c.key))
				: null
		"
		:clickable="open_rows"
		:surface="surface"
		:foot_row="state === 'rows' ? foot_row : null"
		:cell_style="cell_style"
		data-result-list
		:data-state="state"
		@sort="(s) => emit('sort', s)"
		@open="(row, key) => emit('open', row, key)"
		@sideways="(s) => emit('sideways', s)"
	>
		<template #after>
			<div v-if="state !== 'rows'" class="sticky left-0 max-w-full">
				<ResultState
					:kind="state"
					:message="message"
					:detail="detail"
					:actions="actions"
					@action="emit('action', $event)"
				/>
			</div>
		</template>
	</ListTable>
</template>
