<script setup>
// Explore: the chart card over the result list, and the panel on the right (grammar S4): Source,
// Filters, Group By, Values (and Columns, for a list of rows) on Data; the chart's options on Chart.
// The panel comes first in the page's order, so Tab reaches it before the list's rows; it is drawn
// on the right. With nothing chosen the page asks what to explore and holds the source picker (T1).
// The state and the calls are use_explore.js; each section is its own file.
//
// Mounted by the Insights page (frappe/analytics/page/insights) for /desk/insights/explore.
import { computed, onBeforeUnmount, onMounted, provide, ref, watch } from "vue";
import { Alert, Button, call } from "frappe-ui";
import { useHost } from "@framework/ui/island";
import { translate as __ } from "@framework/ui/utils";
import { clock_text, error_text, is_changed_since } from "../errors.js";

import AnalyticsChart from "../chart/chart.vue";
import { convert_words, reading_words } from "../chart/chart_config.js";
import {
	currency_line,
	not_filtered,
	period_dates,
	result_about,
	result_faults,
} from "../chart/about_lines.js";
import ChartTab from "../builder_shell/chart_tab.vue";
import { types_of, why_not_of } from "../builder_shell/chart_options.js";
import CurrencyRefusal from "../builder_shell/currency_refusal.vue";
import { source_level } from "../builder_shell/levels.js";
import NumberCard from "../builder_shell/number_card.vue";
import { has_values, number_figures } from "../builder_shell/number_figures.js";
import PanelTabs from "../builder_shell/panel_tabs.vue";
import { from_words, period_words } from "../builder_shell/periods.js";
import ResultState from "../builder_shell/result_state.vue";
import StepPicker from "../builder_shell/step_picker.vue";
import DiscardDialog from "../discard_dialog.vue";
import { ask_before_leaving, pending_question } from "../leave_guard.js";
import {
	chart_href,
	dashboard_href,
	dataset_href,
	explore_href,
	go,
	metric_target,
	refused_detail,
	refused_go,
	refused_ways,
} from "../explore_link.js";
import { chart_menu, chart_permissions, duplicate_chart } from "../chart_actions.js";
import { standard_note } from "../standard.js";
import ChartDialogs from "../chart_dialogs.vue";
import ShipDialog from "../ship_dialog.vue";
import { card_period, describe_filters, has_day_filter } from "../dashboard/card_filters.js";
import { empty_words, many_of, number_empty as empty_number } from "../empty_words.js";
import { filter_item_selector } from "./open_states.js";
import { value_formats } from "../builder_shell/result_format.js";
import { report_view_href, rows_counted } from "../report_view.js";
import About from "./about.vue";
import AddToDashboard from "./add_to_dashboard.vue";
import { card_width } from "../dashboard/grid_rows.js";
import FixedChart from "./fixed_chart.vue";
import { made_from_steps } from "./made_from.js";
import ResultView from "./result_view.vue";
import SaveDialog from "./save_dialog.vue";
import SaveDatasetDialog from "./save_dataset_dialog.vue";
import StepSections from "./step_sections.vue";
import { head_options } from "./head_menu.js";
import { export_lines } from "../csv.js";
import {
	head_sorted,
	orderable_groups,
	other_refusal,
	show_change,
	show_key,
	show_level,
	show_words,
} from "./order.js";
import PickerPopover from "../builder_shell/picker_popover.vue";
import {
	cannot_save,
	offers_next,
	orders_of,
	other_after,
	plural,
	reads_groups,
	spec_filters,
	takes_show,
} from "./state.js";
import { use_explore } from "./use_explore.js";
import { failure_actions, read_failure } from "../data_source/words.js";
import { failed_refresh, rows_from } from "../dataset/stored_words.js";
import { today } from "../dates.js";

const props = defineProps({
	route: { type: Array, default: () => [] },
	query: { type: Object, default: () => ({}) },
});
const emit = defineEmits(["title", "actions"]);

const host = useHost();
const ex = use_explore(props);
provide("explore", ex);
const { step, current_mode, result, rows, shown_result, shown_rows } = ex;
// why this result is not saved as a chart, said where Save is pressed; empty when it can be
const save_blocked = computed(() => cannot_save(ex.steps.value, ex.at.value, __));
function unless_blocked(save) {
	return () => {
		if (save_blocked.value) ex.note.value = { text: save_blocked.value };
		else save();
	};
}

const tab = ref("Data");
const panel_open = ref(true);
const save_open = ref(false);
// not grouped, the first step's rows are saved as a list (grammar L1)
const save_as = computed(() =>
	ex.at.value === 0 && ex.current_mode.value === "rows"
		? __("Save as list")
		: __("Save as Chart")
);
const fixed_el = ref(null);

// -- a saved chart: About and Add to Dashboard open under their buttons in the page head

const chart_ref = ex.chart_ref;
const about_at = ref(null);
const add_at = ref(null);
// a click on the head's button that closed its own menu does not open it again
let closed = { at: 0, what: null };
const menus = { about: about_at, add: add_at };
function toggle_menu(what, el) {
	if (closed.what === what && performance.now() - closed.at < 300) return;
	menus[what].value = menus[what].value ? null : el;
}
function menu_closed(what) {
	menus[what].value = null;
	closed = { at: performance.now(), what };
}
const made_from = computed(() =>
	ex.fixed.value ? fixed_el.value?.made_from || [] : made_from_steps(ex.steps.value, __)
);

// what the chart drew: a chart that could not be drawn is a table, which the rows already are
const drawn = ref(null);
const drawn_as_table = computed(
	() => drawn.value?.type === "table" && ex.chart_type.value !== "Table" && !number_card.value
);
// one name for the chart (critic 125 #36): the Chart tab's Title shows what Save as Chart offers
const offered_title = computed(
	() => ex.chart_options.value.title || chart_ref.value?.title || ex.save_title.value
);
async function save_chart() {
	const c = chart_ref.value;
	if (!c?.can_write) {
		save_open.value = true;
		return;
	}
	try {
		// a title typed in the Chart tab renames it: a chart has one name
		await ex.save({ title: ex.chart_options.value.title || c.title || c.name, chart: c.name });
		host.notify?.(__("Saved"), "green");
	} catch (e) {
		if (!is_changed_since(e)) return host.notify?.(error_text(e, __), "red");
		// as a form's save: the changes stay, and Reload reads the chart again once they may go
		ex.note.value = {
			theme: "amber",
			text: __("This chart has been modified after you opened it"),
			description: __("Your changes are not saved. Reload to see the latest."),
			action: { label: __("Reload"), onClick: reload_chart },
		};
	}
}
async function reload_chart() {
	if (ex.changed.value && !(await discard_question.ask())) return;
	ex.discard();
	ex.reopen();
}
// where the chart went, with a way there; the person stays on the chart
function added(name) {
	ex.note.value = {
		theme: "green",
		text: __("{0} is on {1}", [chart_ref.value?.title || "", name]),
		action: { label: __("Open {0}", [name]), onClick: () => go(host, dashboard_href(name)) },
	};
}
// a new chart opens as itself: the title in the head, About, Add to Dashboard. Made from an
// unsaved query, it takes that address's place, as a saved new form does; a copy of a saved chart
// is a step Back can undo.
function saved({ charts }) {
	go(host, chart_href(charts[0]), { replace: !chart_ref.value });
}

// -- the chart card: a grouped result or a number, unless the person hid it

const chart_hidden = computed(() => Boolean(step.value?.chart_hidden));
// a later step that only filters draws its rows as the step before drew its result
const rows_chart = computed(() => ex.rows_chart.value);
const has_chart = computed(
	() =>
		(current_mode.value !== "rows" || Boolean(rows_chart.value)) &&
		ex.chart_type.value !== "Table" &&
		!ex.error.value &&
		!ex.refused.value
);
// nothing to draw (no rows, a count of 0, every period empty): the result list below says so
// once, with the filters that left nothing (T3); no card, no axis, no "0" beside it
const show_chart = computed(
	() =>
		has_chart.value &&
		!chart_hidden.value &&
		// a Number with no data is still a number's card, saying why (critic 5 A-5)
		(table_state.value !== "empty" || Boolean(number_card.value)) &&
		(number_loading.value ||
			(current_mode.value === "number"
				? Boolean(result.value)
				: Boolean(rows_chart.value?.rows?.length || result.value?.rows?.length)))
);
// a Number is one card, as a dashboard draws it: its values side by side, a figure per currency
// or company where a group keeps them apart, and of its last period where it is grouped by its date
// a Number is one card whatever the step groups by, in either order of clicks (critic 6 #10): a
// figure per currency or company where a group keeps them apart, its last period where it is
// grouped by its date, and over any other grouping what every group adds up to, said under it, or
// refused in words where the value does not add up (`number_figures`)
const one_figure = computed(() => current_mode.value !== "rows");
// a result that shows as a number's card while it loads or fails: a Funnel is a chart of its values
const as_number = computed(
	() =>
		(current_mode.value === "number" && ex.chart_type.value !== "Funnel") ||
		ex.chart_type.value === "Number"
);
const number_like = computed(() => ex.chart_type.value === "Number" && one_figure.value);
// what is wrong now with the result on screen, whatever shows under it (a number, a chart, a Table,
// a list or nothing): the one thing said unasked, in one amber line over it, and the head's ⓘ
// turns amber (choice 39 A). What the reader's permissions narrow is About's (quiet screens 2)
const faults = computed(() => {
	const r = result.value || rows.value;
	const out = result_faults(r, { __, locale: host.locale });
	const failed = failed_refresh(r?.dataset_reads, __, {
		today: today(host.timezone),
		locale: host.locale,
	});
	if (failed)
		out.push({
			key: "refresh",
			label: __("Refresh"),
			text: `${failed.short}. ${failed.why}`,
			short: failed.short,
		});
	return out;
});
const wrong_now = computed(() =>
	ex.fixed.value
		? Boolean(fixed_el.value?.wrong_now)
		: Boolean(ex.stale.value || faults.value.length || ex.refused.value)
);
// when the result on screen was read, for About's "Read" where no stored rows say it
const read_at = ref(null);
watch(
	() => result.value || rows.value,
	(r) => (read_at.value = r ? new Date() : null)
);
// a number's first load: NumberCard's own placeholder, not a table's (T4)
const number_loading = computed(
	() =>
		!result.value &&
		ex.loading.value &&
		!ex.error.value &&
		!chart_hidden.value &&
		current_mode.value !== "rows" &&
		as_number.value
);
const number_card = computed(() => {
	if (number_loading.value) return { figures: [], delta: null, loading: true };
	const r = result.value;
	if (!r || !number_like.value) return null;
	const n = number_figures(r.columns, r.rows, {
		partial: r.partial,
		covers: r.covers,
		compare: r.compare,
		locale: host.locale,
		__,
	});
	// a count of 0 over no rows is no data, as a dashboard's card reads it: its empty state, never
	// a "0" (T3, critic 5 A-5)
	return has_values(r.columns, r.rows) ? n : { ...n, figures: [], delta: null };
});
// a number with nothing to show says why, as its dashboard card does: its last period empty while
// those before are not ("No Sales Invoices yet this month"), or no row of its DocType at all;
// any other no rows is the table's own words (critic 5 #1)
const number_empty = computed(() => {
	const r = result.value;
	const n = number_card.value;
	if (!r || !n || n.figures.length) return { message: "", actions: [] };
	// a value that does not add up over a grouping: why, never a sum of each group's
	if (n.refused) return { message: n.refused, actions: [] };
	// the one empty state's words, with a button for each filter that left nothing (critic 6 #11)
	return empty_number({ result: r, number: n, ...empty_cause.value }, __);
});
// what a page's empty result names, and which of its items each button opens (empty_words.js)
const empty_cause = computed(() => {
	const range = ex.steps.value[0]?.range;
	return {
		where: "page",
		many: many.value,
		// the value whose own conditions left nothing, by its name: never the page's "Explore"
		title: current_mode.value === "rows" ? "" : ex.labels.value[0] || "",
		own_period: range
			? from_words(
					period_words(range, { __, locale: host.locale, day: value_formats(host).day }),
					range,
					result.value?.covers,
					{ __, day: value_formats(host).day }
			  )
			: "",
		own: own_keyed.value,
		// "<step>:<fieldname>", a filter's item in that step's Filters (table_action)
		own_keys: ex.steps.value
			.slice(0, ex.at.value + 1)
			.flatMap((s, i) =>
				[...new Set((s.filters || []).map((f) => f[0]))].map((f) => [
					`${i}:${f}`,
					ex.label_of(i, f),
				])
			),
		limited: Boolean((result.value || rows.value)?.limited_by?.length),
	};
});
// the result says its period and its own filters under its title, as a dashboard's card does
// (U4): its description first, the period unless the Chart tab turns that line off, a filter
// always. One line over the result, whatever shows under it: a chart, a number, a table, a list
// or no data, so none of them can leave it out.
// a later step works on the first step's rows: the filters are every step's, in their order
const step_filters = computed(() =>
	ex.steps.value.slice(0, ex.at.value + 1).map((s) => spec_filters(s.filters, s.joins))
);
// each in the one way a condition is said, a Check's 1 as Yes (critic 5 A-4)
const own_conditions = computed(() =>
	step_filters.value.flatMap((f, i) => {
		const fields = ex.view(i).fields.value || [];
		return describe_filters(f, {
			__,
			apart: ex.in_each_currency.value.filters || [],
			label_of: (x) => ex.label_of(i, x),
			field_of: (x) => fields.find((d) => d.fieldname === x) || null,
			...value_formats(host),
		});
	})
);
// the same, each with its fieldname, so an empty result names only those the server says
// emptied it (`why.by`, critic 7 #6)
const own_keyed = computed(() =>
	step_filters.value.flatMap((list, i) => {
		const fields = ex.view(i).fields.value || [];
		return list.flatMap((f) =>
			describe_filters([f], {
				__,
				apart: ex.in_each_currency.value.filters || [],
				label_of: (x) => ex.label_of(i, x),
				field_of: (x) => fields.find((d) => d.fieldname === x) || null,
				...value_formats(host),
			}).map((words) => [Array.isArray(f) ? f[0] : f?.any?.[0]?.[0] ?? null, words])
		);
	})
);
// the engine takes the first N of each currency the result keeps apart (critic 5 A-12)
const each_currency = computed(() => ex.ranks_each_currency.value);
// its description, behind the head's ⓘ (choice 39 A): the period and its dates, its own
// filters, its currency and rate, the first N it shows, how fresh it is, what the reader's
// permissions narrow, and what is wrong now first
const about_parts = computed(() => {
	const range = ex.steps.value[0]?.range;
	const r = result.value || rows.value;
	const day = value_formats(host).day;
	// its words alone: `period_dates` adds the days it covers, as a card's About says them
	const period = range
		? period_words(range, { __, locale: host.locale, day })
		: step_filters.value.some(has_day_filter)
		? ""
		: __("Any time");
	const live = clock_text(read_at.value, {
		time_zone: host.timezone,
		format: host.format,
	}).replace(/^(\d{1,2}:\d{2}):\d{2}/, "$1");
	return {
		// a Number's figure names its own period, as its card does (S6)
		period: card_period({
			figure: number_card.value?.period || "",
			range:
				period &&
				period_dates(period, r?.covers, day, __) +
					reading_words(result.value?.columns || [], { __ }),
		}),
		filters: own_conditions.value,
		currency: currency_line(convert_words(result.value?.convert, { __ }, { why_said: true })),
		shows: shown_after.value,
		read: table.value?.read_from || (live ? __("Live, at {0}", [live]) : ""),
		// what it cannot draw as set, or shows as a table, and why: no fault (choice 39 A)
		notes: [
			...(drawn.value?.notes || []),
			...result_about(r, { __ }),
			...(number_card.value?.notes || []),
		],
		faults: [
			...(ex.stale.value
				? [{ key: "stale", label: __("Refresh"), text: ex.stale.value.text }]
				: []),
			...faults.value,
		],
	};
});
const metric_names = computed(() =>
	ex.steps.value.flatMap((s) =>
		(s.numbers || []).filter((n) => n.kind === "saved").map((n) => n.name)
	)
);
// the first N the result shows, in Show's words (`show_words`, ticket 151): a grouped step's own,
// and a filter step's, taken from the groups its filter keeps and said after it (critic 5 A-1).
// The line says them wherever Show does, a step whose filter went too (critic 6 #5)
const shown_after = computed(() => {
	const all = ex.steps.value;
	const i = all.indexOf(step.value);
	const s = step.value;
	const own =
		current_mode.value === "grouped" && Boolean(s?.limit) && !s.group.some((g) => g.interval);
	const k = takes_show(all, i) ? i - 1 : own ? i : -1;
	if (k < 0) return "";
	const shown = all[k];
	const v = ex.view(k);
	const labels = v.labels.value;
	const parts = {
		groups: orderable_groups(
			shown,
			(f) => ex.group_label(k, f),
			(f) => v.fields.value.find((x) => x.fieldname === f)
		),
		labels,
		names: labels.map((l, n) => [l, v.value_keys.value[n]]),
	};
	const no_other = Boolean(
		ex.result.value?.other_refused || (k < i && other_after(all, k, labels, __))
	);
	return show_words(shown, parts, __, { no_other, each_currency: each_currency.value });
});
// the title over that line: the Chart tab's, or the chart's, unless the page's head says it (a
// saved chart's name is the page's title, said once)
const result_title = computed(() => {
	const t = ex.chart_options.value.title || chart_ref.value?.title || "";
	return t === page_title.value ? "" : t;
});
// a Number names its figure by its value; the chart's title is the line over it
const number_title = computed(() => {
	const values = (result.value?.columns || []).filter((c) => c.kind === "metric");
	// before a result (a load or a failure), the value's own name, never what it counts
	const name =
		values.length === 1
			? values[0].label || values[0].name
			: !result.value && ex.labels.value.length === 1
			? ex.labels.value[0]
			: ex.counted.value;
	return [page_title.value, result_title.value].includes(name) ? "" : name;
});
const chart_options = computed(() => {
	const { title, description, ...rest } = ex.chart_options.value;
	return rest;
});
// a list of rows is a table (L1): no chart type is offered, nor marked
const as_list = computed(() => current_mode.value === "rows" && !rows_chart.value);
// a later step that only filters draws the rows before it as their chart (`rows_chart`): any type
const type_mode = computed(() =>
	as_list.value ? "rows" : current_mode.value === "rows" ? "grouped" : current_mode.value
);
const types = computed(() => types_of(type_mode.value));
const types_why_not = computed(() => why_not_of(type_mode.value, __));
// a second grouping splits the series: bars can stack
const split = computed(
	() =>
		(shown_result.value?.columns || []).filter((c) => c.kind === "group" || c.kind === "time")
			.length > 1
);
// -- the table

const table = computed(() => {
	if (current_mode.value === "rows") {
		const r = shown_rows.value;
		return r
			? {
					columns: r.columns,
					rows: r.rows,
					total: r.total,
					total_capped: !!r.total_capped,
					read_from: rows_from(r.dataset_reads, __, {
						today: today(host.timezone),
						locale: host.locale,
					}),
			  }
			: null;
	}
	const r = shown_result.value;
	return r
		? {
				columns: r.columns,
				rows: r.rows,
				total: r.rows.length,
				partial: r.partial || null,
				read_from: rows_from(r.dataset_reads, __, {
					today: today(host.timezone),
					locale: host.locale,
				}),
		  }
		: null;
});
// the rows open their form; a child table's rows have none of their own
const records_of = computed(() =>
	current_mode.value === "rows" &&
	step.value?.source.type === "DocType" &&
	!step.value.source.parent_doctype
		? step.value.source.name
		: null
);
// the list's state: a first load draws the rows' shape; no rows names what left nothing (T3)
const table_state = computed(() => {
	if (ex.error.value) return ex.error_kind.value || "failed";
	if (!table.value) return "loading";
	if (ex.loading.value && !table.value.rows.length) return "loading";
	// a count of 0 or a series of empty periods is no data, as a dashboard's card reads it (T3)
	const { columns, rows } = table.value;
	return rows.length && (current_mode.value === "rows" || has_values(columns, rows))
		? "rows"
		: "empty";
});
// a Number that failed is the number card's own failed state where its placeholder was, not a
// table's across the page (critic 6 #28)
const number_failed = computed(
	() =>
		table_state.value === "failed" &&
		!result.value &&
		!chart_hidden.value &&
		current_mode.value !== "rows" &&
		as_number.value
);
// a result being replaced is dimmed while its change loads, never the old answer with no sign
// (T4, critic 6 #12); the dimming waits a moment, so a quick answer does not flicker. Load More
// adds rows to the same answer: its button says it loads.
const loading_more = ref(false);
watch(
	() => ex.loading.value,
	(v) => !v && (loading_more.value = false)
);
const replacing = computed(
	() => ex.loading.value && !loading_more.value && table_state.value !== "loading"
);
const dim = computed(() =>
	replacing.value
		? "pointer-events-none opacity-40 transition-opacity delay-150 duration-200"
		: ""
);
function load_more() {
	loading_more.value = true;
	ex.refresh({ more: true });
}
// a grouped result drawn as a Table is that table, as a card draws it: its total row and colour
// scale (the Chart tab's Table options) show where they are set, not only on a dashboard
const table_card = computed(
	() =>
		ex.chart_type.value === "Table" &&
		!["rows", "number"].includes(current_mode.value) &&
		table_state.value === "rows"
);
// what the shown step counts: a later step's are the groups of the step before, its customers,
// not the invoices (critic 4 F-1)
const many = computed(() => {
	// values over several DocTypes: no one of them is the one with no rows (critic 6 #5)
	if (current_mode.value !== "rows" && result.value?.empty?.doctypes?.length > 1)
		return many_of(result.value.empty.doctypes, __, host.locale);
	if (ex.counted.value) return ex.counted.value;
	const s = ex.steps.value[0]?.source;
	if (s?.type === "Dataset") return s.name;
	return s ? plural(__(s.name)) : __("rows");
});
const refused_parts = computed(() => Object.values(ex.refused_parts).flat());
// a value of the rows' document is added up on the document: Explore opens it there
const document_ways = computed(() =>
	ex.error_document.value
		? [
				{
					key: "document",
					label: __("Explore {0}", [__(ex.error_document.value)]),
					icon: "lucide-telescope",
				},
		  ]
		: []
);
// a Data Source that failed, or a Dataset too slow (choice 29 A): its own words, Retry, and for a
// System Manager the way to it; a reader, one neutral sentence with the chart's name
const source_failed = computed(() =>
	table_state.value === "failed" && ex.error_exc.value
		? read_failure(ex.error_exc.value, chart_ref.value?.title || __("The result"), __)
		: null
);
const failed_ways = computed(() =>
	failure_actions(source_failed.value, __).filter((a) => a.key !== "retry")
);
const table_words = computed(() => {
	if (source_failed.value)
		return {
			message: source_failed.value.message,
			detail: source_failed.value.detail,
			actions: failure_actions(source_failed.value, __),
		};
	// a failure: the one failed state's line over what failed (result_state.vue, critic 6 #28)
	if (table_state.value === "failed")
		return {
			detail: ex.error.value,
			actions: document_ways.value.length
				? document_ways.value
				: ex.error_retry.value
				? null
				: [],
		};
	// the items the reader may not read, each with a button that removes it (critic 8 #12)
	if (table_state.value === "refused")
		return {
			message: ex.error.value,
			actions: refused_parts.value.map((p, k) => ({
				key: `remove:${k}`,
				label: __("Remove {0}", [p.label]),
				icon: "lucide-x",
			})),
		};
	if (table_state.value !== "empty") return {};
	// the one empty state, as a number and a dashboard's card say it (empty_words.js, critic 6 #11)
	const shown = current_mode.value === "rows" ? ex.rows.value : result.value;
	return empty_words({ why: shown?.empty || null, ...empty_cause.value }, __);
});
// each head of the result is a menu (choice 18 C): the panel's own steps, on the step shown
const panel_ask = ref(null); // {kind: "filter", step, key, anchor}: a section opens its step
provide("panel_ask", panel_ask);

// -- Save as Dataset (R3): the result shown, from the ⋯ menu, or a step's from its line in the panel
const dataset_at = ref(null);
const dataset_spec = computed(() =>
	dataset_at.value === null ? null : ex.step_spec(dataset_at.value)
);
const dataset_title = computed(() =>
	dataset_at.value === ex.shown.value ? offered_title.value : ex.result_name(dataset_at.value)
);
provide("save_dataset", (i) => (dataset_at.value = i));
function dataset_saved(name) {
	ex.note.value = {
		theme: "green",
		text: __("{0} is saved as a Dataset", [name]),
		action: { label: __("Open {0}", [name]), onClick: () => go(host, dataset_href(name)) },
	};
}
// the step whose sort orders the table: after a filter on a grouped result, the grouped step's
// Order, which the rows keep and its item says (critic 4 F-1, critic 5 C-13)
const sorted_step = computed(() => {
	const i = ex.steps.value.indexOf(step.value);
	return reads_groups(ex.steps.value, i) ? ex.steps.value[i - 1] : step.value;
});
// a column head's sort puts its column first, the orders there were after it (ticket 230): the
// Order section shows them all, as the heads' arrows do
function sort_by_head(by, order) {
	const sorted = sorted_step.value;
	const v = ex.view(ex.steps.value.indexOf(sorted));
	const k = v.value_keys.value.indexOf(by);
	sorted.sort = head_sorted(sorted, by, order, k >= 0 ? [by, v.labels.value[k]] : [by]);
}
function head_menu(c) {
	const s = step.value;
	if (!s || !c) return null;
	const i = ex.steps.value.indexOf(s);
	const sorted = sorted_step.value;
	const at = {
		kind: current_mode.value,
		values: ex.view(i).value_keys.value,
		period: s.group.some((g) => g.interval) ? "period" : null,
		sort: sorted.sort,
		next: offers_next(ex.steps.value, i) ? "" : __("This result cannot be worked on again"),
	};
	// its field: a status's or a Check's order is said in its words (critic 7 #32)
	const field = ex.view(i).fields.value.find((f) => f.fieldname === c.key);
	return head_options(
		field ? { ...c, field } : c,
		at,
		{
			sort: sort_by_head,
			filter: (key) => {
				tab.value = "Data";
				panel_open.value = true;
				// the menu closes and gives the focus back to its head first
				setTimeout(() => {
					const heads = root_el.value?.querySelectorAll("[data-list-head-menu]") || [];
					const head =
						[...heads].find((h) => h.dataset.head === key) ||
						[...heads].find((h) => h.textContent.trim() === c.label);
					panel_ask.value = { kind: "filter", step: i, key, anchor: head };
				}, 50);
			},
			group_again: () => {
				tab.value = "Data";
				panel_open.value = true;
				ex.add_after("group");
			},
		},
		__
	);
}
// a pie's slices are the step's Show (grammar N7): the Chart tab says it and edits it in place,
// with the Order section's own editor
const slices_open = ref(null);
const slices_parts = computed(() => {
	const s = step.value;
	if (!s?.group.length) return null;
	const v = ex.view(ex.steps.value.indexOf(s));
	const label_of = (f) => ex.group_label(v.at.value, f);
	const labels = v.labels.value;
	return {
		groups: orderable_groups(s, label_of, (f) =>
			v.fields.value.find((x) => x.fieldname === f)
		),
		labels,
		names: labels.map((l, k) => [l, v.value_keys.value[k]]),
	};
});
const slices = computed(() => {
	const parts = slices_parts.value;
	if (!parts) return null;
	return {
		words: show_words(step.value, parts, __, { each_currency: each_currency.value }),
		open: (el) => (slices_open.value = { anchor: el }),
		active: Boolean(slices_open.value),
	};
});
const slices_why = computed(() =>
	slices_parts.value ? other_refusal(step.value, slices_parts.value, __) : ""
);
function table_action(key) {
	if (key === "retry") return ex.refresh();
	if (key === "open" && source_failed.value?.open)
		return go(host, source_failed.value.open.href);
	if (key === "document") return ex.go_to_source("DocType", ex.error_document.value);
	if (key.startsWith("remove:")) return refused_parts.value[Number(key.slice(7))]?.remove();
	if (key.startsWith("filter:")) open_filter(key.slice(7));
}
// an empty result's button: the filter it names, opened as a click on its item would; "period" is
// the first step's period, "<step>:<fieldname>" a filter of that step (empty_words.js)
function open_filter(which) {
	tab.value = "Data";
	panel_open.value = true;
	// the panel may open on this click: its items are there on the next frame
	requestAnimationFrame(() =>
		root_el.value?.querySelector(filter_item_selector(which, CSS.escape))?.click()
	);
}

// -- the first landing (T1): the source picker on the page

// twelve whole rows of 28px and the list's padding: the foot does not cut a row in half
const LANDING_HEIGHT = 12 * 28 + 2 * 4;

const first_root = computed(() =>
	ex.steps.value.length
		? null
		: source_level(ex.sources.value, {
				failed: ex.sources_failed.value,
				retry: () => ex.load_sources().catch(() => null),
				metrics: true,
				datasets: true,
		  })
);
function first_pick({ item }) {
	if (item?.metric) return go(host, explore_href(metric_target(item.metric)));
	const s = item?.source;
	if (s) ex.go_to_source(s.type, s.name, s.parent_doctype || null);
}

// -- the page head: Desk's, from what Explore reports

function toggle_chart() {
	// shown again is the step as saved: no key, so the chart is not counted as changed
	if (chart_hidden.value) delete step.value.chart_hidden;
	else step.value.chart_hidden = true;
}
function export_csv() {
	const t = table.value;
	if (!t) return;
	// a status and a Check in words, as the table says them (csv.js, critic 7 #9); a table read
	// across, as it is drawn
	const lines = export_lines(
		current_mode.value === "rows" ? null : ex.chart_type.value,
		chart_options.value,
		t.columns,
		t.rows,
		{
			locale: host.locale,
			__,
			not_filtered: current_mode.value === "rows" ? [] : not_filtered(shown_result.value),
		}
	);
	const blob = new Blob([lines.join("\n")], { type: "text/csv" });
	const a = document.createElement("a");
	a.href = URL.createObjectURL(blob);
	a.download = `${page_title.value || "explore"}.csv`;
	a.click();
	setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}
async function copy_link() {
	const c = chart_ref.value;
	const link =
		c && !ex.dirty.value
			? `${host.base_url || window.location.origin}${chart_href(c.name)}`
			: ex.link();
	try {
		await navigator.clipboard.writeText(link);
		host.notify?.(__("Link copied"), "green");
	} catch {
		host.notify?.(link, "blue");
	}
}
// the rows the chart counts, with its filters and its time range; a condition Desk's list cannot
// say is said, not dropped for a list that shows other rows
const NOT_IN_REPORT_VIEW = {
	condition: () =>
		__(
			"Report View cannot show these rows: a filter is on a linked record's field or a derived value, which its filters cannot say."
		),
	several: () =>
		__("Report View cannot show these rows: the chart's values each count different rows."),
	child: () => __("Report View cannot show these rows: they are rows of a child table."),
	none: () => __("Report View cannot show these rows: they are not one DocType's rows."),
};
function open_report_view() {
	const target = rows_counted(
		current_mode.value === "rows" ? { rows: rows.value } : { result: result.value }
	);
	if (target.reason) return host.notify?.(NOT_IN_REPORT_VIEW[target.reason](), "orange");
	host.navigate?.(report_view_href(target.doctype, target.filters));
}

// -- what the person may do to the saved chart, asked once it is open
const may = ref(null);
watch(
	() => chart_ref.value?.name,
	async (name) => {
		may.value = null;
		if (!name) return;
		const p = await chart_permissions(name).catch(() => null);
		if (name === chart_ref.value?.name) may.value = p;
	},
	{ immediate: true }
);
const dialogs = ref(null);
async function duplicate() {
	try {
		go(host, chart_href(await duplicate_chart(chart_ref.value.name, __)));
	} catch (e) {
		host.notify?.(error_text(e, __), "red");
	}
}
// Ship with an app (developer mode): a standard Chart is named by its title, so it opens by that
const shipping = ref(false);
function shipped(name) {
	host.notify?.(__("Shipped {0}", [chart_ref.value?.title || name]), "green");
	go(host, chart_href(name), { replace: true });
}
function renamed({ title, modified }) {
	Object.assign(chart_ref.value, { title, modified });
	report();
}
// the chart is gone: Back does not return to it, and leaving asks about no changes of it
const gone = ref(false);
function deleted() {
	gone.value = true;
	ex.discard();
	go(host, "/desk/insights/charts", { replace: true });
}

// -- a chart the person may read but not change says so once, and what Save as Chart does (I4)
const changers = ref(null);
watch(
	() => (chart_ref.value && !chart_ref.value.can_write ? chart_ref.value.name : null),
	async (name) => {
		changers.value = null;
		if (!name) return;
		const who = await call("frappe.analytics.access.who_can_change", {
			doctype: "Chart",
			name,
		}).catch(() => null);
		if (name === chart_ref.value?.name) changers.value = who || {};
	},
	{ immediate: true }
);
const reader_note = computed(() => {
	const c = chart_ref.value;
	if (!c || c.can_write || !changers.value) return "";
	if (changers.value.standard) return standard_note(changers.value, __);
	const who = [...(changers.value.roles || [])];
	if (changers.value.owner) who.unshift(changers.value.owner);
	return who.length
		? __("Read only. {0} can change it.", [who.join(__(" or "))])
		: __("Read only.");
});
// a chart being opened, or that failed to open, is still the chart its address names (critic 5 B-6)
const page_title = computed(
	() =>
		chart_ref.value?.title || (props.query?.chart ? String(props.query.chart) : __("Explore"))
);
function report() {
	emit("title", page_title.value);
	// nothing to act on when the chart or its source cannot be read
	if (ex.load_error.value) return emit("actions", []);
	const c = chart_ref.value;
	const actions = [];
	// its description by its title, amber while something is wrong now (choice 39 A)
	if (c || step.value)
		actions.push({
			label: __("About this chart"),
			icon: "info",
			kind: "title",
			theme: wrong_now.value ? "amber" : null,
			onClick: (el) => toggle_menu("about", el),
		});
	actions.push({
		label: __("Refresh"),
		icon: "refresh-cw",
		kind: "icon",
		onClick: () => (ex.fixed.value ? fixed_el.value?.refresh() : ex.refresh()),
	});
	// no panel on the first landing: nothing to hide
	if (step.value || ex.fixed.value)
		actions.push({
			label: panel_open.value ? __("Hide panel") : __("Show panel"),
			icon: panel_open.value ? "panel-right-close" : "panel-right-open",
			kind: "icon",
			onClick: () => (panel_open.value = !panel_open.value),
		});
	if (c)
		actions.push({
			label: __("Add to Dashboard"),
			icon: "layout-dashboard",
			kind: "button",
			onClick: (el) => toggle_menu("add", el),
		});
	if (ex.fixed.value) {
		actions.push(...menu_rows({ copy_link }));
	} else if (step.value) {
		actions.push(
			c?.can_write
				? {
						label: __("Save"),
						icon: "save",
						kind: "primary",
						disabled: !ex.dirty.value || Boolean(save_blocked.value),
						title: save_blocked.value || undefined,
						onClick: unless_blocked(save_chart),
				  }
				: {
						label: save_as.value,
						icon: "save",
						kind: "primary",
						// finding 25: a list of rows says why before Save is pressed, not after
						disabled: Boolean(save_blocked.value),
						title: save_blocked.value || undefined,
						onClick: unless_blocked(() => (save_open.value = true)),
				  }
		);
		actions.push(
			...menu_rows({
				// a list of rows is no step's result: it is saved as a list
				save_dataset:
					current_mode.value === "rows"
						? null
						: () => (dataset_at.value = ex.shown.value),
				export: export_csv,
				copy_link,
				report_view:
					ex.steps.value[0]?.source.type === "DocType" ? open_report_view : null,
			})
		);
	}
	emit("actions", actions);
}
// the ⋯ menu (chart_actions.js): the chart's own rows for whoever may, then what the page shows,
// then Delete in red. Add to Dashboard is the bar's button, one click away.
function menu_rows(page) {
	const c = chart_ref.value;
	const rows = chart_menu(
		{
			may: may.value,
			on: {
				...(c && {
					rename: () => dialogs.value?.rename({ ...c }),
					duplicate: duplicate,
					ship: () => (shipping.value = true),
					remove: () => dialogs.value?.remove({ ...c }),
				}),
				...page,
			},
		},
		__
	);
	// what "Hide Chart" hid: the drawing, with the table left
	if (has_chart.value && !ex.fixed.value) {
		const at = rows.findIndex((r) => r.group === __("Share"));
		rows.splice(at < 0 ? rows.length : at, 0, {
			label: chart_hidden.value ? __("Show the chart") : __("Show only the table"),
			icon: chart_hidden.value ? "eye" : "eye-off",
			group: __("View"),
			onClick: toggle_chart,
		});
	}
	return rows;
}

watch(
	() => [
		page_title.value,
		panel_open.value,
		Boolean(step.value),
		has_chart.value,
		chart_hidden.value,
		chart_ref.value?.can_write,
		ex.dirty.value,
		may.value,
		Boolean(ex.fixed.value),
		Boolean(ex.load_error.value),
		current_mode.value === "rows",
		save_blocked.value,
		wrong_now.value,
	],
	report,
	{ immediate: true }
);

// Inside the island's shadow root, a pointerdown reaches the document retargeted to the shadow
// host, so reka's layers (a Dialog's Select) read a pick in a list they opened as a click outside.
// One inside a layer stops at the shadow root.
const root_el = ref(null);
let shadow = null;
function keep_layers(event) {
	const path = event.composedPath();
	if (path.some((n) => n instanceof Element && n.hasAttribute("data-dismissable-layer")))
		event.stopPropagation();
}
// work the person did here, saved or not yet a chart: every way off the page asks first, with the
// dashboard's question (leave_guard.js); Discard drops the draft, so it does not come back
const discarding = ref(false);
const discard_question = pending_question(discarding);
ask_before_leaving(
	host,
	() => ex.changed.value && !gone.value && !ex.leaving_saved.value,
	async () => {
		if (!(await discard_question.ask())) return false;
		ex.discard();
		return true;
	}
);

onMounted(() => {
	const r = root_el.value?.getRootNode?.();
	if (typeof ShadowRoot !== "undefined" && r instanceof ShadowRoot) {
		shadow = r;
		shadow.addEventListener("pointerdown", keep_layers);
	}
});
onBeforeUnmount(() => shadow?.removeEventListener("pointerdown", keep_layers));
</script>

<template>
	<div ref="root_el" class="h-full" data-explore="root">
		<!-- refused, or a DocType this site does not have: said once, with the ways out (T6, critic 6 #44) -->
		<ResultState
			v-if="ex.load_error.value && ['refused', 'missing'].includes(ex.load_kind.value)"
			kind="refused"
			:message="ex.load_error.value"
			:detail="
				ex.load_kind.value === 'missing'
					? __(
							'It may belong to an app this site does not have. Explore something else, or go Home.'
					  )
					: refused_detail(__)
			"
			:actions="
				ex.kept_back.value
					? [
							{
								key: 'start_over',
								label: ex.kept_back.value,
								icon: 'lucide-rotate-ccw',
							},
							...refused_ways(__),
					  ]
					: refused_ways(__)
			"
			data-explore="refused"
			@action="(k) => (k === 'start_over' ? ex.start_over() : refused_go(host, k))"
		/>
		<ResultState
			v-else-if="ex.load_error.value"
			kind="failed"
			:message="
				query?.chart ? __('This chart could not open') : __('Explore could not open this')
			"
			:detail="ex.load_error.value"
			:actions="
				ex.load_kind.value === 'failed'
					? [{ key: 'retry', label: __('Retry'), icon: 'lucide-rotate-cw' }]
					: [{ key: 'explore', label: __('Explore something else') }]
			"
			data-explore="failed"
			@action="(k) => (k === 'retry' ? ex.reopen() : go(host, explore_href()))"
		/>
		<FixedChart
			v-else-if="ex.fixed.value"
			ref="fixed_el"
			:chart="ex.fixed.value"
			:title="chart_ref?.title || ''"
			:panel_open="panel_open"
		/>
		<!-- a chart or a question from the address, not read yet: the first landing's picker would
		take the focus and leave the Tab order inside the panel once it goes -->
		<ResultState
			v-else-if="ex.opening.value && !ex.steps.value.length"
			kind="loading"
			data-explore="opening"
		/>
		<!-- T1: nothing chosen yet; the page asks, and holds the picker -->
		<div
			v-else-if="!ex.steps.value.length"
			class="mx-auto flex h-full max-w-md flex-col px-4 pt-[12vh]"
			data-explore="first"
		>
			<!-- work left unsaved elsewhere, offered (use_explore.js `offer_kept`) -->
			<!-- a note is a sentence: frappe-ui's one-line Alert wraps it rather than cut it (B-10) -->
			<Alert
				v-if="ex.note.value"
				class="mb-6 !h-auto [&_[data-slot=title]]:whitespace-normal"
				:theme="ex.note.value.theme || 'blue'"
				:title="ex.note.value.text"
				:description="ex.note.value.description"
				:primary-action="ex.note.value.action"
				dismissible
				@dismiss="ex.note.value = null"
			/>
			<ResultState
				kind="first"
				class="!h-auto !py-0"
				:message="__('What do you want to explore?')"
				:detail="
					__(
						'Pick a metric, or the records to count, sum or list. You can filter and group them next.'
					)
				"
			/>
			<div class="mt-4 rounded-5 border border-outline-gray-2 bg-surface-base shadow-sm">
				<StepPicker
					v-if="first_root"
					:key="first_root.loading ? 'loading' : 'ready'"
					:root="first_root"
					:max_height="LANDING_HEIGHT"
					inline
					@pick="first_pick"
				/>
			</div>
		</div>
		<!-- the panel first, so Tab reaches it before the rows; drawn on the right, under on a phone -->
		<div
			v-else
			class="builder-page flex h-full min-h-0 w-full flex-col overflow-y-auto bg-surface-base"
			data-builder-page
		>
			<PanelTabs v-if="panel_open" v-model="tab" class="builder-panel">
				<template #Data>
					<p
						v-if="reader_note"
						class="border-b border-outline-gray-1 py-3 text-p-sm text-ink-gray-6"
						data-explore="reader-note"
					>
						{{ reader_note }}
						<button
							v-if="changers?.standard && changers.can_duplicate"
							type="button"
							class="ml-1 whitespace-nowrap text-ink-gray-7 underline decoration-outline-gray-3 underline-offset-2 hover:decoration-ink-gray-6"
							data-duplicate
							@click="duplicate"
						>
							{{ __("Duplicate") }}
						</button>
					</p>
					<StepSections
						v-for="(s, i) in ex.steps.value"
						:key="i"
						:index="i"
						:opening="ex.opens.value?.index === i ? ex.opens.value.kind : null"
						@opened="ex.opens.value = null"
					/>
				</template>
				<template #Chart>
					<ChartTab
						v-if="step"
						:chart_type="as_list ? 'Table' : ex.chart_type.value"
						:options="ex.chart_options.value"
						:types="types"
						:why_not="types_why_not"
						:split="split"
						:y_placeholder="ex.labels.value[0] || ''"
						:title_placeholder="offered_title"
						:slices="slices"
						@update:chart_type="(v) => (ex.chart_type.value = v)"
						@update:options="(v) => (ex.chart_options.value = v)"
					/>
					<PickerPopover
						v-if="slices_open && step"
						:anchor="slices_open.anchor"
						:opener="slices_open.anchor"
						width="anchor"
						:root="{
							...show_level(step, slices_parts, { other_why: slices_why }, __),
							title: __('Slices'),
						}"
						:current="[show_key(step, slices_parts)]"
						@pick="
							({ item }) =>
								Object.assign(step, show_change(step, item.key, slices_parts))
						"
						@close="slices_open = null"
					/>
				</template>
			</PanelTabs>

			<main
				class="builder-result flex min-w-0 flex-1 flex-col gap-3 px-4 pb-3 pt-3"
				:aria-label="__('Result')"
				data-builder-main
			>
				<Alert
					v-if="ex.note.value"
					class="!h-auto [&_[data-slot=title]]:whitespace-normal"
					:theme="ex.note.value.theme || 'blue'"
					:title="ex.note.value.text"
					:description="ex.note.value.description"
					:primary-action="ex.note.value.action"
					dismissible
					@dismiss="ex.note.value = null"
				/>
				<!-- what is wrong now, the one thing said unasked (choice 39 A): a Refresh that failed
				over the result on screen (the result stays, said to be old, with the one Retry, critic
				6 #28), an amount with no rate, rows left out for their currencies -->
				<Alert
					v-if="ex.stale.value || faults.length"
					theme="amber"
					:title="ex.stale.value?.text || faults.map((f) => f.text).join(' · ')"
					:description="
						ex.stale.value
							? [ex.stale.value.description, ...faults.map((f) => f.text)]
									.filter(Boolean)
									.join(' · ')
							: ''
					"
					:data-explore="ex.stale.value ? 'stale' : 'wrong'"
				>
					<template v-if="ex.stale.value" #actions>
						<Button
							size="sm"
							variant="subtle"
							icon-left="lucide-rotate-cw"
							:label="__('Retry')"
							@click="ex.stale.value.retry()"
						/>
					</template>
				</Alert>
				<!-- the result's title where the page's head does not say it. Its period, filters,
				currency and freshness are About's, behind the ⓘ by the head's title (choice 39 A) -->
				<h2
					v-if="step && result_title"
					class="min-w-0 shrink-0 truncate text-p-base text-ink-gray-8"
					:title="result_title"
					data-explore="result-head"
				>
					{{ result_title }}
				</h2>
				<!-- a number that would add two currencies, which no way reads apart: in place of the
					result, under its period line as any result is (critic 5 A-7) -->
				<CurrencyRefusal
					v-if="ex.refused.value"
					class="min-h-[240px] flex-1 rounded-5 border border-outline-gray-2"
					:refused="ex.refused.value"
					data-explore="currency-refusal"
				/>
				<template v-if="show_chart && !ex.refused.value">
					<div
						v-if="number_card"
						class="grid shrink-0 grid-cols-1 gap-3"
						:class="[number_card.figures.length > 1 ? '' : 'sm:max-w-sm', dim]"
						:aria-busy="replacing || undefined"
						data-explore="chart"
					>
						<NumberCard
							:title="number_title"
							:figures="number_card.figures"
							:delta="number_card.delta"
							:loading="Boolean(number_card.loading)"
							:locale="host.locale"
							:formats="host.number_formats"
							:empty_message="number_empty.message"
							:empty_actions="number_empty.actions"
							@action="table_action"
						/>
					</div>
					<!-- a chart that cannot be drawn is hidden, still told what to draw; the note says why -->
					<!-- below md the page scrolls: 58% of a long result would be screens tall -->
					<div
						v-else
						v-show="!drawn_as_table"
						class="builder-chart min-h-[180px] shrink-0 basis-[58%] overflow-hidden rounded-5 border border-outline-gray-2 p-3"
						:class="dim"
						:aria-busy="replacing || undefined"
						:data-explore="drawn_as_table ? null : 'chart'"
					>
						<AnalyticsChart
							v-if="rows_chart"
							surface="base"
							:chart_type="rows_chart.chart_type"
							:columns="rows_chart.columns"
							:rows="rows_chart.rows"
							:options="chart_options"
							:card="false"
							:say_notes="false"
							@drawn="(d) => (drawn = d)"
						/>
						<AnalyticsChart
							v-else
							surface="base"
							:chart_type="ex.chart_type.value"
							:columns="shown_result.columns"
							:rows="result.rows"
							:partial="result.partial"
							:compare="result.compare || null"
							:range_end="result.covers?.end || null"
							:covers="result.covers || null"
							:options="chart_options"
							:card="false"
							:say_notes="false"
							@drawn="(d) => (drawn = d)"
						/>
					</div>
				</template>
				<div
					v-if="number_failed"
					class="grid shrink-0 grid-cols-1 gap-3 sm:max-w-sm"
					data-explore="chart"
				>
					<NumberCard
						:title="number_title"
						:error="source_failed ? source_failed.detail : ex.error.value"
						:error_message="source_failed?.message || ''"
						:retry="
							source_failed
								? failure_actions(source_failed, __).some((a) => a.key === 'retry')
								: Boolean(ex.error_retry.value)
						"
						:error_actions="source_failed ? failed_ways : document_ways"
						:locale="host.locale"
						:formats="host.number_formats"
						@retry="ex.refresh()"
						@action="table_action"
					/>
				</div>

				<p
					v-if="save_blocked && !chart_ref"
					class="-mb-1 text-sm text-ink-gray-5"
					data-explore="save-why"
				>
					{{ save_blocked }}
				</p>
				<div
					v-if="step && table_card && !ex.refused.value"
					class="flex min-h-0 shrink flex-col overflow-hidden"
					:class="dim"
					:aria-busy="replacing || undefined"
					data-explore="table-card"
				>
					<AnalyticsChart
						surface="base"
						chart_type="Table"
						:columns="shown_result.columns"
						:rows="shown_result.rows"
						:totals="shown_result.totals || null"
						:partial="shown_result.partial || null"
						:order="ex.spec.value?.order_by || null"
						:options="chart_options"
						:card="false"
						sorts_order
						@sort="(s) => sort_by_head(s.by, s.order)"
					/>
				</div>
				<ResultView
					v-else-if="
						step && !ex.refused.value && !(show_chart && number_card) && !number_failed
					"
					:class="dim"
					:aria-busy="replacing || undefined"
					:columns="table?.columns || []"
					:rows="table?.rows || []"
					:state="table_state"
					:message="table_words.message || ''"
					:detail="table_words.detail || ''"
					:actions="table_words.actions || null"
					:total="table ? table.total : null"
					:total_capped="!!table?.total_capped"
					:partial="table?.partial || null"
					:sort="orders_of(sorted_step?.sort)"
					sortable
					:head_menu="head_menu"
					:doctype="records_of"
					:pages="current_mode === 'rows'"
					:more_loading="loading_more"
					@sort="(v) => sort_by_head(v.by, v.order)"
					@more="load_more"
					@action="table_action"
				/>
			</main>
		</div>

		<SaveDatasetDialog
			:open="dataset_at !== null"
			:spec="dataset_spec"
			:title="dataset_title"
			@update:open="(v) => v || (dataset_at = null)"
			@saved="dataset_saved"
		/>
		<SaveDialog
			v-model:open="save_open"
			:heading="save_as"
			:title="offered_title"
			:save="ex.save"
			@saved="saved"
		/>
		<About
			v-if="about_at && (chart_ref || step)"
			:anchor="about_at"
			:chart="chart_ref?.name || ''"
			:description="
				ex.fixed.value?.options?.description || ex.chart_options.value.description || ''
			"
			:parts="ex.fixed.value ? fixed_el?.about_parts || {} : about_parts"
			:metric_names="
				ex.fixed.value
					? made_from.filter((m) => m.kind === __('Metric')).map((m) => m.label)
					: metric_names
			"
			:made_from="made_from"
			@close="menu_closed('about')"
		/>
		<AddToDashboard
			v-if="add_at && chart_ref"
			:anchor="add_at"
			:charts="[chart_ref.name]"
			:width="card_width(as_list ? 'Table' : ex.chart_type.value)"
			stay
			@added="added"
			@close="menu_closed('add')"
		/>
		<ChartDialogs ref="dialogs" @renamed="renamed" @deleted="deleted" />
		<ShipDialog
			v-if="chart_ref"
			v-model:open="shipping"
			doctype="Chart"
			:name="chart_ref.name"
			:title="chart_ref.title"
			@shipped="shipped"
		/>
		<DiscardDialog
			:open="discarding"
			:description="
				chart_ref
					? __('Your changes to {0} are not saved.', [chart_ref.title])
					: __('What you built here is not saved as a chart.')
			"
			@update:open="(v) => !v && discard_question.answer(false)"
			@discard="discard_question.answer(true)"
		/>
	</div>
</template>
