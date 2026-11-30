<script setup>
// The Table chart type: every column of the result, sortable by a click on its header, with
// a total under each metric. Drawn in the charts' own container, so its title and its loading,
// error and empty states read like every other chart's.
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { Button } from "frappe-ui";
import { ChartContainer } from "frappe-ui/charts";
import { List, ListCell, ListHeader, ListHeaderCellSort, ListRow, ListRows } from "frappe-ui/list";
import { translate as __ } from "@framework/ui/utils";

import ScrollShades from "../builder_shell/scroll_shades.vue";
import { use_scroll_edges } from "../builder_shell/scroll_edges.js";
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
});
const emit = defineEmits(["row-click", "more"]);

const sort = ref({ by: null, order: "asc" });
const box = ref(null);
const edges = use_scroll_edges(box);

// the cell a click landed on: a metric cell drills into its own column's metric
let clicked_metric = null;
function on_cell(column) {
	clicked_metric = column.kind === "metric" ? column.name : null;
}
function on_row(item) {
	emit("row-click", { row: item, metric: clicked_metric || undefined });
	clicked_metric = null;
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
	const el = box.value;
	if (!props.fit_rows || !el || !frame.value) return;
	const row = el.querySelector("[data-table-row]");
	if (!row) return;
	const header = el.querySelector("[data-table-header]")?.offsetHeight || 0;
	const totals = el.querySelector("[data-table-totals]")?.offsetHeight || 0;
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
const tracks = computed(() =>
	columns.value.map((c) => {
		const values = table.value.rows.map((row) => c.format(row[c.name], row));
		values.push(...total_lines(c));
		const widest = Math.max(c.label.length + 2, ...values.map((v) => String(v).length));
		const ch = Math.min(widest + 1, c.kind === "metric" ? 24 : 32);
		// in rem, not ch: a ch is as wide as each row's own font, and the header, the rows and the
		// Total each have theirs, so columns sized in ch do not line up (a digit is about 0.55rem)
		const rem = (n) => `${(n * 0.55).toFixed(2)}rem`;
		return c.kind === "metric" ? rem(ch) : `minmax(${rem(Math.min(ch, 12))}, 1fr)`;
	})
);

// a total, or an amount's one total per currency, a line each (chart_config.js)
function total_lines(column) {
	if (table.value.total_texts?.[column.name]) return table.value.total_texts[column.name];
	const total = table.value.totals?.[column.name];
	return total == null ? [] : [column.format(total)];
}

// a colour scale's tint: the cell's place between its column's least and most, as a share of the
// sequential ramp's deep stop, so the text stays readable on either theme
function tint(column, item) {
	const share = shade_of(table.value.shade?.[column.name], item[column.name]);
	if (share == null) return undefined;
	const pct = Math.round(8 + share * 40);
	return {
		backgroundColor: `color-mix(in srgb, var(--chart-sequential-3) ${pct}%, transparent)`,
	};
}

function toggle(column) {
	if (sort.value.by !== column.name) {
		// a number reads biggest first, a name from A
		sort.value = { by: column.name, order: column.kind === "metric" ? "desc" : "asc" };
	} else {
		sort.value = { by: column.name, order: sort.value.order === "asc" ? "desc" : "asc" };
	}
}

function direction(column) {
	return sort.value.by === column.name ? sort.value.order : null;
}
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
			<div class="relative min-h-0 flex-1 overflow-hidden">
				<div ref="box" class="h-full overflow-auto" @scroll.passive="edges.update">
					<List :columns="tracks" divider="full" class="list-row-px-2 min-w-max">
						<ListHeader
							class="sticky top-0 z-10 bg-surface-elevation-2"
							data-table-header
						>
							<ListHeaderCellSort
								v-for="column in columns"
								:key="column.name"
								:align="column.align"
								:direction="direction(column)"
								@click="toggle(column)"
							>
								<span class="block truncate" :title="column.label">{{
									column.label
								}}</span>
							</ListHeaderCellSort>
						</ListHeader>
						<ListRows :items="rows" row-key="__key" v-slot="{ item }">
							<ListRow data-table-row @click="on_row(item)">
								<ListCell
									v-for="column in columns"
									:key="column.name"
									@click="on_cell(column)"
									:class="
										column.align === 'end' ? 'justify-end tabular-nums' : ''
									"
									:style="tint(column, item)"
									:data-shade="table.shade?.[column.name] ? '' : undefined"
								>
									<span
										class="truncate"
										:class="
											column.kind === 'metric'
												? 'text-ink-gray-8'
												: 'text-ink-gray-7'
										"
									>
										{{ column.format(item[column.name], item) }}
									</span>
								</ListCell>
							</ListRow>
						</ListRows>
						<ListRow
							v-if="table.totals"
							class="sticky bottom-0 bg-surface-elevation-2 font-medium"
							data-table-totals
						>
							<ListCell
								v-for="(column, i) in columns"
								:key="column.name"
								:class="column.align === 'end' ? 'justify-end tabular-nums' : ''"
							>
								<span
									v-if="total_lines(column).length"
									class="flex flex-col items-end text-ink-gray-8"
								>
									<span v-for="line in total_lines(column)" :key="line">{{
										line
									}}</span>
								</span>
								<span v-else-if="i === 0" class="truncate text-ink-gray-8">{{
									hidden
										? __("Total of all {0}", [sorted.length])
										: table.total_label || __("Total")
								}}</span>
							</ListCell>
						</ListRow>
					</List>
				</div>
				<ScrollShades
					:left="edges.left.value"
					:right="edges.right.value"
					surface="from-surface-elevation-2"
				/>
			</div>
			<div v-if="hidden" class="flex h-7 shrink-0 items-center" data-table-more>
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
