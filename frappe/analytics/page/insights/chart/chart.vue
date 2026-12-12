<script setup>
// frappe.analytics.chart: draws an analytics query result. It draws and does nothing else:
// the caller fetches, and hears clicks through `onPointClick`. The mapping from the result
// to the chart is chart_config.js, which the Flow chat shares.
import { computed, ref, watch } from "vue";
import { Button } from "frappe-ui";
import { BarChart, ChartCard, DonutChart, FunnelChart, LineChart } from "frappe-ui/charts";
import { useHost } from "@framework/ui/island";
import { translate as __ } from "@framework/ui/utils";

import { chart_config, point_for_event } from "./chart_config.js";
import { short_amount } from "./short_amount.js";
import { percent_text } from "./format.js";
import ChartNote from "./chart_note.vue";
import RingReadout from "./ring_readout.vue";
import ResultTable from "./result_table.vue";
import NumberCard from "../builder_shell/number_card.vue";
import "./dark_ramp.css";

const props = defineProps({
	chart_type: { type: String, default: "Bar" },
	columns: { type: Array, default: () => [] },
	rows: { type: Array, default: () => [] },
	// the result's partial buckets (frappe.analytics.engine), when it has them
	partial: { type: Object, default: null },
	// a Number's change against a year before (the result's `compare`)
	compare: { type: Object, default: null },
	// what the reader's User Permissions limit the numbers to (the result's `limited_by`): said
	limited_by: { type: Array, default: null },
	// the result's totals, the spec run without its groups, for a Table's total row
	totals: { type: Object, default: null },
	// the spec's `order_by`, which a Table's head shows
	order: { type: Array, default: null },
	// the page owns the order: a Table's head click is emitted as `sort` (result_table.vue)
	sorts_order: { type: Boolean, default: false },
	// what the chart sits on: a table's sticky parts take its colour
	surface: { type: String, default: "card" },
	// false where the page says its notes in a chart's description (choice 39 A): they are no fault
	say_notes: { type: Boolean, default: true },
	// the last day of the result's range, for `options.axis_to_range_end`
	range_end: { type: String, default: null },
	// the days the result read (its `covers`): a Number's change is only against a period read
	covers: { type: Object, default: null },
	// the spec's first N: over groups that keep currencies apart, said to be in each currency
	limit: { type: Number, default: null },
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
});

const host = useHost();

const env = {
	locale: host.locale,
	currency: host.currency,
	__,
	// as desk prints a field of the column's type
	format: host.format
		? (value, column, currency) => {
				const df = desk_df(column);
				return df.fieldtype === "Percent"
					? percent_text(host, value, df.precision)
					: host.format(value, df, { currency });
		  }
		: undefined,
	// Desk's short form ("₹ 4 Cr"), an amount in a currency written in other groups in its own
	// ("$ 53.3 M"): the one short form of short_amount.js
	format_compact: host.format
		? (value, column, currency) => short_amount(value, { currency, host, __ })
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

// what the reader typed in a Table's filter row: theirs, never saved with the chart
const narrow = ref({});

const parsed = computed(() => {
	try {
		return {
			config: chart_config(props.chart_type, props.columns, props.rows, props.options, {
				...env,
				partial: props.partial,
				compare: props.compare || undefined,
				limited_by: props.limited_by || undefined,
				totals: props.totals || undefined,
				range_end: props.range_end || undefined,
				covers: props.covers || undefined,
				limit: props.limit || undefined,
				narrow: narrow.value,
			}),
		};
	} catch (e) {
		return { error: e.message };
	}
});

const config = computed(() => parsed.value.config);
// what was drawn, for a page that shows the rows too: a chart that could not be drawn is a table,
// with the notes that say why
const emit = defineEmits(["drawn", "sort"]);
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
	line: LineChart,
	bar: BarChart,
	row: BarChart,
	donut: DonutChart,
	funnel: FunnelChart,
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
	return { ...c.component_props, ...shared.value };
});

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

function on_number_open() {
	if (props.loading || error_message.value || config.value?.empty) return;
	on_select({});
}
</script>

<template>
	<div class="flex h-full min-h-0 flex-col gap-1.5" data-chart>
		<!-- a Number is the one number card every screen draws (number_figures.js) -->
		<NumberCard
			v-if="config?.type === 'number'"
			class="min-h-0 flex-1"
			:title="title"
			:subtitle="config.period || subtitle"
			:figures="config.figures"
			:delta="config.delta"
			:loading="loading"
			:error="is_permission ? '' : error_message || ''"
			:refused="is_permission ? error_message : ''"
			:retry="Boolean(onRetry)"
			:locale="host.locale"
			:formats="host.number_formats || null"
			:opens="Boolean(onPointClick) && !config.empty"
			:empty="!loading && !error_message && config.empty"
			:empty_message="config.empty_message || empty_text"
			@open="on_number_open"
			@retry="onRetry && onRetry()"
		>
			<template v-if="$slots.title_suffix" #title-suffix
				><slot name="title_suffix"
			/></template>
			<template v-if="$slots.actions" #actions><slot name="actions" /></template>
		</NumberCard>
		<ChartCard
			v-else
			:card="card"
			class="analytics-chart analytics-ramp min-h-0 flex-1"
			:class="{
				'no-legend': !show_legend,
				'min-h-[240px]': config?.type !== 'table' && !fit,
			}"
		>
			<ResultTable
				v-if="config?.type === 'table'"
				:config="config"
				:permission="is_permission || is_hint"
				v-bind="shared"
				:order="order"
				:sorts_order="sorts_order"
				:surface="surface"
				:framed="!card"
				:narrow="narrow"
				@narrow="(n) => (narrow = n)"
				@row-click="on_select"
				@sort="(s) => emit('sort', s)"
			>
				<template v-if="$slots.title_suffix" #title-suffix
					><slot name="title_suffix"
				/></template>
				<template v-if="$slots.actions" #actions><slot name="actions" /></template>
			</ResultTable>
			<component :is="component" v-else v-bind="chart_props" @select="on_select">
				<template v-if="$slots.title_suffix" #title-suffix
					><slot name="title_suffix"
				/></template>
				<template v-if="$slots.actions" #actions><slot name="actions" /></template>
				<!-- a ring's hole: the figure whole while it fits (ring_readout.vue) -->
				<template v-if="config?.center" #center="c">
					<RingReadout
						:label="c.label"
						:value="c.value"
						:percent="c.percent"
						:whole="config.center.whole"
						:short="config.center.short"
					/>
				</template>
				<template v-if="empty_text" #empty>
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
		<template v-if="say_notes"
			><ChartNote v-for="note in notes" :key="note" :note="note"
		/></template>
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
</style>
