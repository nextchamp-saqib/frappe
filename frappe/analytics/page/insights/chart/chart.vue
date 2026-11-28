<script setup>
// frappe.analytics.chart: draws an analytics query result. It draws and does nothing else:
// the caller fetches, and hears clicks through `onPointClick`. The mapping from the result
// to the chart is chart_config.js, which the Flow chat shares.
import { computed } from "vue";
import { Button } from "frappe-ui";
import { BarChart, ChartCard, DonutChart, LineChart, NumberCard } from "frappe-ui/charts";
import { useHost } from "@framework/ui/island";
import { translate as __ } from "@framework/ui/utils";

import { chart_config, point_for_event } from "./chart_config.js";
import ResultTable from "./result_table.vue";
import "./dark_ramp.css";

const props = defineProps({
	chart_type: { type: String, default: "Bar" },
	columns: { type: Array, default: () => [] },
	rows: { type: Array, default: () => [] },
	// the result's partial buckets and per-currency split (frappe.analytics.engine), when it has them
	partial: { type: Object, default: null },
	currency_split: { type: Object, default: null },
	options: { type: Object, default: () => ({}) },
	title: { type: String, default: "" },
	// small text under the title, such as the range the numbers cover
	subtitle: { type: String, default: "" },
	loading: { type: Boolean, default: false },
	error: { type: [String, Object], default: null },
	// false for a host that draws its own card around the chart
	card: { type: Boolean, default: true },
	onPointClick: { type: Function, default: null },
	// a failed load the caller can run again: the error shows a Retry under it
	onRetry: { type: Function, default: null },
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
				host.format_axis_number(value, desk_df(column), { currency })
		: undefined,
};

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
				currency_split: props.currency_split,
			}),
		};
	} catch (e) {
		return { error: e.message };
	}
});

const config = computed(() => parsed.value.config);

const error_message = computed(() => {
	const error = props.error || parsed.value.error;
	if (!error) return null;
	if (typeof error === "string") return error;
	return error.message || String(error);
});

// a user who may not read the source: the lock and the message, no "could not render"
const is_permission = computed(() => {
	const error = props.error;
	if (error && typeof error === "object" && (error.permission || error.is_permission))
		return true;
	return /do not have access|not permitted|insufficient permission|PermissionError/i.test(
		error_message.value || ""
	);
});

// a caller's hint, such as "fill in the source", is not a failure: no red heading either
const is_hint = computed(
	() => !!(props.error && typeof props.error === "object" && props.error.hint)
);

// amounts of several currencies added up
const mixed_note = computed(() => {
	if (!config.value?.mixed_currency) return "";
	// a Number shows no reading then: say why, and what to do
	return config.value.type === "number"
		? __("Spans {0}: filter to one currency", [config.value.mixed_currency.join(", ")])
		: __("mixed currencies");
});
const mixed_title = computed(() =>
	config.value?.mixed_currency
		? __(
				"Amounts in {0} are added up as plain numbers. Filter to one currency to read them in it.",
				[config.value.mixed_currency.join(", ")]
		  )
		: ""
);
const subtitle_text = computed(
	() => [props.subtitle, mixed_note.value].filter(Boolean).join(" · ") || undefined
);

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
	<ChartCard
		:card="card"
		class="analytics-chart analytics-ramp h-full"
		:class="{
			'no-legend': !show_legend,
			'min-h-[240px]': fills_height && config?.type !== 'table',
			'cursor-pointer': onPointClick && config?.type === 'number',
			'has-note': config?.type === 'number' && mixed_note,
			'neutral-delta': config?.neutral_delta,
		}"
	>
		<ResultTable
			v-if="config?.type === 'table'"
			:config="config"
			:permission="is_permission || is_hint"
			v-bind="shared"
			@row-click="on_select"
		/>
		<component
			:is="component"
			v-else
			v-bind="chart_props"
			@select="on_select"
			@click="config?.type === 'number' ? on_number_click() : null"
		>
			<!-- the period a Number reads (else the range it sums), beside what it is -->
			<template
				v-if="config?.type === 'number' && (config.component_props.subtitle || subtitle)"
				#title-suffix
			>
				<span class="text-ink-gray-4">{{
					config.component_props.subtitle || subtitle
				}}</span>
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
		<!-- a Number's title row has no room for it, so the note sits under the reading -->
		<div
			v-if="config?.type === 'number' && mixed_note && !error_message && !loading"
			class="analytics-note mt-1 text-xs text-ink-gray-5"
			:title="mixed_title"
		>
			{{ mixed_note }}
		</div>
	</ChartCard>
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
.analytics-chart > *:not(.analytics-note) {
	height: 100%;
}
.analytics-chart.has-note > *:not(.analytics-note) {
	height: auto;
}
/* a metric that does not say which way is good: its change is not good or bad news. frappe-ui's
   NumberCard has only negativeIsBetter, so the tone is overridden here */
.analytics-chart.neutral-delta .text-ink-green-7,
.analytics-chart.neutral-delta .text-ink-red-7 {
	color: var(--ink-gray-6);
}
</style>
