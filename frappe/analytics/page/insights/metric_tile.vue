<script setup>
// One certified metric on the home page ("Numbers your team tracks"): this month's value, the change against last month and
// the last twelve months as a line. It asks the query engine itself, as the session user, and
// tells the page when the user may not compute it, so the page leaves it out.
import { computed, onMounted, ref } from "vue";
import { call } from "frappe-ui";
import { NumberCard } from "frappe-ui/charts";
import { useHost } from "@framework/ui/island";
import { translate as __ } from "@framework/ui/utils";

import { add_months, today } from "./dates.js";
import { metric_href } from "./explore_link.js";
import "./chart/dark_ramp.css";

const props = defineProps({
	metric: { type: Object, required: true },
});
const emit = defineEmits(["denied", "open"]);

const host = useHost();

// a Count or a Sum of nothing is 0; an Average or a formula of nothing has no value (the Metric's
// own words)
const ADDITIVE = ["Count", "Count Distinct", "Sum"];

const loading = ref(true);
const column = ref(null);
// this month to date against the same days of last month (frappe.analytics.engine `partial`)
const to_date = ref(null);
// a Currency metric over companies of different currencies: its readings per currency
const split = ref(null);
const series = ref([]); // [{period: "2026-11-01", value}], oldest first, one per month

const this_month = month_start(today(host.timezone));
const last_month = month_start(add_months(this_month, -1));

onMounted(load);

async function load() {
	try {
		const result = await call("frappe.analytics.api.query", {
			spec: spec_for(props.metric.name),
			compare_to_date: 1,
		});
		const metric_index = result.columns.findIndex((c) => c.kind === "metric");
		const time_index = result.columns.findIndex((c) => c.kind === "time");
		column.value = result.columns[metric_index];
		to_date.value = result.partial?.last || null;
		split.value = result.currency_split || null;
		const by_month = new Map(
			result.rows.map((row) => [month_start(row[time_index]), row[metric_index]])
		);
		const additive =
			props.metric.type !== "Formula" && ADDITIVE.includes(props.metric.aggregate);
		const months = [];
		for (let m = month_start(add_months(this_month, -12)); m <= this_month; ) {
			months.push(m);
			m = month_start(add_months(m, 1));
		}
		series.value = months.map((period) => ({
			period,
			value: by_month.has(period) ? by_month.get(period) : additive ? 0 : null,
		}));
	} catch {
		// a source the user may not read, or anything else the engine refuses: not shown
		emit("denied", props.metric.name);
	} finally {
		loading.value = false;
	}
}

function spec_for(metric) {
	return {
		version: 1,
		metrics: [{ metric }],
		time: { interval: "month", range: { last: 1, unit: "year" } },
	};
}

function month_start(date) {
	return String(date).slice(0, 7) + "-01";
}

const current = computed(() => series.value.find((p) => p.period === this_month)?.value ?? null);
// the month before over the same days as this month so far; a whole month only when this one is
const previous = computed(() => {
	if (to_date.value?.period === this_month)
		return to_date.value.previous?.values?.[column.value?.name] ?? null;
	return series.value.find((p) => p.period === last_month)?.value ?? null;
});
const previous_label = computed(() => {
	const range = to_date.value?.period === this_month ? to_date.value.previous : null;
	if (!range) return month_name(last_month);
	const from = Number(String(range.from).slice(8, 10));
	const to = Number(String(range.to).slice(8, 10));
	return `${from}–${to} ${month_name(last_month)}`;
});
const is_percent = computed(() => kind(column.value) === "Percent");

const month_name = (period) =>
	new Intl.DateTimeFormat(host.locale || undefined, { month: "short" }).format(
		new Date(`${period}T00:00:00`)
	);

// one reading per currency, this month's
const per_currency = computed(() => {
	if (!mixed.value || !split.value) return null;
	const names = split.value.columns.map((c) => c.name);
	const at_time = split.value.columns.findIndex((c) => c.kind === "time");
	const at_currency = names.indexOf(split.value.group);
	const at_value = names.indexOf(column.value?.name);
	if (at_time < 0 || at_currency < 0 || at_value < 0) return null;
	const out = [];
	for (const row of split.value.rows) {
		if (month_start(row[at_time]) !== this_month || row[at_value] == null) continue;
		const df = {
			fieldtype: "Currency",
			options: "currency",
			precision: column.value?.precision,
		};
		const doc = { currency: row[at_currency] };
		out.push(
			Math.abs(row[at_value]) >= 100000 && host.format_axis_number
				? host.format_axis_number(row[at_value], df, doc)
				: host.format
				? host.format(row[at_value], df, doc)
				: String(row[at_value])
		);
	}
	return out.length ? out.join(" · ") : null;
});

const value_text = computed(() => {
	if (mixed.value) return per_currency.value || __("Pick a company");
	if (current.value == null) return "–";
	return Math.abs(current.value) >= 100000 && host.format_axis_number
		? host.format_axis_number(current.value, desk_df(column.value), currency())
		: full(current.value);
});

function full(value) {
	return host.format ? host.format(value, desk_df(column.value), currency()) : String(value);
}

function currency() {
	return { currency: column.value?.currency || host.currency };
}

function kind(col) {
	return col?.format || col?.fieldtype || "Number";
}

// amounts in several currencies added up print as plain numbers, never as one currency
const mixed = computed(() => column.value?.mixed_currency && column.value.currencies?.join(", "));

function desk_df(col) {
	let fieldtype = { Currency: "Currency", Percent: "Percent", Int: "Int" }[kind(col)] || "Float";
	if (fieldtype === "Currency" && col?.mixed_currency) fieldtype = "Float";
	return {
		fieldtype,
		options: fieldtype === "Currency" ? "currency" : undefined,
		precision: col?.precision ?? (fieldtype === "Float" ? 2 : undefined),
	};
}

// the trend under the reading, oldest month first; a month without a value is a gap
const sparkline = computed(() => {
	const data = series.value.map((p) => p.value);
	return data.filter((v) => v != null).length < 2 ? undefined : { data };
});

// the change against last month, signed: NumberCard draws the arrow and its tone from the sign
const delta = computed(() => {
	if (mixed.value || current.value == null || previous.value == null) return null;
	if (is_percent.value) return current.value - previous.value;
	if (!previous.value) return null;
	return ((current.value - previous.value) / Math.abs(previous.value)) * 100;
});
// one decimal under 10, as the tile printed it before; points always keep one
const delta_format = (value) =>
	is_percent.value || value < 10 ? value.toFixed(1) : String(Math.round(value));
const caption = computed(() => {
	if (mixed.value)
		return per_currency.value
			? __("This month, per currency")
			: __("Spans {0}", [mixed.value]);
	if (delta.value == null) return __("This month");
	if (to_date.value?.period === this_month)
		return __("month to date vs {0}", [previous_label.value]);
	return __("this month vs {0}", [month_name(last_month)]);
});
// a real link, so Ctrl+click and middle-click open a new tab: the metric's page
const href = computed(() => metric_href(props.metric.name));
function on_click(event) {
	if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
	event.preventDefault();
	emit("open", props.metric);
}

// green or red only when the metric says which way is good
const good_direction = computed(() => props.metric.good_direction || column.value?.good_direction);

const tooltip = computed(() => {
	const parts = [props.metric.description || props.metric.name];
	if (current.value != null) parts.push(`${__("This month")}: ${full(current.value)}`);
	if (previous.value != null) parts.push(`${previous_label.value}: ${full(previous.value)}`);
	return parts.join("\n");
});
</script>

<template>
	<a
		:href="href"
		class="analytics-ramp block min-w-0 rounded-4 text-left transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:outline-outline-gray-4 [&>[data-slot=chart-card]]:hover:border-outline-gray-3"
		:title="tooltip"
		:class="{ 'neutral-delta': !good_direction }"
		@click="on_click"
	>
		<NumberCard
			class="h-full"
			:negative-is-better="good_direction === 'Lower'"
			:title="__(metric.metric_name || metric.name)"
			:value="value_text"
			:loading="loading"
			:delta="delta"
			:delta-format="delta_format"
			:delta-suffix="is_percent ? ' ' + __('pts') : '%'"
			:delta-caption="caption"
			:sparkline="sparkline"
		>
			<template #title-suffix>
				<span
					v-if="metric.certified"
					class="lucide-badge-check size-3.5 text-ink-gray-4"
					:aria-label="__('Certified')"
				/>
			</template>
		</NumberCard>
	</a>
</template>

<style>
/* NumberCard has no neutral tone: a change of a metric with no good direction stays grey */
.neutral-delta .text-ink-green-7,
.neutral-delta .text-ink-red-7 {
	color: var(--ink-gray-6);
}
</style>
