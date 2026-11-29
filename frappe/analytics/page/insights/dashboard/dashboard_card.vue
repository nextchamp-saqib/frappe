<script setup>
// One card of a dashboard: a chart, a number, a table as Desk's list, or a text block.
// The reader's ⋯ has Open in Explore, View rows and Download; a click on a bar or a point opens the
// rows behind it. In Edit a click selects the card; the selected card's title is typed on it, its
// grip moves it and its right edge resizes it. A card changed in the panel draws from the panel.
import { computed, onBeforeUnmount, ref, watch } from "vue";
import { Button, Dropdown, LoadingIndicator, TextInput, Textarea, Tooltip, call } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import AnalyticsChart from "../chart/chart.vue";
import { format_period } from "../chart/chart_config.js";
import ResultTable from "../builder_shell/result_table.vue";
import {
	card_title,
	error_text,
	is_permission_error,
	spec_as_run,
	time_range_of,
} from "./use_dashboard.js";

const props = defineProps({
	item: { type: Object, required: true },
	dashboard: { type: String, required: true },
	// the dashboard filter values this card takes, `{fieldname: value}`
	values: { type: Object, default: () => ({}) },
	// the labels of the filters with a value this card does not take (their `applies_to`)
	left_out: { type: Array, default: () => [] },
	// `{fieldname: label}` of the dashboard's filters
	filter_labels: { type: Object, default: () => ({}) },
	timespan: { type: String, default: null },
	refresh_key: { type: Number, default: 0 },
	editing: { type: Boolean, default: false },
	selected: { type: Boolean, default: false },
	// the card's panel state when it was opened in Edit: {ex, changed}
	editor: { type: Object, default: null },
});
const emit = defineEmits([
	"select",
	"title",
	"text",
	"remove",
	"drill",
	"explore",
	"resize",
	"grip",
]);

const data = ref(null);
const error = ref(null);
const loading = ref(false);
let request = 0;

const is_chart = computed(() => props.item.item_type === "Chart");
const ex = computed(() => props.editor?.ex || null);
// a card changed in the panel shows the panel's rows, or its spec run with the dashboard's filters
const rows_mode = computed(() => ex.value && ex.value.current_mode.value === "rows");
const live_spec = computed(() => (ex.value && !rows_mode.value ? ex.value.spec.value : null));

const chart_type = computed(() => {
	if (ex.value) return rows_mode.value ? "Table" : ex.value.chart_type.value;
	return data.value?.chart?.chart_type || props.item.chart_doc?.chart_type || "Bar";
});
const options = computed(() => {
	if (ex.value) {
		const { title, description, explore, ...rest } = ex.value.chart_options.value;
		return rest;
	}
	const { explore, ...rest } = data.value?.chart?.options || props.item.chart_doc?.options || {};
	return rest;
});
const title = computed(() => card_title(props.item));

const request_key = computed(() =>
	JSON.stringify([
		props.item.chart,
		live_spec.value,
		props.values,
		props.timespan,
		props.refresh_key,
		props.editing,
	])
);

async function load() {
	if (!is_chart.value) return;
	if (ex.value) {
		if (rows_mode.value || !live_spec.value) {
			data.value = null;
			error.value = null;
			return;
		}
	} else if (!props.item.chart) return;
	if (props.item.locked && !ex.value) {
		error.value = { message: props.item.locked, permission: true };
		return;
	}
	const id = ++request;
	loading.value = true;
	error.value = null;
	try {
		const answer = ex.value ? await run_live() : await run_saved();
		if (id !== request) return;
		if (answer.locked) {
			data.value = null;
			error.value = { message: answer.locked, permission: true };
			return;
		}
		if (answer.result?.not_permitted?.length) {
			data.value = null;
			const names = answer.result.not_permitted.map((n) => n.value).join(", ");
			error.value = {
				message: __("You cannot see the numbers of {0}", [names]),
				permission: true,
			};
			return;
		}
		data.value = answer;
	} catch (e) {
		if (id !== request) return;
		data.value = null;
		error.value = { message: error_text(e), permission: is_permission_error(e) };
	} finally {
		if (id === request) loading.value = false;
	}
}

async function run_saved() {
	const answer = await call("frappe.analytics.api.get_chart_data", {
		chart: props.item.chart,
		filters: props.values,
		// no pick: each chart reads its own period
		time_range: time_range_of(props.timespan) || undefined,
		// the saved dashboard's own rule for which filter reaches which chart; in Edit the draft's
		// rule is already in `values`
		dashboard: props.editing ? undefined : props.dashboard,
	});
	const skipped = answer.result?.skipped_filters || [];
	const spec = spec_as_run(answer.chart.spec, answer.run, skipped);
	return { ...answer, spec: as_covered(spec, answer.result?.covers) };
}

async function run_live() {
	const run = {
		filters: Object.entries(props.values).map(([k, v]) => [k, "=", v]),
		time_range: time_range_of(props.timespan),
	};
	const result = await call("frappe.analytics.api.query", {
		spec: live_spec.value,
		filters: run.filters,
		time_range: run.time_range || undefined,
		compare_to_date: chart_type.value === "Number" ? 1 : 0,
	});
	const spec = spec_as_run(live_spec.value, run, result.skipped_filters || []);
	return { result, spec: as_covered(spec, result.covers) };
}

// the rows behind a number read the buckets it was read in: a Number on the dashboard's quarter
// reads the quarter, not its own months (frappe.analytics.engine.number_for_period)
function as_covered(spec, covers) {
	if (!covers || !spec.time || (spec.time.interval || null) === covers.interval) return spec;
	const time = { ...spec.time };
	if (covers.interval) time.interval = covers.interval;
	else delete time.interval;
	return { ...spec, time };
}

watch(request_key, load, { immediate: true });
onBeforeUnmount(() => request++);

// -- what the card draws

const result = computed(() => {
	if (rows_mode.value) {
		const r = ex.value.shown_rows.value;
		return r
			? { columns: r.columns, rows: r.rows, total: r.total, total_capped: r.total_capped }
			: null;
	}
	if (ex.value && data.value?.result) {
		// the panel's headings: "Customer › Territory", a period by its date field
		const shown = ex.value.shown_result.value?.columns || [];
		const columns = data.value.result.columns.map((c, k) =>
			shown[k]?.name === c.name ? { ...c, label: shown[k].label } : c
		);
		return { ...data.value.result, columns };
	}
	return data.value?.result || null;
});
// the dashboard's filters that did not reach this chart: left out by the dashboard, or a field
// the chart's source does not have. The card says so, or its numbers read as filtered.
const not_applied = computed(() => {
	const skipped = (data.value?.result?.skipped_filters || [])
		.map((s) => s.filter?.[0])
		.filter((f) => f in props.values || (f === "(date)" && props.timespan))
		.map((f) => (f === "(date)" ? __("Date") : props.filter_labels[f] || f));
	return [...new Set([...props.left_out, ...skipped])];
});
// the days the card's numbers cover, as every card says them
const covers_text = computed(() => {
	const r = data.value?.result;
	if (!r || rows_mode.value) return "";
	if (!r.covers) return __("Any time");
	const day = (v) => (v ? format_period(v, "day") : "…");
	const { from, to } = r.covers;
	return from === to ? day(from) : `${day(from)} – ${day(to)}`;
});
const not_applied_text = computed(() =>
	not_applied.value.length ? __("Not filtered by {0}", [not_applied.value.join(", ")]) : ""
);
const is_table = computed(() => chart_type.value === "Table");
const is_number = computed(() => chart_type.value === "Number");

const height_class = computed(() => {
	if (!is_chart.value) return "";
	if (is_number.value) return "h-[84px]";
	if (is_table.value) return "h-[380px]";
	return "h-[280px]";
});

// -- the reader's ⋯

function on_point_click(point) {
	if (props.editing || !data.value?.spec) return;
	emit("drill", { spec: data.value.spec, point, columns: data.value.result?.columns || [] });
}

function download() {
	const r = result.value;
	if (!r) return;
	const cell = (v) => {
		const s = v === null || v === undefined ? "" : String(v);
		return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
	};
	const lines = [r.columns.map((c) => cell(c.label || c.name)).join(",")];
	for (const row of r.rows) {
		lines.push(
			r.columns.map((c, k) => cell(Array.isArray(row) ? row[k] : row[c.name])).join(",")
		);
	}
	const blob = new Blob([lines.join("\n")], { type: "text/csv" });
	const a = document.createElement("a");
	a.href = URL.createObjectURL(blob);
	a.download = `${title.value || "chart"}.csv`;
	a.click();
	setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}

const menu = computed(() => [
	{
		// as the card shows it: with the dashboard's filters and dates
		label: __("Open in Explore"),
		icon: "lucide-compass",
		onClick: () => emit("explore", data.value?.spec || null),
	},
	{
		label: __("View rows"),
		icon: "lucide-list",
		onClick: () => on_point_click(null),
		disabled: !data.value?.spec,
	},
	{ label: __("Download"), icon: "lucide-download", onClick: download, disabled: !result.value },
]);

// -- Edit: selected, the title, move and resize

function on_click(event) {
	if (!props.editing) return;
	event.stopPropagation();
	emit("select");
}
</script>

<template>
	<div
		class="group relative flex h-full min-w-0 flex-col rounded-5 border bg-surface-base"
		:class="[
			selected
				? 'border-outline-gray-4 ring-1 ring-outline-gray-4'
				: 'border-outline-gray-2',
			editing ? 'cursor-pointer' : '',
			is_chart && !is_number ? 'p-4' : 'px-4 py-3',
		]"
		:data-card="item.chart || item._key"
		@click="on_click"
	>
		<template v-if="is_chart">
			<div
				v-if="!is_number || editing"
				class="flex h-7 min-w-0 items-center gap-1"
				data-card-head
			>
				<span
					v-if="editing"
					class="lucide-grip-vertical size-4 shrink-0 cursor-grab text-ink-gray-4"
					:title="__('Drag to move')"
					data-grip
					@pointerdown="emit('grip')"
				/>
				<TextInput
					v-if="selected"
					class="title-input min-w-0 flex-1"
					variant="ghost"
					:model-value="title"
					:placeholder="__('Title')"
					data-card-title
					@update:model-value="(v) => emit('title', v)"
					@click.stop
				/>
				<span
					v-else-if="!is_number"
					class="min-w-0 flex-1 truncate text-base font-semibold text-ink-gray-8"
					>{{ title }}</span
				>
				<span v-else class="flex-1" />
				<span
					v-if="covers_text && !is_number && !selected"
					class="shrink-0 text-sm text-ink-gray-5"
					data-card-period
					>{{ covers_text }}</span
				>
				<Tooltip v-if="not_applied_text && !is_number" :text="not_applied_text">
					<span
						class="lucide-filter-x size-3.5 shrink-0 text-ink-gray-5"
						:aria-label="not_applied_text"
						data-card-not-filtered
					/>
				</Tooltip>
				<LoadingIndicator v-if="loading && result" class="size-3.5 text-ink-gray-4" />
				<Button
					v-if="selected"
					variant="ghost"
					size="sm"
					icon="lucide-x"
					:tooltip="__('Remove from dashboard')"
					:aria-label="__('Remove from dashboard')"
					data-card-remove
					@click.stop="emit('remove')"
				/>
				<Dropdown v-if="!editing" :options="menu" align="end">
					<template #trigger>
						<Button
							variant="ghost"
							size="sm"
							icon="lucide-more-horizontal"
							:aria-label="__('Chart menu')"
							data-card-menu
						/>
					</template>
				</Dropdown>
			</div>
			<div class="relative min-h-0" :class="[height_class, is_table ? 'flex flex-col' : '']">
				<ResultTable
					v-if="is_table && !error"
					:columns="result?.columns || []"
					:rows="result?.rows || []"
					:total="result ? result.total ?? result.rows.length : null"
					:total_capped="!!result?.total_capped"
					:loading="loading || (rows_mode && ex.loading.value)"
				/>
				<AnalyticsChart
					v-else
					:chart_type="chart_type"
					:columns="result?.columns || []"
					:rows="result?.rows || []"
					:partial="result?.partial || null"
					:options="is_number ? { ...options, sparkline: false } : options"
					:title="is_number && !selected ? title : ''"
					:subtitle="is_number ? covers_text : ''"
					:card="false"
					:loading="(loading || ex?.loading.value) && !result && !error"
					:error="
						error ||
						(ex && !live_spec && !rows_mode
							? { hint: true, message: __('Pick a value') }
							: null)
					"
					:on-point-click="editing ? null : on_point_click"
					:on-retry="error && !error.permission ? load : null"
				/>
				<Tooltip v-if="not_applied_text && is_number" :text="not_applied_text">
					<span
						class="lucide-filter-x !absolute right-8 top-0.5 size-3.5 text-ink-gray-5"
						:aria-label="not_applied_text"
						data-card-not-filtered
					/>
				</Tooltip>
				<Dropdown
					v-if="is_number && !editing"
					:options="menu"
					align="end"
					class="!absolute -top-1 right-0"
				>
					<template #trigger>
						<Button
							variant="ghost"
							size="sm"
							icon="lucide-more-horizontal"
							:aria-label="__('Chart menu')"
							class="opacity-0 focus-visible:opacity-100 group-hover:opacity-100 data-[state=open]:opacity-100"
							data-card-menu
						/>
					</template>
				</Dropdown>
			</div>
		</template>

		<div v-else-if="selected" class="flex items-start gap-1">
			<Textarea
				class="flex-1"
				:model-value="item.text"
				:rows="3"
				:placeholder="__('Text')"
				@update:model-value="(text) => emit('text', text)"
				@click.stop
			/>
			<Button
				variant="ghost"
				size="sm"
				icon="lucide-x"
				:tooltip="__('Remove from dashboard')"
				:aria-label="__('Remove from dashboard')"
				@click.stop="emit('remove')"
			/>
		</div>
		<p v-else class="whitespace-pre-line text-p-base text-ink-gray-7" data-card-text>
			{{ item.text }}
		</p>

		<!-- the right edge: drag to Quarter, Third, Half or Full -->
		<div
			v-if="selected"
			class="absolute -right-2 top-1/2 z-10 flex h-6 w-3 -translate-y-1/2 cursor-ew-resize items-center justify-center rounded-2 border border-outline-gray-3 bg-surface-base"
			:title="__('Drag to resize')"
			data-card-resize
			@pointerdown.stop.prevent="emit('resize', $event)"
		>
			<span class="h-3 w-px bg-ink-gray-4" />
		</div>
	</div>
</template>

<style scoped>
.title-input :deep(input) {
	font-weight: 600;
	padding-left: 0.25rem;
}
</style>
