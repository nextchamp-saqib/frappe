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
import TrendCell from "../chart/trend_cell.vue";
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
	// { key, direction: "asc" | "desc" }, or a list of them: a header click writes into the
	// grouping's order (U2)
	sort: { type: [Object, Array], default: null },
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
	// a Table's row of filters, {column's key: text} (list_table.vue)
	filters: { type: Object, default: null },
	// false: the caller draws the ‹ › of a result wider than its box (list_table.vue)
	own_buttons: { type: Boolean, default: true },
});
const emit = defineEmits(["sort", "open", "action", "sideways", "filter"]);
const table = ref(null);
defineExpose({ slide: (way) => table.value?.slide(way) });

// a cell may say more after its value: a value a year before, its period ("66 in Nov 2025")
const value_text = (r, c) =>
	c.format ? c.format(r[c.key], r) : cell_text(r[c.key], c, r, props.locale, props.formats);
const text = (r, c) => {
	const value = value_text(r, c);
	return value !== null && c.suffix_key && r[c.suffix_key]
		? `${value} ${r[c.suffix_key]}`
		: value;
};
// the period a year before reads quieter than its value, and a change its tone (31 B)
const drawn = computed(() => props.columns.filter((c) => c.suffix_key || c.good_direction));
// a Table's trend columns (chart/trend_cell.vue)
const trends = computed(() => props.columns.filter((c) => c.trend));
const by_key = computed(() => Object.fromEntries(props.columns.map((c) => [c.key, c])));
function tone(r, c) {
	const v = Number(r[c.key]);
	if (!c.good_direction || !v) return "";
	return (c.good_direction === "higher") === v > 0 ? "text-ink-green-7" : "text-ink-red-7";
}
// a number and a date are figures, never cut; a period's date neither, only its note; an ID or
// a code is read whole by its values (list_table.vue fits the columns, totals included)
// the row's number first, as a data table numbers its rows (quiet screens, rule 5)
const NUMBER = {
	key: "\u0000n",
	label: "",
	width: "2rem",
	align: "end",
	muted: true,
	sortable: false,
	format: (_, row) => String(row["\u0000n"]),
};
const numbered = computed(() =>
	props.state === "rows" ? props.rows.map((r, i) => ({ ...r, "\u0000n": i + 1 })) : []
);
const columns = computed(() => [
	NUMBER,
	...props.columns.map((c) => ({
		key: c.key,
		label: c.label,
		width: c.width,
		sortable: c.sortable,
		// drawn by its slot, a total too: a value's periods as a line
		chart: Boolean(c.trend),
		figure: is_numeric(c) || c.type === "date",
		keep: c.keep_key ? (row) => row[c.keep_key] : undefined,
		align: is_numeric(c) ? "end" : undefined,
		format: (_, row) => text(row, c),
		// an absent value is a muted dash (quiet screens, rule 4)
		blank: c.blank || "—",
	})),
]);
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
		grid
		:rows="numbered"
		:row_key="(r, i) => r[row_key] ?? i"
		:sort="sort"
		:sortable="sortable && state === 'rows'"
		:head_menu="
			head_menu && state === 'rows'
				? (c) => {
						const column = props.columns.find((f) => f.key === c.key);
						return column ? head_menu(column) : null;
				  }
				: null
		"
		:clickable="open_rows"
		:surface="surface"
		:foot_row="state === 'rows' ? foot_row : null"
		:cell_style="cell_style"
		:filters="state === 'rows' ? filters : null"
		data-result-list
		:data-state="state"
		@sort="(s) => emit('sort', s)"
		@open="(row, key) => emit('open', row, key)"
		@sideways="(s) => emit('sideways', s)"
		@filter="(key, text) => emit('filter', key, text)"
	>
		<template v-for="d in drawn" :key="d.key" #[`cell-${d.key}`]="{ row }">
			<span v-if="value_text(row, by_key[d.key]) === null" class="text-ink-gray-4">{{
				d.blank || "—"
			}}</span>
			<span v-else class="truncate"
				><span :class="tone(row, d)">{{ value_text(row, by_key[d.key]) }}</span
				><span
					v-if="d.suffix_key && row[d.suffix_key]"
					class="ml-1 text-sm text-ink-gray-5"
					>{{ row[d.suffix_key] }}</span
				></span
			>
		</template>
		<template v-for="t in trends" :key="t.key" #[`cell-${t.key}`]="{ row }">
			<TrendCell
				:values="row[t.key]"
				:points="t.trend.points"
				:text="(v) => t.trend.text(v, row)"
			/>
		</template>
		<template v-for="t in trends" :key="t.key" #[`foot-${t.key}`]="{ value }">
			<TrendCell
				v-if="value"
				:values="value"
				:points="t.trend.points"
				:text="(v) => t.trend.text(v, {})"
				strong
			/>
		</template>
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
