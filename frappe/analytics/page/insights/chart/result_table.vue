<script setup>
// The Table chart type: every column of the result on the island's table (list_table.vue),
// sortable by a click on its header, with a total under each metric. Drawn in the charts' own container, so its title and its loading,
// error and empty states read like every other chart's.
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { Button } from "frappe-ui";
import { ChartContainer } from "frappe-ui/charts";
import { translate as __ } from "@framework/ui/utils";

import ListTable from "../list_table.vue";
import { shade_of, sort_rows } from "./chart_config.js";

const props = defineProps({
	config: { type: Object, required: true },
	title: { type: String, default: undefined },
	subtitle: { type: String, default: undefined },
	// the error is a permission one: the lock and the message only
	permission: { type: Boolean, default: false },
	loading: { type: Boolean, default: false },
	error: { type: String, default: null },
	// a card of a fixed height: it shows the whole rows that fit and says how many more (`more`)
	fit_rows: { type: Boolean, default: false },
	// the spec's `order_by`: the rows come in it, and its column's head shows the arrow until a click
	order: { type: Array, default: null },
	// what it sits on, for its sticky head, foot and first column: "card" (a dashboard's) or "base"
	surface: { type: String, default: "card" },
});
const emit = defineEmits(["row-click", "more"]);

const sort = ref({ by: null, order: "asc" });
const list = ref(null);

// a metric cell drills into its own column's metric
function on_row(row, key) {
	const column = columns.value.find((c) => c.name === key);
	emit("row-click", { row, metric: column?.kind === "metric" ? column.name : undefined });
}

const table = computed(() => props.config.table);
const columns = computed(() => table.value.columns);
const sorted = computed(() =>
	sort_rows(table.value.rows, sort.value.by, sort.value.order).map((row, i) => ({
		...row,
		__key: i,
	}))
);

// how many whole rows the card holds: measured off the drawn header, a row and the Total
const fits = ref(Infinity);
const frame = ref(null);
const rows = computed(() => sorted.value.slice(0, fits.value));
const hidden = computed(() => sorted.value.length - rows.value.length);
const MORE_LINE = 28; // the "N more" line under the rows
function measure() {
	const el = list.value?.box;
	if (!props.fit_rows || !el || !frame.value) return;
	const row = el.querySelector("[data-slot=list-row][data-row]");
	if (!row) return;
	const header = el.querySelector("[data-slot=list-header]")?.offsetHeight || 0;
	const totals = el.querySelector("[data-list-foot]")?.offsetHeight || 0;
	// the frame holds the rows and the "N more" line: its height does not change with them
	const room = frame.value.clientHeight - header - totals;
	const all = sorted.value.length;
	const whole = Math.floor(room / row.offsetHeight);
	fits.value =
		whole >= all ? Infinity : Math.max(1, Math.floor((room - MORE_LINE) / row.offsetHeight));
}
let observer = null;
onMounted(() => {
	if (!props.fit_rows || !frame.value) return;
	observer = new ResizeObserver(() => measure());
	observer.observe(frame.value);
	nextTick(measure);
});
onBeforeUnmount(() => observer?.disconnect());
watch(sorted, () => {
	fits.value = Infinity;
	nextTick(measure);
});

// Each row is a grid of its own, so a column's width comes from its widest value here
// rather than from the browser; a name column takes the space left.
const table_columns = computed(() =>
	columns.value.map((c) => {
		const values = table.value.rows.map((row) => c.format(row[c.name], row));
		values.push(...total_lines(c));
		const widest = Math.max(c.label.length + 2, ...values.map((v) => String(v).length));
		const ch = Math.min(widest + 1, c.kind === "metric" ? 24 : 32);
		// in rem, not ch: a ch is as wide as each row's own font, and the header, the rows and the
		// Total each have theirs, so columns sized in ch do not line up (a digit is about 0.55rem)
		const rem = (n) => `${(n * 0.55).toFixed(2)}rem`;
		return {
			key: c.name,
			label: c.label,
			align: c.align,
			width: c.kind === "metric" ? rem(ch) : `minmax(${rem(Math.min(ch, 12))}, 1fr)`,
			format: (value, row) => c.format(value, row),
			first: c.kind === "metric" ? "desc" : "asc",
		};
	})
);
// the Total row: each metric's total, a line a currency; the first column says what it is
const foot = computed(() => {
	if (!table.value.totals) return null;
	const row = {};
	columns.value.forEach((c, i) => {
		const lines = total_lines(c);
		if (lines.length) row[c.name] = lines;
		else if (i === 0)
			row[c.name] = hidden.value
				? __("Total of all {0}", [sorted.value.length])
				: table.value.total_label || __("Total");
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
// sequential ramp's deep stop, so the text stays readable on either theme
function tint(item, column) {
	const share = shade_of(table.value.shade?.[column.key], item[column.key]);
	if (share == null) return undefined;
	const pct = Math.round(8 + share * 40);
	return {
		backgroundColor: `color-mix(in srgb, var(--chart-sequential-3) ${pct}%, transparent)`,
	};
}

// a group's own order (`values`) is no column's direction: no arrow
const saved = computed(() => {
	const o = props.order?.[0];
	if (!o || o.values || !columns.value.some((c) => c.name === o.by)) return null;
	return { key: o.by, direction: o.order || "asc" };
});
const sort_of = computed(() =>
	sort.value.by ? { key: sort.value.by, direction: sort.value.order } : saved.value
);
</script>

<template>
	<ChartContainer
		:title="title"
		:subtitle="subtitle"
		:loading="loading"
		:error="error"
		:empty="!table.rows.length"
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
		<!-- a narrow card scrolls sideways rather than squeezing columns out of sight -->
		<div ref="frame" class="flex h-full min-h-0 flex-col">
			<ListTable
				ref="list"
				class="min-h-0 flex-1"
				scroll
				:surface="surface"
				min_width="max-content"
				:columns="table_columns"
				:rows="rows"
				:row_key="(r) => r.__key"
				:sort="sort_of"
				sortable
				clickable
				:foot_row="foot"
				:cell_style="tint"
				@sort="(s) => (sort = { by: s.key, order: s.direction })"
				@open="on_row"
			/>
			<!-- px-1: the button's own padding puts its word on the column text's line -->
			<div v-if="hidden" class="flex h-7 shrink-0 items-center px-1" data-table-more>
				<Button
					variant="ghost"
					size="sm"
					:label="__('{0} more', [hidden])"
					@click="emit('more')"
				/>
			</div>
		</div>
	</ChartContainer>
</template>
