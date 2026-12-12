<script setup>
// The Table chart type: every column of the result in the result list (explore/result_view.vue),
// as a list card and the rows behind a point show theirs: one frame (the card it is drawn in,
// never a box of its own inside it), one way of sizing columns,
// one foot. A click on a header sorts; a total under each metric. Drawn in the charts' own
// container, so its title and its loading, error and empty states read like every other chart's.
// A card too small for its rows scrolls them, as a list card does. With `options.filter_row`, a
// row of filters under the head narrows the rows: what a reader types is theirs (`narrow`), held by
// chart.vue, which draws the table again from it.
import { computed, ref } from "vue";
import { ChartContainer } from "frappe-ui/charts";
import { translate as __ } from "@framework/ui/utils";

import ResultView from "../explore/result_view.vue";
import { shade_of, sort_rows } from "./chart_config.js";

const props = defineProps({
	config: { type: Object, required: true },
	title: { type: String, default: undefined },
	subtitle: { type: String, default: undefined },
	// the error is a permission one: the lock and the message only
	permission: { type: Boolean, default: false },
	loading: { type: Boolean, default: false },
	error: { type: String, default: null },
	// the spec's `order_by`: the rows come in it, and each ordered column's head shows its arrow
	// until a click
	order: { type: Array, default: null },
	// the page owns the order (Explore): a head's click is emitted as `sort` and the rows stay as
	// the result gives them, in `order`; no sort of the table's own (ticket 230)
	sorts_order: { type: Boolean, default: false },
	// what it sits on, for its sticky head, foot and first column: "card" (a dashboard's) or "base"
	surface: { type: String, default: "card" },
	// not in a card (Explore, a saved chart): the table is framed as every other result is, its
	// count under the frame, its rows as far in as theirs (critic 6 #35)
	framed: { type: Boolean, default: false },
	// {column's key: text}: what the reader typed in the filter row
	narrow: { type: Object, default: () => ({}) },
});
const emit = defineEmits(["row-click", "sort", "narrow"]);

const sort = ref({ by: null, order: "asc" });

// a metric cell drills into its own column's metric; a cell of a table read across, into its
// value across too (chart_config.js `pivot_config`)
function on_row(row, key) {
	const column = columns.value.find((c) => c.name === key);
	// a trend drills into its value over every period of the row
	if (column?.trend) return emit("row-click", { row, metric: column.metric });
	if (column?.kind !== "metric") return emit("row-click", { row, metric: undefined });
	if (!column.metric) return emit("row-click", { row, metric: column.name });
	const across = column.across ? { [column.across.name]: column.across.value } : {};
	emit("row-click", {
		row: { ...row, ...across, [column.metric]: row[column.name] },
		metric: column.metric,
	});
}

const table = computed(() => props.config.table);
const columns = computed(() => table.value.columns);
const rows = computed(() =>
	sort_rows(table.value.rows, sort.value.by, sort.value.order).map((row, i) => ({
		...row,
		__key: i,
	}))
);

// the result list's columns, each written by the chart's own format; a metric is a number (at
// the right, never cut), a period a date (read whole), a group a text
const KIND = { metric: "number", time: "date" };
const list_columns = computed(() =>
	columns.value.map((c) => ({
		key: c.name,
		label: c.label,
		type: KIND[c.kind] || "text",
		format: (value, row) => c.format(value, row),
		// a value's periods as a line (trend_cell.vue): a fixed width, no order of its own
		...(c.trend ? { trend: c.trend, width: "7.5rem", sortable: false } : {}),
	}))
);
// the Total row: each metric's total, a line a currency; the first column says what it is
const foot = computed(() => {
	if (!table.value.totals) return null;
	const row = {};
	columns.value.forEach((c, i) => {
		const lines = c.trend ? [] : total_lines(c);
		if (c.trend && table.value.totals?.[c.name]) row[c.name] = table.value.totals[c.name];
		else if (lines.length) row[c.name] = lines;
		else if (i === 0) row[c.name] = table.value.total_label || __("Total");
	});
	return row;
});

// a total, or an amount's one total per currency, a line each (chart_config.js)
function total_lines(column) {
	if (table.value.total_texts?.[column.name]) return table.value.total_texts[column.name];
	const total = table.value.totals?.[column.name];
	return total == null ? [] : [column.format(total)];
}

// a colour scale's tint: the cell's place between its column's least and most, as a share of the
// sequential ramp's deep stop, so the text stays readable on either theme. Centred on zero, the
// diverging ramp's ends: warm below zero, cool above, zero untinted.
function tint(item, column) {
	const share = shade_of(table.value.shade?.[column.key], item[column.key]);
	if (share == null) return undefined;
	if (table.value.shade[column.key].diverging) {
		if (!share) return undefined;
		const stop = share < 0 ? "--chart-diverging-9" : "--chart-diverging-1";
		const pct = Math.round(8 + Math.abs(share) * 40);
		return { backgroundColor: `color-mix(in srgb, var(${stop}) ${pct}%, transparent)` };
	}
	const pct = Math.round(8 + share * 40);
	return {
		backgroundColor: `color-mix(in srgb, var(--chart-sequential-3) ${pct}%, transparent)`,
	};
}

const filters = computed(() =>
	table.value.filters
		? Object.fromEntries(table.value.filters.map((k) => [k, props.narrow[k] ?? ""]))
		: null
);
// narrowed: how many rows of how many the table read
const narrowed = computed(
	() => table.value.read != null && table.value.read !== table.value.rows.length
);

// each order's column shows its arrow; a group's own order (`values`) is no direction: none
const saved = computed(() =>
	(props.order || [])
		.filter((o) => o?.by && !o.values && columns.value.some((c) => c.name === o.by))
		.map((o) => ({ by: o.by, order: o.order || "asc" }))
);
const sort_of = computed(() => (sort.value.by && !props.sorts_order ? sort.value : saved.value));
function sorted(s) {
	if (props.sorts_order) emit("sort", s);
	else sort.value = s;
}
</script>

<template>
	<ChartContainer
		:title="title"
		:subtitle="subtitle"
		:loading="loading"
		:error="error"
		:empty="!(table.read ?? table.rows.length)"
	>
		<template v-if="$slots['title-suffix']" #title-suffix
			><slot name="title-suffix"
		/></template>
		<template v-if="$slots.actions" #actions><slot name="actions" /></template>
		<template v-if="permission" #error="{ error: message }">
			<div class="flex flex-col items-center gap-1 text-center">
				<span class="lucide-lock size-4 text-ink-gray-4" />
				<span class="max-w-sm text-p-sm text-ink-gray-6">{{ message }}</span>
			</div>
		</template>
		<ResultView
			class="h-full"
			listed
			:framed="framed"
			:columns="list_columns"
			:rows="rows"
			:sort="sort_of"
			sortable
			clickable
			:foot_row="foot"
			:cell_style="tint"
			:filters="filters"
			:total="narrowed ? table.read : null"
			:surface="surface"
			data-result-table
			@sort="sorted"
			@open="on_row"
			@filter="(key, text) => emit('narrow', { ...narrow, [key]: text })"
		/>
	</ChartContainer>
</template>
