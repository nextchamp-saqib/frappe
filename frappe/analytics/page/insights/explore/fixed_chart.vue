<script setup>
// A saved chart Explore cannot show as steps (several sources, a formula it cannot split), or an
// unsaved spec of a link (no `name`). It is drawn from its stored spec, read only: the chart, its result as a list, and the panel's one
// section saying what it is made from and why it cannot be changed here (finding 10, still a
// choice). A person can still see it, add it to a dashboard, export it, and read About. A List
// chart is its rows, a page at a time, as its dashboard card reads them; its editor waits on
// choice 12, so the panel says where it can be changed meanwhile. Amounts of several currencies
// show one number per currency (S1).
import { computed, onMounted, ref, shallowRef } from "vue";
import { Alert, Button, call } from "frappe-ui";
import { useHost } from "@framework/ui/island";
import { translate as __ } from "@framework/ui/utils";

import AnalyticsChart from "../chart/chart.vue";
import { convert_words, reading_words } from "../chart/chart_config.js";
import { currency_line, period_dates, result_about, result_faults } from "../chart/about_lines.js";
import NumberCard from "../builder_shell/number_card.vue";
import { number_figures } from "../builder_shell/number_figures.js";
import CurrencyRefusal from "../builder_shell/currency_refusal.vue";
import Item from "../builder_shell/item.vue";
import PanelTabs from "../builder_shell/panel_tabs.vue";
import Section from "../builder_shell/section.vue";
import { can_retry, clock_text, error_text, stale_note } from "../errors.js";
import { failed_refresh, rows_from } from "../dataset/stored_words.js";
import { today } from "../dates.js";
import { describe_filters } from "../dashboard/card_filters.js";
import { value_formats } from "../builder_shell/result_format.js";
import { range_label } from "../dashboard/periods.js";
import { field_words } from "../field_words.js";
import { made_from_spec, why_fixed } from "./made_from.js";
import ResultView from "./result_view.vue";
import { empty_words } from "../empty_words.js";
import { plural } from "./state.js";

const props = defineProps({
	// the chart as frappe.analytics.page.insights.api.get_chart gives it
	chart: { type: Object, required: true },
	title: { type: String, default: "" },
	panel_open: { type: Boolean, default: true },
});
const host = useHost();

const result = shallowRef(null);
const error = ref(null);
const retry = ref(false);
const loading = ref(false);
const more_loading = ref(false);
const is_list = computed(() => props.chart.chart_type === "List");
const PAGE = 20;
// amounts of several currencies that no way reads apart: the engine's refusal
const refusal = shallowRef(null);

async function read(start = 0, spec = props.chart.spec) {
	if (!is_list.value)
		return call("frappe.analytics.page.insights.api.query", {
			spec,
			// a Number card compares its last period with the one before
			compare_to_date: props.chart.chart_type === "Number" ? 1 : 0,
			number: props.chart.chart_type === "Number" ? 1 : 0,
			// a Number's change against a year before, as its options say
			compare:
				(props.chart.chart_type === "Number" && props.chart.options?.compare) || undefined,
			// amounts of several currencies, one number per currency (S1)
			apart: 1,
		});
	// an unsaved list is read as Explore reads a list's rows
	if (!props.chart.name) {
		filter_fields.value = {};
		return call("frappe.analytics.page.insights.api.get_rows", {
			rows: spec,
			start,
			limit: PAGE,
		});
	}
	const answer = await call("frappe.analytics.page.insights.api.get_chart_data", {
		chart: props.chart.name,
		start,
		page_length: PAGE,
	});
	if (answer.locked) throw new Error(answer.locked);
	filter_fields.value = answer.chart?.filter_fields || {};
	return answer.result;
}
// the fields the chart's own filters name, so a Check reads Yes (critic 5 A-4)
const filter_fields = shallowRef({});

// a request's answer is shown only while it is the last one asked
let request = 0;
// a Refresh that failed over the result on screen keeps it, said to be old, with Retry (T5)
const stale = ref(null);
let shown_time = null;
async function refresh() {
	const mine = ++request;
	loading.value = true;
	stale.value = null;
	error.value = null;
	retry.value = false;
	refusal.value = null;
	try {
		const answer = await read();
		if (mine !== request) return;
		result.value = answer;
		shown_time = new Date();
		shown_at.value = shown_time;
		// amounts of several currencies no way reads apart: the engine's words
		if (answer?.refused) refusal.value = answer.refused;
	} catch (e) {
		if (mine !== request) return;
		// the chart's own spec, asked again: what was on screen still answers it
		if (can_retry(e) && result.value)
			stale.value = {
				...stale_note(e, shown_time, { __, host }),
				retry: refresh,
			};
		else {
			error.value = error_text(e, __);
			retry.value = can_retry(e);
		}
	} finally {
		if (mine === request) loading.value = false;
	}
}
onMounted(refresh);

async function more() {
	if (!result.value || more_loading.value) return;
	more_loading.value = true;
	try {
		const next = await read(result.value.rows.length);
		result.value = { ...next, rows: [...result.value.rows, ...next.rows] };
	} catch (e) {
		// the rows read so far stay
		stale.value = {
			...stale_note(e, shown_time, { __, host, more: true }),
			retry: more,
		};
	} finally {
		more_loading.value = false;
	}
}

const options = computed(() => {
	const { title, description, explore, ...rest } = props.chart.options || {};
	return rest;
});
const show_chart = computed(
	() =>
		!["Table", "List"].includes(props.chart.chart_type) && Boolean(result.value?.rows?.length)
);
// no rows, said as every result says it (empty_words.js, critic 6 #11): read only, so no button
const empty_message = computed(() => {
	const doctype = result.value?.empty?.doctype;
	return empty_words(
		{
			why: result.value?.empty || null,
			where: "page",
			// over several DocTypes no one of them is the one with no rows (critic 6 #5)
			many:
				doctype && !(result.value?.empty?.doctypes?.length > 1)
					? plural(__(doctype))
					: __("rows"),
		},
		__
	).message;
});
// a Number that failed is the number card's own failed state (critic 6 #28)
const number_failed = computed(
	() => props.chart.chart_type === "Number" && Boolean(error.value) && !result.value
);
// a result being replaced is dimmed while it loads (critic 6 #12)
const dim = computed(() =>
	loading.value && result.value
		? "pointer-events-none opacity-40 transition-opacity delay-150 duration-200"
		: ""
);
// a Number draws as Explore's and a dashboard's do: one number card, one function for its figures
const number_card = computed(() => {
	const r = result.value;
	if (props.chart.chart_type !== "Number" || !r) return null;
	return number_figures(r.columns, r.rows, {
		partial: r.partial,
		covers: r.covers,
		compare: r.compare,
		locale: host.locale,
		__,
	});
});
const made_from = computed(() => made_from_spec(props.chart.spec, __));
const columns = computed(() =>
	is_list.value
		? (result.value?.columns || []).map((c) => ({
				label: c.label || c.name,
				kind: __("Column"),
				icon: "lucide-columns-2",
		  }))
		: []
);
// a list's filters and its period, said as its card says them, so its count reads as filtered
const label_of = (f) =>
	filter_fields.value[f]?.label ||
	(result.value?.columns || []).find((c) => c.name === f)?.label ||
	field_words(f, __);
const field_of = (f) => filter_fields.value[f] || null;
const list_filters = computed(() => {
	if (!is_list.value) return [];
	const spec = props.chart.spec || {};
	const out = describe_filters(spec.filters || [], {
		__,
		apart: result.value?.in_each_currency?.filters || [],
		label_of,
		field_of,
		...value_formats(host),
	});
	if (spec.date_field && spec.time?.range)
		out.unshift(`${label_of(spec.date_field)} ${range_label(spec.time.range, { __ })}`);
	return out;
});
// what is wrong now, said once over the result whatever its shape (a chart, a list, a table or no
// rows), as Explore says it; the rest of its description is About's (choice 39 A)
const when = () => ({ today: today(host.timezone), locale: host.locale });
const faults = computed(() => {
	const out = result_faults(result.value, { __, locale: host.locale });
	const failed = failed_refresh(result.value?.dataset_reads, __, when());
	if (failed)
		out.push({
			key: "refresh",
			label: __("Refresh"),
			text: `${failed.short}. ${failed.why}`,
		});
	return out;
});
const wrong_now = computed(() => Boolean(stale.value || faults.value.length || refusal.value));
const shown_at = ref(null);
// what the chart cannot draw as set, said in About: no fault (choice 39 A)
const drawn_notes = ref([]);
const read_at = computed(() => (result.value ? shown_at.value : null));
const about_parts = computed(() => {
	const spec = props.chart.spec || {};
	const r = result.value;
	const live = clock_text(read_at.value, {
		time_zone: host.timezone,
		format: host.format,
	}).replace(/^(\d{1,2}:\d{2}):\d{2}/, "$1");
	const stored = r?.dataset_reads?.some((d) => d.stored);
	return {
		// a list says its period among its filters
		period:
			!is_list.value && spec.time?.range
				? period_dates(
						range_label(spec.time.range, { __, locale: host.locale }),
						r?.covers,
						value_formats(host).day,
						__
				  ) + reading_words(r?.columns || [], { __ })
				: "",
		filters: is_list.value
			? list_filters.value
			: describe_filters(spec.filters || [], {
					__,
					apart: r?.in_each_currency?.filters || [],
					label_of,
					field_of,
					...value_formats(host),
			  }),
		currency: currency_line(convert_words(r?.convert, { __ }, { why_said: true })),
		read: stored
			? rows_from(r.dataset_reads, __, when())
			: live
			? __("Live, at {0}", [live])
			: "",
		notes: [
			...drawn_notes.value,
			...result_about(r, { __ }),
			...(number_card.value?.notes || []),
		],
		faults: [
			...(stale.value
				? [{ key: "stale", label: __("Refresh"), text: stale.value.text }]
				: []),
			...faults.value,
		],
	};
});
const why = computed(() => why_fixed(props.chart.spec, __));
const note = computed(() =>
	is_list.value
		? __("This list can be changed from Flow or the API for now.")
		: props.chart.name
		? __(
				"Explore cannot change this chart yet: {0}. You can view it, export it and add it to a dashboard.",
				[why.value]
		  )
		: __("Explore cannot change this yet: {0}. You can view it and export it.", [why.value])
);

defineExpose({ refresh, result, made_from, about_parts, wrong_now });
</script>

<template>
	<div
		class="builder-page flex h-full min-h-0 w-full flex-col overflow-y-auto bg-surface-base"
		data-builder-page
	>
		<PanelTabs v-if="panel_open" :tabs="['Data']" class="builder-panel">
			<template #Data>
				<Section
					:title="__('Made from')"
					:can_add="false"
					:count="made_from.length"
					readonly
					:readonly_note="note"
					data-explore="fixed-note"
				>
					<Item
						v-for="m in made_from"
						:key="m.kind + m.label"
						:icon="m.icon"
						:label="m.label"
						:value="m.kind"
						readonly
					/>
				</Section>
				<Section
					v-if="is_list"
					:title="__('Filters')"
					:can_add="false"
					:count="list_filters.length"
					readonly
					data-explore="fixed-filters"
				>
					<Item
						v-for="f in list_filters"
						:key="f"
						icon="lucide-filter"
						:label="f"
						readonly
					/>
					<p v-if="!list_filters.length" class="px-2 text-p-sm text-ink-gray-5">
						{{ __("Every row of its source, of any date") }}
					</p>
				</Section>
				<Section
					v-if="columns.length"
					:title="__('Columns')"
					:can_add="false"
					:count="columns.length"
					readonly
					data-explore="fixed-columns"
				>
					<Item
						v-for="c in columns"
						:key="c.label"
						:icon="c.icon"
						:label="c.label"
						readonly
					/>
				</Section>
			</template>
		</PanelTabs>
		<main
			class="builder-result flex min-w-0 flex-1 flex-col gap-3 px-4 pb-3 pt-3"
			:aria-label="__('Result')"
			data-builder-main
		>
			<!-- what is wrong now, the one thing said unasked (choice 39 A): a Refresh that failed
			(the one Retry, critic 6 #28), an amount with no rate, rows left out -->
			<Alert
				v-if="stale || faults.length"
				theme="amber"
				:title="stale?.text || faults.map((f) => f.text).join(' · ')"
				:description="
					stale
						? [stale.description, ...faults.map((f) => f.text)]
								.filter(Boolean)
								.join(' · ')
						: ''
				"
				:data-explore="stale ? 'stale' : 'wrong'"
			>
				<template v-if="stale" #actions>
					<Button
						size="sm"
						variant="subtle"
						icon-left="lucide-rotate-cw"
						:label="__('Retry')"
						@click="stale.retry()"
					/>
				</template>
			</Alert>
			<CurrencyRefusal v-if="refusal" :refused="refusal" />
			<!-- a Number is the one number card every screen draws (number_figures.js): a figure per
			currency or company, never one sum of two; several figures take the result's width, so a
			figure turns short only when the room the page has cannot hold it whole (critic 7 #14) -->
			<div
				v-if="show_chart && !refusal && number_card"
				class="grid shrink-0 grid-cols-1 gap-3"
				:class="[number_card.figures.length > 1 ? '' : 'sm:max-w-sm', dim]"
				:aria-busy="(loading && Boolean(result)) || undefined"
				data-explore="chart"
			>
				<NumberCard
					:title="title"
					:subtitle="chart.options?.description || ''"
					:figures="number_card.figures"
					:delta="number_card.delta"
					:locale="host.locale"
					:formats="host.number_formats"
					:empty="Boolean(number_card.refused)"
					:empty_message="number_card.refused || ''"
				/>
			</div>
			<!-- below md the page scrolls: 58% of a long result would be screens tall -->
			<div
				v-else-if="show_chart && !refusal"
				class="builder-chart min-h-[180px] shrink-0 basis-[58%] overflow-hidden"
				:class="[
					dim,
					chart.chart_type === 'Table'
						? 'flex flex-col'
						: 'rounded-5 border border-outline-gray-2 p-3',
				]"
				:aria-busy="(loading && Boolean(result)) || undefined"
				data-explore="chart"
			>
				<AnalyticsChart
					surface="base"
					:say_notes="false"
					@drawn="(d) => (drawn_notes = d.notes || [])"
					:chart_type="chart.chart_type"
					:columns="result.columns"
					:rows="result.rows"
					:partial="result.partial"
					:compare="result.compare || null"
					:totals="result.totals || null"
					:order="chart.spec?.order_by || null"
					:range_end="result.covers?.end || null"
					:covers="result.covers || null"
					:limit="chart.spec?.limit || null"
					:options="options"
					:title="title"
					:subtitle="chart.options?.description || ''"
					:card="false"
				/>
			</div>
			<div
				v-if="number_failed && !refusal"
				class="grid shrink-0 grid-cols-1 gap-3 sm:max-w-sm"
				data-explore="chart"
			>
				<NumberCard
					:title="title"
					:error="error"
					:retry="retry"
					:locale="host.locale"
					:formats="host.number_formats"
					@retry="refresh()"
				/>
			</div>
			<ResultView
				v-else-if="!refusal"
				:class="dim"
				:aria-busy="(loading && Boolean(result)) || undefined"
				:columns="result?.columns || []"
				:rows="result?.rows || []"
				:partial="result?.partial || null"
				:state="
					error
						? 'failed'
						: loading && !result
						? 'loading'
						: result?.rows.length
						? 'rows'
						: 'empty'
				"
				:message="error ? '' : empty_message"
				:detail="error || ''"
				:actions="error && retry ? null : []"
				:total="result ? result.total ?? result.rows.length : null"
				:total_capped="Boolean(result?.total_capped)"
				:doctype="is_list ? result?.doctype || null : null"
				:more_loading="more_loading"
				:pages="is_list"
				@more="more"
				@action="refresh()"
			/>
		</main>
	</div>
</template>
