<script setup>
// One card of a dashboard: a chart, a number, or a text block. Every card says in frappe-ui's
// subtitle its period (unless its chart turns the period line off) and what the bar did not
// reach; the reasons, its description and its own filters are on an info mark (grammar U6;
// quiet-screens rule 2).
// A number is the builder's number card, one figure per currency; a chart is drawn by
// chart.vue; when there is nothing to draw, the card says why in the builder's card states
// (loading, failed with Retry, refused, no rows: T3 to T6). The ⋯ has Open in Explore, View
// rows and Download; a click on a bar, a point or a number opens the rows behind it.
// In Edit a click selects the card and opens it in the panel; its grip moves it, its × removes
// it, both always in view (N1), and its right edge resizes it once it is selected.
import { computed, onBeforeUnmount, onMounted, onUpdated, ref, watch } from "vue";
import { Button, Textarea, call } from "frappe-ui";
import { ChartContainer } from "frappe-ui/charts";
import { useHost } from "@framework/ui/island";
import { translate as __ } from "@framework/ui/utils";

import AnalyticsChart from "../chart/chart.vue";
import { convert_words, reading_words } from "../chart/chart_config.js";
import {
	currency_line,
	not_filtered,
	period_dates,
	result_about,
	result_faults,
} from "../chart/about_lines.js";
import CurrencyRefusal from "../builder_shell/currency_refusal.vue";
import NumberCard from "../builder_shell/number_card.vue";
import ResultState from "../builder_shell/result_state.vue";
import { value_formats } from "../builder_shell/result_format.js";
import ResultView from "../explore/result_view.vue";
import CardAbout from "./card_about.vue";
import CardActions from "./card_actions.vue";
import { has_values, number_figures, period_of_spec } from "../builder_shell/number_figures.js";
import { today } from "../dates.js";
import {
	card_subtitle,
	describe_filters,
	implied_by_own,
	not_held_filters,
	own_period_filter,
	period_note,
	skip_notes,
} from "./card_filters.js";
import { empty_words, many_of, number_empty } from "../empty_words.js";
import { period_label, range_label, range_of, read_label } from "./periods.js";
import { value_words, values_of } from "./filter_pick.js";
import { title_of, titled_dataset } from "./dataset_titles.js";
import { field_words } from "../field_words.js";
import { level_figures } from "./grid_rows.js";
import {
	WIDTHS,
	card_title,
	error_text,
	is_permission_error,
	spec_as_run,
} from "./use_dashboard.js";
import { can_retry, clock_text, stale_note } from "../errors.js";
import { made_from_spec } from "../explore/made_from.js";
import { failure_actions, read_failure } from "../data_source/words.js";
import { go } from "../explore_link.js";
import { card_as_of, failed_refresh } from "../dataset/stored_words.js";
import { refresh_and_wait } from "../dataset/refresh.js";
import { export_lines } from "../csv.js";

const props = defineProps({
	item: { type: Object, required: true },
	dashboard: { type: String, required: true },
	// the dashboard filter values this card takes, `{fieldname: value}`
	values: { type: Object, default: () => ({}) },
	// the fieldnames of the filters with a value this card does not take (their `applies_to`)
	left_out: { type: Array, default: () => [] },
	// the dashboard's filters (the draft's in Edit)
	filters: { type: Array, default: () => [] },
	timespan: { type: String, default: null },
	// the dashboard's comparison for a number card's change, in place of its own while set (32 B)
	compare: { type: String, default: null },
	// the dashboard's "Show by" (its `time_interval`): a chart over time reads in it
	interval: { type: String, default: null },
	refresh_key: { type: Number, default: 0 },
	// the dashboard's Refresh count: one since the last read asks a far source's figures anew
	fresh_key: { type: Number, default: 0 },
	editing: { type: Boolean, default: false },
	selected: { type: Boolean, default: false },
	// the card's panel state when it was opened in Edit: {ex, changed}
	editor: { type: Object, default: null },
	// an app's Text card in Customize: its text is the app's (its key)
	fixed_text: { type: Boolean, default: false },
	// an app's card the site moved or resized, in Customize: its ⋯ offers Reset this card
	resettable: { type: Boolean, default: false },
});
const emit = defineEmits([
	"select",
	"text",
	"remove",
	"drill",
	"explore",
	"resize",
	"width",
	"grip",
	"open_filter",
	"reset",
]);
const host = useHost();

const data = ref(null);
const error = ref(null);
const loading = ref(false);
let request = 0;
// a number that would add amounts of several currencies, which no way reads apart: the engine's
// refusal (a card asks for the amounts apart, `apart`, S1)
const refusal = ref(null);

const is_chart = computed(() => props.item.item_type === "Chart");
const ex = computed(() => props.editor?.ex || null);
const rows_mode = computed(() => ex.value && ex.value.current_mode.value === "rows");
const live_spec = computed(() => (ex.value && !rows_mode.value ? ex.value.spec.value : null));

const chart_type = computed(() => {
	if (ex.value) return rows_mode.value ? "Table" : ex.value.chart_type.value;
	return data.value?.chart?.chart_type || props.item.chart_doc?.chart_type || "Bar";
});
const options = computed(() => {
	if (ex.value) {
		const { title, description, show_period, explore, ...rest } = ex.value.chart_options.value;
		return rest;
	}
	// the description and the period line are the card's subtitle's
	const { explore, description, show_period, ...rest } =
		data.value?.chart?.options || props.item.chart_doc?.options || {};
	return rest;
});
// a card with no title yet shows the name Save gives it, so Save does not rename it unsaid
const title = computed(
	() => card_title(props.item) || props.editor?.ex.save_title.value || __("Untitled chart")
);
// the chart's own spec, before the bar's filters and period were added to it
const own_spec = computed(
	() => live_spec.value || data.value?.chart?.spec || props.item.chart_doc?.spec || null
);

const request_key = computed(() =>
	JSON.stringify([
		props.item.chart,
		live_spec.value,
		props.values,
		props.editing ? props.filters : null,
		props.timespan,
		props.interval,
		props.refresh_key,
		props.compare,
		props.editing,
	])
);

// the question the result on screen answers (all of request_key but the Refresh count), and when:
// a Refresh of the same that fails keeps the result, said to be old, with Retry (T5; critic 5 B-3)
const same_question = () =>
	JSON.stringify(JSON.parse(request_key.value).filter((_, i) => i !== REFRESH_AT));
const REFRESH_AT = 6; // props.refresh_key's place in request_key
let shown_question = null;
let shown_time = null;
const read_at = ref(null);
const drawn_notes = ref([]);
const stale = ref(null);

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
	const asked = same_question();
	loading.value = true;
	stale.value = null;
	error.value = null;
	refusal.value = null;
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
		if (answer.result?.refused) {
			// amounts of several currencies no way reads apart: the engine says so
			data.value = null;
			refusal.value = answer.result.refused;
			return;
		}
		data.value = answer;
		shown_question = asked;
		shown_time = new Date();
		read_at.value = shown_time;
	} catch (e) {
		if (id !== request) return;
		if (can_retry(e) && data.value && asked === shown_question) {
			stale.value = stale_note(e, shown_time, { __, host });
			return;
		}
		data.value = null;
		// a Data Source that failed, or a Dataset too slow: its own words, Retry, and for a System
		// Manager the way to it (choice 29 A)
		const failed = read_failure(e, title.value, __);
		error.value = failed
			? {
					message: failed.message,
					detail: failed.detail,
					retry: true,
					open: failed.open,
					actions: failure_actions(failed, __),
			  }
			: {
					message: error_text(e),
					permission: is_permission_error(e),
					// a refusal of what the card asks is said, with no Retry: a second try gives
					// the same
					retry: can_retry(e),
			  };
	} finally {
		if (id === request) loading.value = false;
	}
}

// the bar's values as filters: a value is "=", several are "in", a date filter's two days are
// "between" (filter_control.vue)
const is_period = (v) => typeof v === "string" && v.includes("..");
function run_filters() {
	return Object.entries(props.values)
		.filter(([, v]) => values_of(v).length)
		.map(([k, v]) => {
			if (Array.isArray(v)) return [k, "in", v];
			const days = /\.\./.test(v) ? range_of(v) : null;
			return days?.from ? [k, "between", [days.from, days.to]] : [k, "=", v];
		});
}

function saved_args() {
	return {
		chart: props.item.chart,
		filters: run_filters(),
		// no pick: each chart reads its own period
		time_range: range_of(props.timespan) || undefined,
		interval: props.interval || undefined,
		// the saved dashboard's own rule for which filter reaches which chart; in Edit the draft's
		dashboard: props.editing ? undefined : props.dashboard,
		draft_filters: props.editing ? props.filters : undefined,
		// amounts of several currencies, one number per currency in the one card (S1)
		apart: 1,
		compare: props.compare || undefined,
	};
}

// the Refresh count the card last read at: a Refresh since reads a far source's figures anew,
// not those it keeps (`far_cache`); a save or a reload of the dashboard does not
let read_fresh = props.fresh_key;

async function run_saved() {
	const fresh = props.fresh_key !== read_fresh;
	read_fresh = props.fresh_key;
	return with_spec(
		await call("frappe.analytics.page.insights.api.get_chart_data", {
			...saved_args(),
			fresh: fresh ? 1 : undefined,
		})
	);
}

async function with_spec(answer) {
	if (answer.locked) return answer;
	const skipped = answer.result?.skipped_filters || [];
	const spec = spec_as_run(answer.chart.spec, answer.run, skipped);
	// a filter on a record the spec cannot hold: the rows behind a point take it by the dashboard's
	// map, which the server reads again
	const not_held = not_held_filters(answer.run);
	const rows_run = not_held.length
		? { dashboard: props.dashboard, chart: props.item.chart, record_filters: not_held }
		: null;
	return { ...answer, spec: as_covered(spec, answer.result?.covers), rows_run };
}

async function run_live() {
	const run = {
		filters: run_filters(),
		time_range: range_of(props.timespan),
		interval: props.interval,
	};
	const result = await call("frappe.analytics.page.insights.api.query", {
		spec: live_spec.value,
		filters: run.filters,
		time_range: run.time_range || undefined,
		interval: run.interval || undefined,
		compare_to_date: chart_type.value === "Number" ? 1 : 0,
		number: chart_type.value === "Number" ? 1 : 0,
		// "own": the card's own, over a dashboard's
		compare:
			(chart_type.value === "Number" &&
				((props.compare !== "own" && props.compare) || options.value?.compare)) ||
			undefined,
		// a card is made in Edit: the draft's filters reach it as they will once it is saved
		draft_filters: props.filters,
		apart: 1,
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

// a List chart pages: the next rows, asked as the first were
const more_loading = ref(false);
async function more_rows() {
	const id = request;
	more_loading.value = true;
	try {
		const answer = await call("frappe.analytics.page.insights.api.get_chart_data", {
			...saved_args(),
			start: data.value.result.rows.length,
		});
		if (id !== request || !answer.result) return;
		const shown = data.value.result.rows;
		data.value = {
			...data.value,
			result: { ...answer.result, rows: [...shown, ...answer.result.rows] },
		};
	} catch (e) {
		if (id === request) host.notify?.(error_text(e), "red");
	} finally {
		more_loading.value = false;
	}
}

watch(request_key, load, { immediate: true });
onBeforeUnmount(() => request++);

// -- what the card says under its title (U4)

const result = computed(() => {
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
const skipped_filters = computed(() => data.value?.result?.skipped_filters || []);
const skipped = computed(() => skipped_filters.value.map((s) => s.filter?.[0]));
const filter_labels = computed(() =>
	Object.fromEntries(props.filters.map((f) => [f.fieldname, f.label || f.fieldname]))
);
// a filter on a record the card ran that its spec cannot hold ("Customer: Agra Builders"), so
// Explore says it is not there; the others reach Explore as filters on the chart's source
const record_words = computed(() =>
	not_held_filters(data.value?.run).map(
		([k, , v]) => `${filter_labels.value[k] || k}: ${value_words(v, __)}`
	)
);
// the bar's parts that did not reach this chart: left out by the dashboard, a field the chart's
// source does not have, a DocType no field links to the record, an interval a breakdown does not
// take. The card says so, or its numbers read as the bar's (std 4).
const notes = computed(() => {
	const out = skip_notes(
		{
			skipped: skipped_filters.value,
			values: props.values,
			filters: props.filters,
			left_out: props.left_out,
			interval: props.interval,
			series: !is_number.value && !is_list.value,
			title: title.value,
			metrics: (result.value?.columns || []).filter((c) => c.kind === "metric"),
		},
		__
	);
	// a number over time shows its last period of the bar's: said when that is less than the bar's
	const kept =
		is_number.value &&
		["number", "empty"].includes(state.value) &&
		props.timespan &&
		!skipped.value.includes("(date)");
	const note =
		kept &&
		period_note(
			{
				period: period_label(props.timespan, { __, locale: host.locale }),
				figure: figures.value?.period || "",
				bucket: figures.value?.bucket ?? null,
				covers: result.value?.covers || null,
				grain: result.value?.covers?.interval || own_spec.value?.time?.interval || "",
				title: title.value,
			},
			__
		);
	return note ? [...out, note] : out;
});
// the ⓘ by the title holds its description (choice 39 A, quiet-screens rule 2): its period and
// its dates, its own filters, the Metrics' filters, its currency and rate, how fresh, what the
// reader's User Permissions narrow ("Shows only what you can read: Kaveri Traders") and what the
// bar did not reach. What is wrong now turns it amber, and leads it
// a bar filter the card says in its subtitle (`notes`) is not said again as a fault
const faults = computed(() =>
	result_faults(result.value, { __, locale: host.locale, except: Object.keys(props.values) })
);
const wrong = computed(() =>
	Boolean(
		faults.value.length ||
			stale.value ||
			refresh_failed.value ||
			["refused", "currencies"].includes(state.value)
	)
);
const about_parts = computed(() => {
	const live = clock_text(read_at.value, {
		time_zone: host.timezone,
		format: host.format,
	}).replace(/^(\d{1,2}:\d{2}):\d{2}/, "$1");
	// a Number's figure names its own period first ("Nov 2026"), then the days its period covers
	const period = [
		figure_period.value,
		period_dates(period_only.value, result.value?.covers, value_formats(host).day, __),
	]
		.filter(Boolean)
		.join(" · ");
	return {
		period:
			period &&
			period + (is_number.value ? "" : reading_words(result.value?.columns || [], { __ })),
		filters: own_filters_text.value,
		currency: currency_line(convert_words(result.value?.convert, { __ }, { why_said: true })),
		read: as_of.value || (live && result.value ? __("Live, at {0}", [live]) : ""),
		// what it cannot draw as set, or shows as a table, and why: no fault
		notes: [...drawn_notes.value, ...result_about(result.value, { __ })],
		faults: [
			...(stale.value
				? [{ key: "stale", label: __("Refresh"), text: stale.value.text }]
				: []),
			...(refresh_failed.value
				? [
						{
							key: "refresh",
							label: __("Refresh"),
							text: `${refresh_failed.value.short}. ${refresh_failed.value.why}`,
						},
				  ]
				: []),
			...(state.value === "refused" && error.value?.message
				? [{ key: "refused", label: __("Refused"), text: error.value.message }]
				: []),
			...faults.value,
		],
	};
});
// the chart's description, in its maker's words: the Chart's own, else an unsaved one's options
const own_description = computed(
	() =>
		data.value?.chart?.description ||
		props.item.chart_doc?.description ||
		own_options.value.description ||
		""
);
const made_from = computed(() => made_from_spec(own_spec.value, __));
const metric_names = computed(() =>
	made_from.value.filter((m) => m.icon === "lucide-hash").map((m) => m.label)
);
const own_options = computed(() => {
	if (ex.value) return ex.value.chart_options.value || {};
	return data.value?.chart?.options || props.item.chart_doc?.options || {};
});
// a card with no range of its own whose one date condition holds its days ("Created On Last
// month"): that condition is its period, said as a period is, first (critic 6 #16)
const own_date = computed(() =>
	props.timespan || own_spec.value?.time?.range
		? null
		: own_period_filter(own_spec.value?.filters)
);
const own_date_words = computed(() => {
	const r = own_date.value?.range;
	if (!r) return "";
	return r.words ? __(r.words) : range_label(r, { __, locale: host.locale });
});
const period_only = computed(() => {
	if (rows_mode.value) return "";
	if (own_date_words.value) return own_date_words.value;
	const date_skipped = skipped.value.includes("(date)");
	const covers = result.value?.covers;
	if (props.timespan && !date_skipped) {
		const words = period_label(props.timespan, { __, locale: host.locale });
		const bar = range_of(props.timespan);
		// a rolling period read by months starts at its first month's start: the card says from when
		return bar && bar.last ? read_label(bar, covers, { __, locale: host.locale }) : words;
	}
	const own = read_label(own_spec.value?.time?.range || null, covers, {
		__,
		locale: host.locale,
	});
	return props.timespan ? __("{0}, not the dashboard's period", [own]) : own;
});
const filter_fields = computed(() => data.value?.chart?.filter_fields || {});
const own_filters_text = computed(() =>
	describe_filters(
		(own_spec.value?.filters || []).filter((f, k) => k !== own_date.value?.index),
		{
			__,
			apart: result.value?.in_each_currency?.filters || [],
			// the chart's own fields by their labels, a Check's 1 as Yes (critic 5 A-4)
			label_of: (f) => filter_fields.value[f]?.label || humanize(f),
			field_of: (f) => filter_fields.value[f] || null,
			...value_formats(host),
		}
	)
);
// a Number over time reads its last period: the card says that one ("Nov 2026 (to date)"), and
// still says when the dashboard's period did not reach it (U4)
const figure_period = computed(() => {
	// one that failed or was refused says the period it would read, from its spec (U10): never
	// its range in place of the period its loaded self says (ticket 162's #12)
	if (["failed", "refused"].includes(state.value) && is_number.value && !props.timespan)
		return period_of_spec(own_spec.value?.time, {
			today: today(host.timezone),
			first_day: host.first_day_of_the_week,
			locale: host.locale,
			__,
		});
	const p =
		["number", "empty"].includes(state.value) && is_number.value && figures.value?.period;
	if (!p) return "";
	if (props.timespan && skipped.value.includes("(date)"))
		return __("{0}, not the dashboard's period", [p]);
	// under the bar's calendar period it reads that period whole: said in the bar's words, as its
	// neighbours say it ("This year", not "2026 (to date)"; grammar U10, ticket 162's #10)
	const bar = props.timespan ? range_of(props.timespan) : null;
	if (bar?.calendar && bar.unit === result.value?.covers?.interval) return "";
	return p;
});
// the same, each with its fieldname, so an empty state names only those the server says emptied
// it (`why.by`); the date filter said as the period is "period" there
const own_filters_keyed = computed(() =>
	(own_spec.value?.filters || []).flatMap((f, k) =>
		k === own_date.value?.index
			? []
			: describe_filters([f], {
					__,
					apart: result.value?.in_each_currency?.filters || [],
					label_of: (x) => filter_fields.value[x]?.label || humanize(x),
					field_of: (x) => filter_fields.value[x] || null,
					...value_formats(host),
			  }).map((words) => [Array.isArray(f) ? f[0] : f?.any?.[0]?.[0] ?? null, words])
	)
);
// a value of the bar as its button says it: the subtitle names it alone ("Kaveri Traders", U6);
// an empty state's words name its filter too ("Territory United States"), as the button does (D1)
function value_of_bar(value, key) {
	if (is_period(value)) return period_label(value, { __, locale: host.locale });
	const dataset = titled_dataset(props.filters.find((f) => f.fieldname === key));
	if (!dataset) return value_words(value, __);
	return value_words(
		values_of(value).map((v) => title_of(dataset, v)),
		__
	);
}
function bar_words(key, value) {
	return `${__(filter_labels.value[key] || key)} ${value_of_bar(value, key)}`;
}
// the card's period and what the bar did not reach, nothing else: the bar says its own values, and
// the description, the days, the currency and the card's own filters are behind the info mark
// what the bar did not reach, nothing else unasked: the card's period, like its description,
// days, currency and own filters, is its ⓘ's (choice 39 A draws a card at rest with none)
const subtitle = computed(() => card_subtitle({ notes: notes.value, __ }));
const humanize = (fieldname) => field_words(fieldname, __);
const when_words = () => ({ today: today(host.timezone), locale: host.locale });
const as_of = computed(() => card_as_of(result.value?.dataset_reads, __, when_words()));
// a failed refresh, said to a System Manager alone (the server says why to no one else)
const refresh_failed = computed(() =>
	failed_refresh(result.value?.dataset_reads, __, when_words())
);
const refreshing = ref(false);
let closed = false;
onBeforeUnmount(() => (closed = true));
async function refresh_now() {
	refreshing.value = true;
	try {
		await refresh_and_wait(call, refresh_failed.value.dataset, { alive: () => !closed });
		if (!closed) load();
	} catch (e) {
		host.notify?.(error_text(e), "red");
	} finally {
		refreshing.value = false;
	}
}

const is_number = computed(() => chart_type.value === "Number");
const is_list = computed(() => chart_type.value === "List");
const figures = computed(() =>
	result.value
		? number_figures(result.value.columns, result.value.rows, {
				partial: result.value.partial,
				covers: result.value.covers,
				compare: result.value.compare,
				locale: host.locale,
				__,
		  })
		: null
);

// what is drawn: a state, the number, or the chart
const state = computed(() => {
	if (error.value) return error.value.permission ? "refused" : "failed";
	if (refusal.value && !data.value) return "currencies";
	if (ex.value && !live_spec.value) return rows_mode.value ? "rows" : "pick";
	if (!result.value) return "loading";
	// a count of 0, a sum of no rows, a series of empty periods: no rows, one state for each (T3)
	if (is_list.value) return result.value.rows.length ? "list" : "empty";
	if (!has_values(result.value.columns, result.value.rows)) return "empty";
	// a number over time whose last period has nothing, though others have: that period is empty
	if (is_number.value && !figures.value?.figures.length) return "empty";
	return is_number.value ? "number" : "chart";
});
// no rows: what left nothing, with the one control to change named (T3)
// the bar's filters that reached the card and narrow it: one the card's own filter implies is
// said, and offered, once, as the card's own (critic 4 #11)
const reached_filters = computed(() => {
	// a filter that reached some of the card's values reached the card: its value is said
	const missed = new Set(notes.value.filter((n) => !n.part).map((n) => n.key));
	const own = own_spec.value?.filters || [];
	const held = data.value?.run?.record_as_filters || {};
	const ran = Object.fromEntries((data.value?.run?.filters || []).map((f) => [f[0], f[1]]));
	return Object.entries(props.values)
		.filter(([k, v]) => values_of(v).length && !missed.has(k))
		.filter(([k, v]) => !implied_by_own(k, values_of(v), own, held, ran[k]));
});
const period_reaches = computed(
	() => Boolean(props.timespan) && !skipped.value.includes("(date)")
);
// the DocType the card reads, in the plural, for the words of its empty state
const many = computed(() => {
	const r = result.value || {};
	const names = new Set(
		[
			r.empty?.doctype,
			r.doctype,
			...Object.values(r.drill || {}).map((d) => d.doctype),
		].filter(Boolean)
	);
	// over several DocTypes, each named ("Quotations, Sales Orders or Sales Invoices")
	return many_of(r.empty?.doctypes || [...names], __, host.locale);
});
// the bar's value the reader's User Permissions allow alone ("Kaveri Traders" for Kaveri): a
// button to change it would change nothing (critic 6 #11)
function pinned(key, value) {
	const doctype = props.filters.find((f) => f.fieldname === key)?.options;
	const only = (result.value?.limited_by || []).find((l) => l.doctype === doctype);
	const picked = values_of(value);
	return Boolean(
		only && only.count === 1 && picked.length === 1 && picked[0] === only.values?.[0]
	);
}
// the one empty state's words (empty_words.js); a number's own: the period it read named when it
// is the cause (number_empty)
const empty = computed(() => {
	const why = result.value?.empty || null;
	// a date filter said as the card's period is its period there too
	const date = own_date.value && own_spec.value?.filters?.[own_date.value.index]?.[0];
	const args = {
		why:
			date && why?.by ? { ...why, by: why.by.map((k) => (k === date ? "period" : k)) } : why,
		many: many.value,
		title: title.value,
		period: period_reaches.value
			? period_label(props.timespan, { __, locale: host.locale })
			: "",
		period_reaches: period_reaches.value,
		own_period: own_spec.value?.time?.range
			? read_label(own_spec.value.time.range, result.value?.covers, {
					__,
					locale: host.locale,
			  })
			: own_date_words.value,
		own: own_filters_keyed.value,
		reached: reached_filters.value.map(([k, v]) => [
			k,
			__(filter_labels.value[k] || k),
			bar_words(k, v),
			pinned(k, v),
		]),
	};
	return is_number.value && figures.value
		? number_empty({ result: result.value, number: figures.value, ...args }, __)
		: empty_words(args, __);
});
// a value that does not add up over a grouping says why, never a sum of each group's
const empty_message = computed(() => figures.value?.refused || empty.value.message);
const empty_actions = computed(() =>
	props.editing || figures.value?.refused ? [] : empty.value.actions
);
// a number's states are the number card's own, compact at a quarter of the row (T5, T6)
const on_number_card = computed(
	() =>
		is_number.value &&
		["number", "loading", "failed", "refused", "empty"].includes(state.value)
);
// a table or a list shows its first ten rows whole before it scrolls inside the card, with its
// head, a total of two currencies, foot and note: a Top 10 reads at a glance (critic 6 #12). Fewer
// rows, the card is no shorter than 380px, as before.
const TABLE_ROW = 41;
const table_height = computed(() => {
	if (!["Table", "List"].includes(chart_type.value)) return 0;
	const rows = result.value?.rows?.length || 0;
	return Math.max(380, 270 + Math.min(rows, 10) * TABLE_ROW);
});
const height_class = computed(() =>
	// numbers in a row stand level: the row's height, whether or not a card has its change line or
	// a longer message
	["Table", "List"].includes(chart_type.value)
		? ""
		: is_number.value
		? "h-full min-h-[136px]"
		: "h-[280px]"
);

// -- the ⋯

function on_point_click(point) {
	if (props.editing || !data.value?.spec) return;
	emit("drill", {
		spec: data.value.spec,
		run: data.value.rows_run || null,
		point,
		columns: data.value.result?.columns || [],
		title: title.value,
		subtitle: subtitle.value,
		// the column its maker opens a figure by (R493)
		drill_by: options.value?.drill_by || null,
	});
}

// a Number's figure: its period's rows, and of a figure kept apart (a currency), its own group's
function open_figure(group) {
	const time = figures.value?.bucket;
	if (time == null && !group) return on_point_click(null);
	on_point_click({ ...(time != null && { time }), ...(group && { group }) });
}

function download() {
	const r = result.value;
	if (!r) return;
	// a status and a Check in words, as the card says them (csv.js, critic 7 #9); a table read
	// across, as it is drawn
	const lines = export_lines(chart_type.value, options.value, r.columns, r.rows, {
		locale: host.locale,
		__,
		not_filtered: not_filtered(r),
	});
	const blob = new Blob([lines.join("\n")], { type: "text/csv" });
	const a = document.createElement("a");
	a.href = URL.createObjectURL(blob);
	a.download = `${title.value || "chart"}.csv`;
	a.click();
	setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}

// in Edit a card is the panel's: its ⋯ has Open in Explore, which asks to save first, and Width,
// the right edge's drag by keyboard and without selecting the card first (critic 5 #5)
const WIDTH_WORDS = { Quarter: "Quarter", Third: "Third", Half: "Half", Full: "Full" };
const menu = computed(() =>
	props.editing
		? [
				full_menu.value[0],
				{
					label: __("Width"),
					icon: "lucide-move-horizontal",
					submenu: WIDTHS.map((w) => ({
						label: __(WIDTH_WORDS[w]),
						selected: (props.item.width || "Half") === w,
						onClick: () => emit("width", w),
					})),
				},
				...(props.resettable
					? [
							{
								label: __("Reset this card"),
								icon: "lucide-rotate-ccw",
								onClick: () => emit("reset"),
							},
					  ]
					: []),
		  ]
		: full_menu.value
);
const full_menu = computed(() => [
	{
		// as the card shows it: with the dashboard's filters and dates
		label: __("Open in Explore"),
		icon: "lucide-compass",
		onClick: () => emit("explore", data.value?.spec || null, record_words.value),
	},
	// a list is its rows already
	...(is_list.value
		? []
		: [
				{
					label: __("View rows"),
					icon: "lucide-list",
					onClick: () => on_point_click(null),
					disabled: !data.value?.spec,
				},
		  ]),
	{ label: __("Download"), icon: "lucide-download", onClick: download, disabled: !result.value },
]);

function on_click(event) {
	if (!props.editing) return;
	event.stopPropagation();
	emit("select");
}
function on_state_action(key) {
	if (key === "retry") load();
	else if (key === "period") emit("open_filter", "timespan");
	else if (key.startsWith("filter:")) emit("open_filter", key.slice("filter:".length));
	else if (key === "explore") full_menu.value[0].onClick();
	else if (key === "open" && error.value?.open) go(host, error.value.open.href);
}
// a failed card's buttons: Retry, and the way to what failed
const failed_actions = computed(() => (error.value?.open ? error.value.actions : null));

// a number in a row of numbers puts its figure on the row's line (grid_rows.js): measured again
// whenever the card's size changes, as when its figures, subtitle or width do
const root = ref(null);
const sizes = new ResizeObserver(() => level_figures(root.value?.parentElement?.parentElement));
// the card's own box is the row's height: its figure and its head are watched for their own
function watch_sizes() {
	if (!root.value) return;
	sizes.observe(root.value);
	for (const el of root.value.querySelectorAll("[data-number-open], [data-slot=chart-header]"))
		sizes.observe(el);
}
onMounted(watch_sizes);
onUpdated(watch_sizes);
onBeforeUnmount(() => {
	sizes.disconnect();
	level_figures(root.value?.parentElement?.parentElement);
});

const FRAME = "rounded-4 border bg-surface-elevation-2";
// half the frame's top padding goes inside the chart's ChartCard, which clips what overflows it:
// a header's 28px buttons in its 21px line keep their whole focus ring (critic 6 #24)
const INSET = "[&>[data-slot=chart-container]]:pt-1.5 [&_[data-slot=chart-card]]:pt-1.5";
</script>

<template>
	<div
		ref="root"
		class="relative h-full min-w-0"
		:class="editing ? 'cursor-pointer' : ''"
		:data-card="item.chart || item._key"
		:data-card-state="is_chart ? state : 'text'"
		@click="on_click"
	>
		<template v-if="is_chart">
			<div
				:class="[
					on_number_card ? 'rounded-4' : `${FRAME} px-4 pb-3 pt-1.5 ${INSET}`,
					selected
						? 'border-outline-gray-4 ring-1 ring-outline-gray-4'
						: 'border-outline-gray-1',
					table_height ? '' : height_class || 'h-full',
				]"
				class="flex min-w-0 flex-col"
				:style="table_height ? { height: `${table_height}px` } : undefined"
			>
				<NumberCard
					v-if="on_number_card"
					class="flex-1"
					:class="selected ? '!border-outline-gray-4' : ''"
					:title="title"
					:subtitle="subtitle"
					:figures="figures?.figures || []"
					:delta="figures?.delta || null"
					:loading="state === 'loading'"
					:error="state === 'failed' ? error.detail ?? error.message : ''"
					:error_message="
						state === 'failed' && error.detail != null ? error.message : ''
					"
					:error_actions="
						state === 'failed' && error.open
							? failed_actions.filter((a) => a.key !== 'retry')
							: []
					"
					:retry="
						error?.retry !== false &&
						!(error?.open && !failed_actions.some((a) => a.key === 'retry'))
					"
					:refused="state === 'refused' ? error.message : ''"
					:locale="host.locale"
					:formats="host.number_formats || null"
					:opens="!editing && state === 'number' && Boolean(figures?.figures.length)"
					:empty="state === 'empty'"
					:empty_message="state === 'empty' ? empty_message : ''"
					:empty_actions="state === 'empty' ? empty_actions : []"
					data-card-number
					@action="on_state_action"
					@open="open_figure"
					@retry="on_state_action('retry')"
				>
					<template #title-suffix>
						<CardAbout
							:title="title"
							:chart="item.chart || ''"
							:made_from="made_from"
							:description="own_description"
							:parts="about_parts"
							:metric_names="metric_names"
							:notes="notes"
							:wrong="wrong"
						/>
					</template>
					<template #actions>
						<CardActions
							:title="title"
							:editing="editing"
							:loading="loading"
							:menu="menu"
							@grip="emit('grip')"
							@remove="emit('remove')"
						/>
					</template>
				</NumberCard>

				<!-- a number that would add two currencies, which no way reads apart: the compact refusal -->
				<ChartContainer
					v-else-if="state === 'currencies'"
					:title="title"
					:subtitle="subtitle"
					data-card-currencies
				>
					<template #title-suffix>
						<CardAbout
							:title="title"
							:chart="item.chart || ''"
							:made_from="made_from"
							:description="own_description"
							:parts="about_parts"
							:metric_names="metric_names"
							:notes="notes"
							:wrong="wrong"
						/>
					</template>
					<template #actions>
						<CardActions
							:title="title"
							:editing="editing"
							:loading="loading"
							:menu="editing ? menu : null"
							@grip="emit('grip')"
							@remove="emit('remove')"
						/>
					</template>
					<div class="flex h-full items-center">
						<CurrencyRefusal :refused="refusal" shape="card" />
					</div>
				</ChartContainer>

				<AnalyticsChart
					v-else-if="state === 'chart'"
					class="min-h-0 flex-1"
					:chart_type="chart_type"
					:columns="result.columns"
					:rows="result.rows"
					:partial="result.partial || null"
					:compare="result.compare || null"
					:totals="result.totals || null"
					:order="own_spec?.order_by || null"
					:range_end="result.covers?.end || null"
					:covers="result.covers || null"
					:limit="own_spec?.limit || null"
					:options="options"
					:title="title"
					:subtitle="subtitle"
					:card="false"
					:say_notes="false"
					:on-point-click="editing ? null : on_point_click"
					@drawn="(d) => (drawn_notes = d.notes || [])"
				>
					<template #title_suffix>
						<CardAbout
							:title="title"
							:chart="item.chart || ''"
							:made_from="made_from"
							:description="own_description"
							:parts="about_parts"
							:metric_names="metric_names"
							:notes="notes"
							:wrong="wrong"
						/>
					</template>
					<template #actions>
						<CardActions
							:title="title"
							:editing="editing"
							:loading="loading"
							:menu="menu"
							@grip="emit('grip')"
							@remove="emit('remove')"
						/>
					</template>
				</AnalyticsChart>

				<ChartContainer
					v-else-if="state === 'list'"
					:title="title"
					:subtitle="subtitle"
					data-card-list
				>
					<template #title-suffix>
						<CardAbout
							:title="title"
							:chart="item.chart || ''"
							:made_from="made_from"
							:description="own_description"
							:parts="about_parts"
							:metric_names="metric_names"
							:notes="notes"
							:wrong="wrong"
						/>
					</template>
					<template #actions>
						<CardActions
							:title="title"
							:editing="editing"
							:loading="loading"
							:menu="menu"
							@grip="emit('grip')"
							@remove="emit('remove')"
						/>
					</template>
					<ResultView
						class="h-full"
						:columns="result.columns"
						:rows="result.rows"
						:total="result.total"
						:total_capped="Boolean(result.total_capped)"
						:doctype="editing ? null : result.doctype"
						:more_loading="more_loading"
						:pages="true"
						surface="card"
						:framed="false"
						@more="more_rows"
					/>
				</ChartContainer>

				<ResultState
					v-else
					shape="card"
					:card="false"
					:kind="
						state === 'pick' || state === 'rows'
							? 'empty'
							: state === 'chart' || state === 'number' || state === 'list'
							? 'loading'
							: state
					"
					:title="title"
					:subtitle="state === 'refused' ? '' : subtitle"
					:message="
						state === 'refused'
							? error.message
							: state === 'pick'
							? __('Pick a value in the panel')
							: state === 'rows'
							? __(
									'This lists rows: pick a value or a Group By to put it on a dashboard'
							  )
							: state === 'empty'
							? empty_message
							: state === 'failed' && error.detail != null
							? error.message
							: ''
					"
					:detail="state === 'failed' ? error.detail ?? error.message : ''"
					:actions="
						state === 'empty'
							? empty_actions
							: state === 'failed' && error?.open
							? failed_actions
							: state === 'failed' && error?.retry === false
							? []
							: null
					"
					:class="is_number ? 'min-h-[100px]' : ''"
					@action="on_state_action"
				>
					<template #title-suffix>
						<CardAbout
							:title="title"
							:chart="item.chart || ''"
							:made_from="made_from"
							:description="own_description"
							:parts="about_parts"
							:metric_names="metric_names"
							:notes="notes"
							:wrong="wrong"
						/>
					</template>
					<template #actions>
						<CardActions
							:title="title"
							:editing="editing"
							:loading="loading"
							:menu="state === 'empty' || editing ? menu : null"
							@grip="emit('grip')"
							@remove="emit('remove')"
						/>
					</template>
				</ResultState>
				<!-- a Stored Dataset's refresh that failed, for a System Manager: its rows are older -->
				<div
					v-if="refresh_failed && !stale"
					class="flex shrink-0 items-center gap-2 pt-2 text-p-sm text-ink-gray-6"
					:class="on_number_card ? 'px-1' : ''"
					role="alert"
					:title="refresh_failed.why"
					data-card-refresh-failed
				>
					<span
						class="lucide-triangle-alert size-4 shrink-0 text-ink-amber-6"
						aria-hidden="true"
					/>
					<span class="min-w-0 flex-1 truncate">{{ refresh_failed.short }}</span>
					<Button
						size="sm"
						variant="subtle"
						icon-left="lucide-refresh-cw"
						:label="refreshing ? __('Refreshing…') : __('Refresh now')"
						:loading="refreshing"
						@click="refresh_now"
					/>
				</div>
				<!-- what is wrong now with what it shows, in short: its ⓘ, amber, says it whole -->
				<div
					v-if="faults.length && !stale && !refresh_failed"
					class="flex shrink-0 items-center gap-2 pt-2 text-p-sm text-ink-gray-6"
					:class="on_number_card ? 'px-1' : ''"
					role="status"
					:title="faults.map((f) => f.text).join(' · ')"
					data-card-wrong
				>
					<span
						class="lucide-triangle-alert size-4 shrink-0 text-ink-amber-6"
						aria-hidden="true"
					/>
					<span class="min-w-0 flex-1 truncate">{{
						faults.map((f) => f.short).join(" · ")
					}}</span>
				</div>
				<!-- a Refresh that failed: the card keeps what it showed and says when that was from -->
				<div
					v-if="stale"
					class="flex shrink-0 items-center gap-2 pt-2 text-p-sm text-ink-gray-6"
					:class="on_number_card ? 'px-1' : ''"
					role="alert"
					:title="`${stale.text}. ${stale.description}`"
					data-card-stale
				>
					<span
						class="lucide-triangle-alert size-4 shrink-0 text-ink-amber-6"
						aria-hidden="true"
					/>
					<span class="min-w-0 flex-1 truncate">{{ stale.short }}</span>
					<Button
						size="sm"
						variant="subtle"
						icon-left="lucide-rotate-cw"
						:label="__('Retry')"
						@click="load"
					/>
				</div>
			</div>
		</template>

		<div
			v-else
			:class="[
				FRAME,
				selected
					? 'border-outline-gray-4 ring-1 ring-outline-gray-4'
					: 'border-outline-gray-1',
			]"
			class="flex h-full items-start gap-1 px-4 py-3"
		>
			<Textarea
				v-if="selected && !fixed_text"
				class="flex-1"
				:model-value="item.text"
				:rows="3"
				:placeholder="__('Text')"
				@update:model-value="(text) => emit('text', text)"
				@click.stop
			/>
			<p
				v-else
				class="flex-1 whitespace-pre-line text-p-base text-ink-gray-7"
				data-card-text
			>
				{{ item.text }}
			</p>
			<template v-if="editing">
				<span
					class="lucide-grip-vertical mt-1.5 size-4 shrink-0 cursor-grab text-ink-gray-4"
					:title="__('Drag to move')"
					data-grip
					@pointerdown="emit('grip')"
				/>
				<Button
					variant="ghost"
					size="sm"
					icon="lucide-x"
					:tooltip="__('Remove from dashboard')"
					:aria-label="__('Remove the text from the dashboard')"
					data-card-remove
					@click.stop="emit('remove')"
				/>
			</template>
		</div>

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
