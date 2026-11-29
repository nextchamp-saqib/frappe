<script setup>
// The result as Desk's list: the framework's List with its sticky grey head, a sort on
// the head, a checkbox for records, a settings icon for Columns at the head's right end, and the
// foot with 20/100/500/2500, Load More and "20 of 1,163" at the right.
import { computed, onBeforeUnmount, onMounted, ref } from "vue";
import { Button } from "frappe-ui";
import { List, ListFooter } from "@framework/ui/experimental/List";
import { useHost } from "@framework/ui/island";
import { translate as __ } from "@framework/ui/utils";

import { format_period, time_grain } from "../chart/chart_config.js";
import { use_format } from "../chart/format.js";

const props = defineProps({
	// [{name, label, fieldtype, kind?, format?}]
	columns: { type: Array, default: () => [] },
	// objects keyed by column name, or arrays in column order (a grouped result)
	rows: { type: Array, default: () => [] },
	total: { type: Number, default: null },
	// the count stopped at `total`: at least that many rows, and more can be loaded
	total_capped: { type: Boolean, default: false },
	// {by, order}
	sort: { type: Object, default: null },
	loading: { type: Boolean, default: false },
	// rows are records: a checkbox each, and paging
	records: { type: Boolean, default: false },
	page_size: { type: Number, default: 20 },
	// show the settings icon for Columns; emits `columns` with it
	can_set_columns: { type: Boolean, default: false },
	doctype: { type: String, default: null },
});
const emit = defineEmits(["sort", "more", "page-size", "columns"]);
const host = useHost();
const format_value = use_format();

const NUMBERS = ["Int", "Float", "Currency", "Percent", "Duration"];
const right = (c) =>
	c.kind === "metric" || (NUMBERS.includes(c.fieldtype) && c.name !== "docstatus");
const DOCSTATUS = { 0: __("Draft"), 1: __("Submitted"), 2: __("Cancelled") };

// Each column as wide as its label and its first values, in characters. List sizes to its content,
// so when they do not fit beside the panel the widest are cut to a common width (a longer value
// is truncated) rather than the table scrolling sideways. The empty last column takes the room
// left and sits under the settings icon.
const SETTINGS = "__settings";
const root = ref(null);
const room = ref(0); // characters the columns may take
let observer = null;
onMounted(() => {
	const el = root.value;
	if (!el || typeof ResizeObserver === "undefined") return;
	const probe = document.createElement("span");
	probe.className = "text-base"; // the cells' font
	probe.style.cssText = "position:absolute;visibility:hidden;width:10ch";
	el.appendChild(probe);
	observer = new ResizeObserver(() => {
		const ch = probe.getBoundingClientRect().width / 10 || 8;
		// the checkbox and settings tracks, and the list's gutters and its scrollbar
		const fixed = (props.records ? 32 : 0) + (props.can_set_columns ? 32 : 0) + 64;
		room.value = Math.floor((el.clientWidth - fixed) / ch);
	});
	observer.observe(el);
});
onBeforeUnmount(() => observer?.disconnect());

function fit(widths, budget) {
	if (!budget || widths.reduce((a, b) => a + b, 0) <= budget) return widths;
	// the largest common cap that fits, never under 8 characters
	let cap = Math.max(...widths);
	while (cap > 8 && widths.reduce((a, w) => a + Math.min(w, cap), 0) > budget) cap--;
	return widths.map((w) => Math.min(w, cap));
}
const list_columns = computed(() => {
	const widest = props.columns.map((c) => {
		const sample = list_rows.value
			.slice(0, 50)
			.map((r) => String(shown(r[c.name], c) ?? "").length);
		return Math.max(String(c.label || "").length + 2, ...sample, 8);
	});
	const widths = fit(widest, room.value);
	return [
		...props.columns.map((c, k) => ({
			fieldname: c.name,
			label: c.label,
			align: right(c) ? "right" : "left",
			width: `${widths[k]}ch`,
		})),
		...(props.can_set_columns
			? [{ fieldname: SETTINGS, label: "", width: "minmax(2rem, 1fr)" }]
			: []),
	];
});
function shown(value, c, row) {
	if (c.name === "docstatus") return DOCSTATUS[value] ?? value;
	// a group's empty value reads as the chart's axis reads it
	if ((c.kind === "time" || c.kind === "group") && value == null) return __("Not Set");
	if (c.kind === "time" && value) return period(value, c);
	return format_value(value, c, row);
}
// a period of a grouped result reads as the chart's axis does: "Jan 2026", "24 Nov 2026"
const grains = computed(() => {
	const out = {};
	props.columns.forEach((c, k) => {
		if (c.kind !== "time") return;
		out[c.name] = time_grain(props.rows.map((r) => (Array.isArray(r) ? r[k] : r[c.name])));
	});
	return out;
});
function period(value, c) {
	return format_period(value, grains.value[c.name], { locale: host.locale });
}
const list_rows = computed(() =>
	props.rows.map((r, i) => {
		const out = { __key: String(i) };
		// an amount reads its currency from another column of its row (`currency_field`)
		const record = Array.isArray(r)
			? Object.fromEntries(props.columns.map((c, k) => [c.name, r[k]]))
			: r;
		props.columns.forEach((c) => {
			const raw = record[c.name];
			out[c.name] = shown(raw, c, record);
			// an added column (% change, a change) reads as a change: a fall in red, and a
			// dash where there is no period before to compare with
			if (c.show_as) {
				if (raw == null) out[c.name] = "—";
				else if (FALLS.has(c.show_as) && Number(raw) < 0)
					(out.__falls ||= []).push(c.name);
			}
		});
		if (props.records && !Array.isArray(r) && r.name) out.__key = String(r.name);
		return out;
	})
);

const sort_model = computed({
	get: () =>
		props.sort?.by ? [{ fieldname: props.sort.by, direction: props.sort.order || "asc" }] : [],
	set: (v) => {
		const s = v?.[0];
		if (s?.fieldname === SETTINGS) return;
		emit("sort", s ? { by: s.fieldname, order: s.direction } : null);
	},
});
// a negative change is a fall; a negative running total or share is not
const FALLS = new Set(["change", "percent_change"]);
const selection = defineModel("selection", { default: () => [] });
// a capped count reads as Desk's list reads it: the bound is one past what it promises, "1,000+"
const count = computed(() => {
	const n = props.total ?? props.rows.length;
	return props.total_capped ? n - 1 : n;
});
const number = (n) => Number(n).toLocaleString(host.locale || undefined);
</script>

<template>
	<div ref="root" class="relative flex min-h-0 flex-1 flex-col" data-result-table>
		<div class="flex min-h-0 flex-1 flex-col overflow-hidden rounded-5">
			<List
				v-model:selection="selection"
				v-model:sort="sort_model"
				:columns="list_columns"
				:rows="list_rows"
				row-key="__key"
				:loading="loading && !rows.length"
				:selectable="records"
				gutter="0.75rem"
				class="result-list"
			>
				<template #cell="{ row, column, value }">
					<div
						class="truncate text-base"
						:class="
							row.__falls?.includes(column.fieldname)
								? 'text-ink-red-7'
								: 'text-ink-gray-8'
						"
					>
						{{ value }}
					</div>
				</template>
			</List>
		</div>
		<Button
			v-if="can_set_columns"
			variant="ghost"
			size="sm"
			icon="lucide-settings"
			class="!absolute right-1.5 top-1.5 z-20 !text-ink-gray-5"
			:aria-label="__('Columns')"
			:tooltip="__('Columns')"
			data-table="columns"
			@click="emit('columns', $event.currentTarget)"
		/>
		<ListFooter
			v-if="records"
			class="!border-t-0 !pb-0"
			:row-count="rows.length"
			:total-count="count"
			:has-counts="total !== null"
			:total-capped="total_capped"
			:has-next-page="total === null ? undefined : total_capped || rows.length < total"
			:page-size="page_size"
			@load-more="emit('more')"
			@page-size="(n) => emit('page-size', n)"
		/>
		<div v-else class="flex shrink-0 justify-end pt-2 text-sm text-ink-gray-5">
			{{
				__("{0} of {1}", [number(rows.length), number(count) + (total_capped ? "+" : "")])
			}}
		</div>
	</div>
</template>

<style scoped>
.result-list :deep([data-slot="list-header"]) {
	background-color: var(--surface-gray-2, #f3f3f3);
	border-radius: 0.5rem;
}
</style>
