<script setup>
// frappe.analytics.chart: draws an analytics query result. It draws and does nothing else:
// the caller fetches, and hears clicks through `onPointClick`. The mapping from the result
// to the chart is chart_config.js, which the Flow chat shares.
import { computed, watch } from "vue";
import { Button } from "frappe-ui";
import { BarChart, ChartCard, DonutChart, LineChart, NumberCard } from "frappe-ui/charts";
import { useHost } from "@framework/ui/island";
import { translate as __ } from "@framework/ui/utils";

import { chart_config, point_for_event } from "./chart_config.js";
import ChartNote from "./chart_note.vue";
import ResultTable from "./result_table.vue";
import "./dark_ramp.css";

const props = defineProps({
	chart_type: { type: String, default: "Bar" },
	columns: { type: Array, default: () => [] },
	rows: { type: Array, default: () => [] },
	// the result's partial buckets (frappe.analytics.engine), when it has them
	partial: { type: Object, default: null },
	// what the reader's User Permissions limit the numbers to (the result's `limited_by`): said
	limited_by: { type: Array, default: null },
	// the result's totals, the spec run without its groups, for a Table's total row
	totals: { type: Object, default: null },
	// the spec's `order_by`, which a Table's head shows
	order: { type: Array, default: null },
	// what the chart sits on: a table's sticky parts take its colour
	surface: { type: String, default: "card" },
	// the last day of the result's range, for `options.axis_to_range_end`
	range_end: { type: String, default: null },
	options: { type: Object, default: () => ({}) },
	title: { type: String, default: "" },
	// small text under the title, such as the range the numbers cover
	subtitle: { type: String, default: "" },
	// what a result with no rows says in place of frappe-ui's "No data to show"
	empty_text: { type: String, default: "" },
	loading: { type: Boolean, default: false },
	error: { type: [String, Object], default: null },
	// false for a host that draws its own card around the chart
	card: { type: Boolean, default: true },
	onPointClick: { type: Function, default: null },
	// a failed load the caller can run again: the error shows a Retry under it
	onRetry: { type: Function, default: null },
	// smaller than its least height, to leave room for a line its host puts under it
	fit: { type: Boolean, default: false },
	// a Table on a card of a fixed height: whole rows, and "N more" calls this
	onMore: { type: Function, default: null },
});

const host = useHost();

const env = {
	locale: host.locale,
	currency: host.currency,
	__,
	// as desk prints a field of the column's type
	format: host.format
		? (value, column, currency) => host.format(value, desk_df(column), { currency })
		: undefined,
	format_compact: host.format_axis_number
		? (value, column, currency) =>
				own_grouping(value, currency) ??
				host.format_axis_number(value, desk_df(column), { currency })
		: undefined,
};

// Desk shortens every axis number by the site's country ("₹ 4 Cr"); an amount whose currency is
// written in other groups ($ 53,272,972.64 on an Indian site) is shortened in its own ("$53.3M")
const INDIAN = /#,##,###/;
function own_grouping(value, currency) {
	const own = host.number_formats?.currencies?.[currency];
	const site = host.number_formats?.number_format;
	if (!own || !site || INDIAN.test(own) === INDIAN.test(site)) return null;
	try {
		return new Intl.NumberFormat(INDIAN.test(own) ? "en-IN" : "en-US", {
			notation: "compact",
			style: "currency",
			currency,
			maximumFractionDigits: 1,
		}).format(value);
	} catch {
		return null;
	}
}

function desk_df(column) {
	const kind = column?.format || column?.fieldtype;
	const fieldtype = { Currency: "Currency", Percent: "Percent", Int: "Int" }[kind] || "Float";
	return {
		fieldtype,
		options: fieldtype === "Currency" ? "currency" : undefined,
		precision: column?.precision ?? (fieldtype === "Float" ? 2 : undefined),
	};
}

const parsed = computed(() => {
	try {
		return {
			config: chart_config(props.chart_type, props.columns, props.rows, props.options, {
				...env,
				partial: props.partial,
				limited_by: props.limited_by || undefined,
				totals: props.totals || undefined,
				range_end: props.range_end || undefined,
			}),
		};
	} catch (e) {
		return { error: e.message };
	}
});

const config = computed(() => parsed.value.config);
// what was drawn, for a page that shows the rows too: a chart that could not be drawn is a table,
// with the notes that say why
const emit = defineEmits(["drawn"]);
watch(
	() => [config.value?.type || null, (config.value?.notes || []).join("\n")],
	([type]) => emit("drawn", { type, notes: config.value?.notes || [] }),
	{ immediate: true }
);

const error_message = computed(() => {
	const error = props.error || parsed.value.error || config.value?.refused;
	if (!error) return null;
	if (typeof error === "string") return error;
	return error.message || String(error);
});

// a user who may not read the source: the lock and the message, no "could not render"
const is_permission = computed(() => {
	const error = props.error;
	if (error && typeof error === "object" && (error.permission || error.is_permission))
		return true;
	return /^You cannot read |do not have access|not permitted|insufficient permission|PermissionError/i.test(
		error_message.value || ""
	);
});

// a caller's hint, such as "fill in the source", is not a failure: no red heading either
const is_hint = computed(
	() =>
		!!(props.error && typeof props.error === "object" && props.error.hint) ||
		(!props.error && Boolean(config.value?.refused))
);

const subtitle_text = computed(() => props.subtitle || undefined);

const COMPONENTS = {
	number: NumberCard,
	line: LineChart,
	bar: BarChart,
	row: BarChart,
	donut: DonutChart,
};
const component = computed(() => COMPONENTS[config.value?.type] || BarChart);

const shared = computed(() => ({
	title: props.title || undefined,
	subtitle: subtitle_text.value,
	loading: props.loading,
	error: error_message.value,
}));

const chart_props = computed(() => {
	const c = config.value;
	if (!c) return { ...shared.value, data: [], x: "", y: "" };
	if (c.type === "number") {
		// NumberCard needs a title; an empty reading shows as a dash
		return {
			...c.component_props,
			...shared.value,
			subtitle: undefined,
			title: props.title || "",
			value: c.empty ? "–" : c.component_props.value,
			card: false,
		};
	}
	return { ...c.component_props, ...shared.value };
});

const fills_height = computed(() => !["number"].includes(config.value?.type));
// what the chart cannot draw as set, said under it (grammar H1, N3); not over a failure
const notes = computed(() =>
	props.loading || error_message.value ? [] : config.value?.notes || []
);
const show_legend = computed(() => props.options?.show_legend !== false);

function on_select(event) {
	if (!props.onPointClick || !config.value) return;
	const point = point_for_event(config.value, event);
	if (point) props.onPointClick(point);
}

function on_number_click() {
	if (props.loading || error_message.value || config.value?.empty) return;
	on_select({});
}
</script>

<template>
	<div class="flex h-full min-h-0 flex-col gap-1.5" data-chart>
		<ChartCard
			:card="card"
			class="analytics-chart analytics-ramp min-h-0 flex-1"
			:class="{
				'no-legend': !show_legend,
				'min-h-[240px]': fills_height && config?.type !== 'table' && !fit,
				'cursor-pointer': onPointClick && config?.type === 'number',
				'neutral-delta': config?.neutral_delta,
			}"
		>
			<ResultTable
				v-if="config?.type === 'table'"
				:config="config"
				:permission="is_permission || is_hint"
				v-bind="shared"
				:fit_rows="Boolean(onMore)"
				:order="order"
				:surface="surface"
				@row-click="on_select"
				@more="onMore?.()"
			>
				<template v-if="$slots.title_suffix" #title-suffix
					><slot name="title_suffix"
				/></template>
				<template v-if="$slots.actions" #actions><slot name="actions" /></template>
			</ResultTable>
			<component
				:is="component"
				v-else
				v-bind="chart_props"
				@select="on_select"
				@click="config?.type === 'number' ? on_number_click() : null"
			>
				<!-- the caller's suffix on every type; on a Number, then the period it reads (else
				the range it sums), beside what it is -->
				<template
					v-if="
						$slots.title_suffix ||
						(config?.type === 'number' &&
							(config.component_props.subtitle || subtitle))
					"
					#title-suffix
				>
					<slot name="title_suffix" />
					<span
						v-if="
							config?.type === 'number' &&
							(config.component_props.subtitle || subtitle)
						"
						class="text-ink-gray-4"
						>{{ config.component_props.subtitle || subtitle }}</span
					>
				</template>
				<template v-if="$slots.actions" #actions><slot name="actions" /></template>
				<template v-if="empty_text && config?.type !== 'number'" #empty>
					<span class="max-w-sm text-p-sm text-ink-gray-5">{{ empty_text }}</span>
				</template>
				<template v-if="onRetry && !is_permission && !is_hint" #error="{ error }">
					<div class="flex flex-col items-center gap-2 text-center" data-chart-failed>
						<span class="max-w-sm text-p-sm text-ink-gray-6">{{ error }}</span>
						<Button size="sm" :label="__('Retry')" @click.stop="onRetry()" />
					</div>
				</template>
				<template v-else-if="is_permission || is_hint" #error="{ error }">
					<div class="flex flex-col items-center gap-1 text-center">
						<span v-if="is_permission" class="lucide-lock size-4 text-ink-gray-4" />
						<span class="max-w-sm text-p-sm text-ink-gray-6">{{ error }}</span>
					</div>
				</template>
			</component>
		</ChartCard>
		<ChartNote v-for="note in notes" :key="note" :note="note" />
	</div>
</template>

<style>
.analytics-chart.no-legend [data-slot="chart-legend"] {
	display: none;
}
/* echarts lays labels out by a canvas measure, which has no letter-spacing; desk's body sets
   some, and a plot that inherits it clips the start of long axis labels */
.analytics-chart svg {
	letter-spacing: normal;
}
.analytics-chart > * {
	height: 100%;
}
/* a metric that does not say which way is good: its change is not good or bad news. frappe-ui's
   NumberCard has only negativeIsBetter, so the tone is overridden here */
.analytics-chart.neutral-delta .text-ink-green-7,
.analytics-chart.neutral-delta .text-ink-red-7 {
	color: var(--ink-gray-6);
}
</style>
