<script setup>
// Explore: the chart card over the result list, and the panel on the right (grammar S4): Source,
// Filters, Group By, Values (and Columns, for a list of rows) on Data; the chart's options on Chart.
// The panel comes first in the page's order, so Tab reaches it before the list's rows; it is drawn
// on the right. With nothing chosen the page asks what to explore and holds the source picker (T1).
// The state and the calls are use_explore.js; each section is its own file.
//
// Mounted by the Insights page (frappe/analytics/page/insights) for /desk/insights/explore.
import { computed, onBeforeUnmount, onMounted, provide, ref, watch } from "vue";
import { Alert, Button } from "frappe-ui";
import { useHost } from "@framework/ui/island";
import { translate as __ } from "@framework/ui/utils";
import { error_text, is_changed_since } from "../errors.js";

import AnalyticsChart from "../chart/chart.vue";
import ChartTab from "../builder_shell/chart_tab.vue";
import CurrencyRefusal from "../builder_shell/currency_refusal.vue";
import { source_level } from "../builder_shell/levels.js";
import NumberCard from "../builder_shell/number_card.vue";
import { number_figures } from "../builder_shell/number_figures.js";
import PanelTabs from "../builder_shell/panel_tabs.vue";
import { period_words } from "../builder_shell/periods.js";
import ResultState from "../builder_shell/result_state.vue";
import StepPicker from "../builder_shell/step_picker.vue";
import DiscardDialog from "../discard_dialog.vue";
import { ask_before_leaving, pending_question } from "../leave_guard.js";
import NewDashboardDialog from "../new_dashboard_dialog.vue";
import { chart_href, dashboard_href, explore_href, go } from "../explore_link.js";
import { report_view_href, rows_counted } from "../report_view.js";
import About from "./about.vue";
import AddToDashboard from "./add_to_dashboard.vue";
import FixedChart from "./fixed_chart.vue";
import { made_from_steps } from "./made_from.js";
import ResultView from "./result_view.vue";
import SaveDialog from "./save_dialog.vue";
import StepSections from "./step_sections.vue";
import { cannot_save, plural } from "./state.js";
import { use_explore } from "./use_explore.js";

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
const fixed_el = ref(null);

// -- a saved chart: About and Add to Dashboard open under their buttons in the page head

const chart_ref = ex.chart_ref;
const about_at = ref(null);
const add_at = ref(null);
const new_dashboard = ref(false);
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
function added(name) {
	host.notify?.(__("Added to {0}", [name]), "green");
	go(host, dashboard_href(name));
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
// a result with no rows keeps its card, which says so
// nothing to draw: the result list below says so once, with the filters that left nothing (T3)
const show_chart = computed(
	() =>
		has_chart.value &&
		!chart_hidden.value &&
		(current_mode.value === "number"
			? Boolean(result.value)
			: Boolean(rows_chart.value?.rows?.length || result.value?.rows?.length))
);
const empty_text = computed(() =>
	step.value?.filters?.length || step.value?.range
		? __("Nothing matches these filters and this period. Change one in Filters.")
		: ""
);
// a Number is one card, as a dashboard draws it: its values side by side, a figure per currency
// or company where a group keeps them apart, and of its last period where it is grouped by its date
const number_like = computed(() => {
	const r = result.value;
	if (!r || ex.chart_type.value !== "Number") return false;
	if (current_mode.value === "number") return true;
	const groups = r.columns.filter((c) => c.kind === "group");
	const timed = r.columns.some((c) => c.kind === "time");
	return (
		(groups.length > 0 || timed) && groups.every((c) => c.currency_group || c.currency_apart)
	);
});
const number_card = computed(() => {
	const r = result.value;
	if (!r || !number_like.value) return null;
	return number_figures(r.columns, r.rows, {
		partial: r.partial,
		covers: r.covers,
		locale: host.locale,
		__,
	});
});
const number_title = computed(() => {
	const values = (result.value?.columns || []).filter((c) => c.kind === "metric");
	return (
		ex.chart_options.value.title ||
		chart_ref.value?.title ||
		// several values: the card is named by what they are of, each figure by its value
		(values.length === 1 ? values[0].label || values[0].name : ex.counted.value)
	);
});
const chart_options = computed(() => {
	const { title, description, ...rest } = ex.chart_options.value;
	return rest;
});
const types = computed(() =>
	current_mode.value === "number"
		? ["Number", "Table"]
		: ["Bar", "Row", "Line", "Donut", "Number", "Table"]
);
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
			? { columns: r.columns, rows: r.rows, total: r.total, total_capped: !!r.total_capped }
			: null;
	}
	const r = shown_result.value;
	return r ? { columns: r.columns, rows: r.rows, total: r.rows.length } : null;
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
	return table.value.rows.length ? "rows" : "empty";
});
// a grouped result drawn as a Table is that table, as a card draws it: its total row and colour
// scale (the Chart tab's Table options) show where they are set, not only on a dashboard
const table_card = computed(
	() =>
		ex.chart_type.value === "Table" &&
		!["rows", "number"].includes(current_mode.value) &&
		table_state.value === "rows"
);
const many = computed(() => {
	const s = ex.steps.value[0]?.source;
	return s ? plural(__(s.name)) : __("rows");
});
const narrowed_by = computed(() => {
	const s = step.value;
	if (!s) return [];
	const out = (s.filters || []).map((f) => ex.label_of(ex.at.value, f[0]));
	if (s.range) out.unshift(period_words(s.range, { __, locale: host.locale }));
	return out;
});
const table_words = computed(() => {
	if (table_state.value === "failed" || table_state.value === "refused")
		return {
			message: ex.error.value,
			actions: ex.error_retry.value
				? [{ key: "retry", label: __("Retry"), icon: "lucide-rotate-cw" }]
				: [],
		};
	if (table_state.value !== "empty") return {};
	if (!narrowed_by.value.length) return { message: __("There are no {0} yet.", [many.value]) };
	return {
		message: __("No {0} match these filters.", [many.value]),
		detail: narrowed_by.value.join(" · "),
		actions: [{ key: "filters", label: __("Change the filters"), icon: "lucide-filter" }],
	};
});
function table_action(key) {
	if (key === "retry") return ex.refresh();
	if (key === "filters") open_last_filter();
}
// the last filter of the step shown, else its period: opened as a click on it would
function open_last_filter() {
	tab.value = "Data";
	panel_open.value = true;
	const at = `[data-step="${ex.at.value}"] [data-section-filters]`;
	const rows = root_el.value?.querySelectorAll(`${at} [data-row] [data-item-open]`) || [];
	rows[rows.length - 1]?.click();
}

// -- the panel foot: Filters or Group By on the result, the next step (state.js add_after)

const opening = ref(null); // {index, kind}: the step's section whose + opens once it is drawn
const can_add_after = computed(
	() => current_mode.value === "grouped" || ex.steps.value.length > 1
);
const after_why = computed(() =>
	can_add_after.value ? "" : __("Group the rows first: these work on the grouped result.")
);
function add_after(kind) {
	opening.value = { index: ex.add_after(kind), kind };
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
		  })
);
function first_pick({ item }) {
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
	const cell = (v) => {
		const s = v === null || v === undefined ? "" : String(v);
		return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
	};
	const lines = [t.columns.map((c) => cell(c.label)).join(",")];
	for (const r of t.rows) {
		lines.push(t.columns.map((c, k) => cell(Array.isArray(r) ? r[k] : r[c.name])).join(","));
	}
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

const page_title = computed(() => chart_ref.value?.title || __("Explore"));
function report() {
	emit("title", page_title.value);
	// nothing to act on when the chart or its source cannot be read
	if (ex.load_error.value) return emit("actions", []);
	const c = chart_ref.value;
	const actions = [];
	if (c)
		actions.push({
			label: __("About this chart"),
			icon: "info",
			kind: "icon",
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
		actions.push({ label: __("Copy Link"), onClick: copy_link });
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
						label: __("Save as Chart"),
						icon: "save",
						kind: "primary",
						// finding 25: a list of rows says why before Save is pressed, not after
						disabled: Boolean(save_blocked.value),
						title: save_blocked.value || undefined,
						onClick: unless_blocked(() => (save_open.value = true)),
				  }
		);
		if (has_chart.value)
			actions.push({
				label: chart_hidden.value ? __("Show Chart") : __("Hide Chart"),
				onClick: toggle_chart,
			});
		actions.push({ label: __("Export"), onClick: export_csv });
		actions.push({ label: __("Copy Link"), onClick: copy_link });
		if (ex.steps.value[0]?.source.type === "DocType")
			actions.push({ label: __("Open in Report View"), onClick: open_report_view });
	}
	emit("actions", actions);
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
		Boolean(ex.fixed.value),
		Boolean(ex.load_error.value),
		current_mode.value === "rows",
		save_blocked.value,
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
	() => ex.changed.value,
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
		<ResultState
			v-if="ex.load_error.value && ex.load_kind.value === 'refused'"
			kind="refused"
			:message="ex.load_error.value"
			:detail="__('Ask your System Manager for access, or explore something you can read.')"
			:actions="[
				{ key: 'home', label: __('Home') },
				{ key: 'explore', label: __('Explore') },
			]"
			data-explore="refused"
			@action="(k) => go(host, k === 'home' ? '/desk/insights' : explore_href())"
		/>
		<ResultState
			v-else-if="ex.load_error.value"
			kind="failed"
			:message="__('Explore could not open this')"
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
			:title="page_title"
			:panel_open="panel_open"
			@kept="ex.reopen()"
		/>
		<!-- T1: nothing chosen yet; the page asks, and holds the picker -->
		<div
			v-else-if="!ex.steps.value.length"
			class="mx-auto flex h-full max-w-md flex-col px-4 pt-[12vh]"
			data-explore="first"
		>
			<!-- work left unsaved elsewhere, offered (use_explore.js `offer_kept`) -->
			<Alert
				v-if="ex.note.value"
				class="mb-6"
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
						'Pick the records to count, sum or list. You can filter and group them next.'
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
			class="flex h-full min-h-0 w-full flex-col overflow-y-auto bg-surface-base md:flex-row-reverse md:overflow-hidden"
			data-builder-page
		>
			<PanelTabs
				v-if="panel_open"
				v-model="tab"
				class="max-md:order-last max-md:w-full max-md:border-l-0 max-md:border-t"
			>
				<template #Data>
					<StepSections
						v-for="(s, i) in ex.steps.value"
						:key="i"
						:index="i"
						:opening="opening?.index === i ? opening.kind : null"
						@opened="opening = null"
					/>
					<!-- S5: the steps after the values, each said, disabled with why (N3) -->
					<div
						v-if="step"
						class="flex flex-col gap-0.5 border-t border-outline-gray-1 py-3"
						data-explore="foot"
					>
						<Button
							v-for="row in [
								{
									kind: 'filters',
									label: __('Filter the result'),
									icon: 'lucide-filter',
								},
								{
									kind: 'group',
									label: __('Group the result again'),
									icon: 'lucide-group',
								},
							]"
							:key="row.kind"
							variant="ghost"
							:icon-left="row.icon"
							:label="row.label"
							class="!justify-start !text-ink-gray-7"
							:disabled="!can_add_after"
							:data-foot="row.kind"
							@click="add_after(row.kind)"
						/>
						<p v-if="after_why" class="px-2 text-sm text-ink-gray-5" data-foot-why>
							{{ after_why }}
						</p>
					</div>
				</template>
				<template #Chart>
					<ChartTab
						v-if="step"
						:chart_type="ex.chart_type.value"
						:options="ex.chart_options.value"
						:types="types"
						:why_not="__('A single number draws as a Number or a Table')"
						:split="split"
						:y_placeholder="ex.labels.value[0] || ''"
						:title_placeholder="chart_ref?.title || ''"
						@update:chart_type="(v) => (ex.chart_type.value = v)"
						@update:options="(v) => (ex.chart_options.value = v)"
					/>
				</template>
			</PanelTabs>

			<main
				class="flex min-w-0 flex-1 flex-col gap-3 px-4 pb-3 pt-3 md:min-h-0"
				:aria-label="__('Result')"
				data-builder-main
			>
				<Alert
					v-if="ex.note.value"
					:theme="ex.note.value.theme || 'blue'"
					:title="ex.note.value.text"
					:description="ex.note.value.description"
					:primary-action="ex.note.value.action"
					dismissible
					@dismiss="ex.note.value = null"
				/>
				<!-- a number that would add two currencies: the ways in place of the result -->
				<CurrencyRefusal
					v-if="ex.refused.value"
					class="min-h-[240px] flex-1 rounded-5 border border-outline-gray-2"
					:refused="ex.refused.value"
					:taking="ex.taking.value"
					data-explore="currency-refusal"
					@take="ex.take_way"
				/>
				<template v-else-if="show_chart">
					<div
						v-if="number_card"
						class="grid shrink-0 grid-cols-1 gap-3"
						:class="number_card.figures.length > 1 ? 'sm:max-w-2xl' : 'sm:max-w-sm'"
						data-explore="chart"
					>
						<NumberCard
							:title="number_title"
							:subtitle="number_card.period"
							:figures="number_card.figures"
							:delta="number_card.delta"
							:loading="ex.loading.value && !result"
							:locale="host.locale"
							:formats="host.number_formats"
						/>
					</div>
					<div
						v-else
						class="min-h-[180px] shrink-0 basis-[58%] overflow-hidden rounded-5 border border-outline-gray-2 p-3"
						data-explore="chart"
					>
						<AnalyticsChart
							v-if="rows_chart"
							:chart_type="rows_chart.chart_type"
							:columns="rows_chart.columns"
							:rows="rows_chart.rows"
							:options="chart_options"
							:subtitle="ex.chart_options.value.description || ''"
							:title="ex.chart_options.value.title || ''"
							:empty_text="empty_text"
							:card="false"
						/>
						<AnalyticsChart
							v-else
							:chart_type="ex.chart_type.value"
							:columns="shown_result.columns"
							:rows="result.rows"
							:partial="result.partial"
							:range_end="result.covers?.end || null"
							:options="chart_options"
							:subtitle="ex.chart_options.value.description || ''"
							:title="ex.chart_options.value.title || chart_ref?.title || ''"
							:empty_text="empty_text"
							:card="false"
						/>
					</div>
				</template>

				<p
					v-if="save_blocked && !chart_ref"
					class="-mb-1 text-sm text-ink-gray-5"
					data-explore="save-why"
				>
					{{ save_blocked }}
				</p>
				<div
					v-if="step && table_card && !ex.refused.value"
					class="flex min-h-[240px] flex-1 flex-col overflow-hidden rounded-5 border border-outline-gray-2 p-3"
					data-explore="table-card"
				>
					<AnalyticsChart
						chart_type="Table"
						:columns="shown_result.columns"
						:rows="shown_result.rows"
						:totals="shown_result.totals || null"
						:options="chart_options"
						:subtitle="ex.chart_options.value.description || ''"
						:title="ex.chart_options.value.title || chart_ref?.title || ''"
						:card="false"
					/>
				</div>
				<ResultView
					v-else-if="step && !ex.refused.value"
					:columns="table?.columns || []"
					:rows="table?.rows || []"
					:state="table_state"
					:message="table_words.message || ''"
					:detail="table_words.detail || ''"
					:actions="table_words.actions || null"
					:total="table ? table.total : null"
					:total_capped="!!table?.total_capped"
					:sort="step.sort"
					sortable
					:doctype="records_of"
					:more_loading="ex.loading.value && Boolean(table?.rows.length)"
					@sort="(v) => (step.sort = v)"
					@more="ex.refresh({ more: true })"
					@action="table_action"
				/>
			</main>
		</div>

		<SaveDialog
			v-model:open="save_open"
			:title="ex.save_title.value"
			:save="ex.save"
			@saved="saved"
		/>
		<About
			v-if="about_at && chart_ref"
			:anchor="about_at"
			:chart="chart_ref.name"
			:made_from="made_from"
			@close="menu_closed('about')"
		/>
		<AddToDashboard
			v-if="add_at && chart_ref"
			:anchor="add_at"
			:charts="[chart_ref.name]"
			@new="new_dashboard = true"
			@close="menu_closed('add')"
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
		<NewDashboardDialog
			v-model:open="new_dashboard"
			:chart="chart_ref?.name || null"
			@created="added"
		/>
	</div>
</template>
