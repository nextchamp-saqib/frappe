<script setup>
// The metric's page: the number at any time over its chart by month, over the rows it counts; the
// panel on the right (metric_panel.vue), as Explore draws it (explore_screen.vue).
// One who may write the Metric changes it in place and saves; a change to a metric in use warns
// first with what uses it and the number before and after. A reader sees the same page with
// nothing to change.
//
// Mounted by the Insights page for /desk/insights/metrics/<name> and /desk/insights/metrics/new.
import { computed, nextTick, ref, watch } from "vue";
import { Alert, Badge, call } from "frappe-ui";
import { useHost } from "@framework/ui/island";
import { translate as __ } from "@framework/ui/utils";
import { error_text, is_changed_since } from "../errors.js";

import AnalyticsChart from "../chart/chart.vue";
import { convert_words, result_note } from "../chart/chart_config.js";
import { describe_filters } from "../dashboard/card_filters.js";
import { number_empty } from "../empty_words.js";
import { plural } from "../explore/state.js";
import ChartNote from "../chart/chart_note.vue";
import { write_chart } from "../charts.js";
import DeleteDialog from "../delete_dialog.vue";
import DiscardDialog from "../discard_dialog.vue";
import { metric_holders } from "../in_use.js";
import { copy_href, standard_menu, standard_note } from "../standard.js";
import ShipDialog from "../ship_dialog.vue";
import { use_ship } from "../use_ship.js";
import NumberCard from "../builder_shell/number_card.vue";
import { has_values, number_figures } from "../builder_shell/number_figures.js";
import PanelTabs from "../builder_shell/panel_tabs.vue";
import ResultState from "../builder_shell/result_state.vue";
import ResultView from "../explore/result_view.vue";
import SaveMetricDialog from "../builder_shell/save_metric_dialog.vue";
import AddToDashboard from "../explore/add_to_dashboard.vue";
import {
	explore_href,
	go,
	metric_href,
	refused_detail,
	refused_go,
	refused_ways,
} from "../explore_link.js";
import { ask_before_leaving, pending_question } from "../leave_guard.js";
import ChangeWarning from "./change_warning.vue";
import MetricAbout from "./metric_about.vue";
import MetricPanel from "./metric_panel.vue";
import RenameDialog from "./rename_dialog.vue";
import { METRIC_CARD_WIDTH, metric_card } from "./metric_card.js";

import { is_used } from "./used_in.js";
import { use_metric } from "./use_metric.js";

const props = defineProps({
	route: { type: Array, default: () => [] },
	query: { type: Object, default: () => ({}) },
});
const emit = defineEmits(["title", "actions"]);

const host = useHost();
const m = use_metric(props);
const panel_open = ref(true);

// -- what is drawn

// what the reader's permissions let them read: said once, under the number, for the number, the
// chart by month and the rows alike (critic 5 A-6)
const limited = computed(() =>
	result_note(m.number.value || m.by_month.value || m.rows.value, { __ })
);
// a value in one currency says so in About this metric, as a chart's About does (quiet screens)
const converted = computed(() => {
	const r = m.number.value || m.by_month.value || m.rows.value;
	const words = convert_words(r?.convert, { __ }, { why_said: true }).replace(/^ · /, "");
	return words && words[0].toUpperCase() + words.slice(1);
});
// how the number reads over time, as the engine says it: a variant of a level is a level too (223)
const level_column = computed(
	() => (m.number.value?.columns || []).find((c) => c.kind === "metric" && c.over_time) || null
);
const level = computed(() => level_column.value?.over_time || null);
const level_words = computed(() =>
	level_column.value?.grain === "month"
		? __("Each month's own level")
		: __("Each month: the level of its last {0} with rows", [
				__(level_column.value?.grain || "month"),
		  ])
);
const number = computed(() =>
	m.number.value
		? number_figures(m.number.value.columns, m.number.value.rows, {
				partial: m.number.value.partial,
				locale: host.locale,
				__,
		  })
		: null
);
// no rows: a count of 0 or a sum of nothing is said once, in the number's place, with no empty
// axis and no empty table beside it (T3, N7); in Desk's words for an empty list
const empty = computed(() => {
	const r = m.number.value;
	if (!r || m.error.value || r.refused) return false;
	return !has_values(r.columns, r.rows);
});
// the one empty state's words and buttons, as every empty number says them (critic 6 #11): each
// filter that left nothing opens in the panel
const empty_state = computed(() => {
	if (m.is_formula.value) return { message: __("Its parts have no data"), actions: [] };
	const filters = Array.isArray(m.doc.filters) ? m.doc.filters : [];
	const field_of = (f) => (m.fields.value || []).find((x) => x.fieldname === f) || null;
	return number_empty(
		{
			result: m.number.value,
			number: number.value,
			where: "page",
			many:
				m.source.value?.type === "Dataset"
					? m.source.value.name
					: plural(__(m.source.value?.name || "")),
			title: m.title.value,
			// a reader who may not change the metric is offered no button that opens its filters
			// (critic 6 #11)
			own_keys: m.can_write.value
				? [...new Set(filters.map((f) => f[0]))].map((f) => [`0:${f}`, m.label_of(f)])
				: [],
			own: describe_filters(filters, {
				__,
				label_of: m.label_of,
				field_of,
				apart: m.number.value?.in_each_currency?.filters || [],
			}),
		},
		__
	);
});
const empty_message = computed(() => empty_state.value.message);
const empty_actions = computed(() => (empty.value ? empty_state.value.actions : []));
const page_el = ref(null);
// the first screen's button opens the panel's own Source picker (one picker, grammar N7)
async function pick_source() {
	panel_open.value = true;
	await nextTick();
	const item = page_el.value?.querySelector(
		"[data-metric-panel] [data-row=source] [data-item-open]"
	);
	item?.scrollIntoView({ block: "nearest" });
	item?.click();
}
// an empty number's button: the filter it names, opened as a click on its item would
async function on_empty_action(key) {
	panel_open.value = true;
	await nextTick();
	const field = String(key || "").replace(/^filter:0:/, "");
	const section = page_el.value?.querySelector("[data-section-filters]");
	const item = section?.querySelector(
		`[data-row="filter:${CSS.escape(field)}"] [data-item-open]`
	);
	section?.scrollIntoView({ block: "nearest" });
	if (item) item.click();
	else section?.querySelector("button")?.focus();
}
// a number being replaced by a change of the metric is dimmed while it loads, never the old answer
// with no sign (T4, critic 6 #12); Load More's button says its own load
const loading_more = ref(false);
watch(
	() => m.loading.value,
	(v) => !v && (loading_more.value = false)
);
const replacing = computed(
	() => m.loading.value && !loading_more.value && Boolean(m.number.value)
);
const dim = computed(() =>
	replacing.value
		? "pointer-events-none opacity-40 transition-opacity delay-150 duration-200"
		: ""
);
const show_chart = computed(
	() =>
		m.has_chart.value &&
		!empty.value &&
		!m.error.value &&
		has_values(m.by_month.value?.columns || [], m.by_month.value?.rows || [])
);
const table = computed(() => {
	if (m.is_formula.value) {
		// a formula has no rows of its own: its value by month
		const r = m.by_month.value;
		return r
			? { columns: r.columns, rows: r.rows, total: r.rows.length, records: false }
			: null;
	}
	const r = m.rows.value;
	return r
		? {
				columns: r.columns,
				rows: r.rows,
				total: r.total,
				total_capped: !!r.total_capped,
				records: true,
		  }
		: null;
});
const table_state = computed(() => {
	if (m.error.value) return "failed";
	if (!table.value) return "loading";
	return table.value.rows.length ? "rows" : "empty";
});

// -- who may change it (I4): a reader is told who can
const changers = ref(null);
watch(
	() => [m.name.value, m.ready.value, m.can_write.value],
	async ([name, ready, writer]) => {
		changers.value = null;
		if (!name || !ready || writer || m.is_new.value) return;
		const who = await call("frappe.analytics.access.who_can_change", {
			doctype: "Metric",
			name,
		}).catch(() => null);
		// a slower answer for the metric before is not this one's
		if (name === m.name.value) changers.value = who;
	},
	{ immediate: true }
);
const readonly_note = computed(() => {
	// a refused reader cannot read its numbers: the refusal says so, and nothing beside it says
	// "Read only" (critic 6 #9)
	if (m.can_write.value || m.refused.value) return "";
	if (changers.value?.standard) return standard_note(changers.value, __);
	const who = [...(changers.value?.roles || [])];
	if (changers.value?.owner) who.unshift(changers.value.owner);
	return who.length
		? __("Read only. {0} can change it.", [who.join(__(" or "))])
		: __("Read only.");
});

// a standard one is changed as a copy, which opens in its place
async function duplicate() {
	try {
		const out = await call("frappe.analytics.page.insights.api.duplicate", {
			doctype: "Metric",
			name: m.name.value,
		});
		go(host, copy_href("Metric", out.name));
	} catch (e) {
		host.notify?.(error_text(e, __), "red");
	}
}

// Ship with an app (developer mode): it keeps its name, and opens again as standard
const ship = use_ship(host, "Metric", () =>
	m.ready.value && !m.is_new.value ? m.name.value : null
);
const shipping = ref(false);
async function shipped() {
	host.notify?.(__("Shipped {0}", [m.name.value]), "green");
	await m.reload();
	ship.ask();
}

// -- Rename and Delete, a writer's, from the page's menu
const renaming = ref(false);
const deleting = ref(false);
const delete_error = ref("");
const busy = ref(false);
// what uses it, asked when Delete is chosen: one in use is not deleted, and the confirm says so
// before it offers Delete (critic 6 #28)
const holders = ref(null);
const delete_words = {
	asking: __("Looking for the charts and formulas that use it…"),
	held: __("These charts and formulas use it. Remove it from them first:"),
	unread: (n) =>
		n === 1
			? __("1 more that you cannot read uses it.")
			: __("{0} more that you cannot read use it.", [n]),
	free: __("No chart or formula uses it. This cannot be undone."),
};
function ask_delete() {
	delete_error.value = "";
	holders.value = null;
	deleting.value = true;
	m.where_used()
		.then((used) => (holders.value = metric_holders(used || {})))
		.catch((e) => {
			// not known: Delete is offered, and the server's refusal is said if it comes
			holders.value = metric_holders({});
			delete_error.value = error_text(e, __);
		});
}
function rename() {
	if (m.dirty.value) {
		host.notify?.(__("Save or discard your changes before you rename the metric"), "orange");
		return;
	}
	renaming.value = true;
}
function renamed(name) {
	host.notify?.(__("Renamed to {0}", [name]), "green");
	go(host, metric_href(name), { replace: true });
}
async function remove() {
	busy.value = true;
	delete_error.value = "";
	try {
		await call("frappe.client.delete", { doctype: "Metric", name: m.name.value });
		deleting.value = false;
		saved_as.value = m.name.value; // nothing is left to ask about on the way out
		host.notify?.(__("Deleted {0}", [m.title.value]), "green");
		// to the metrics list, as a deleted chart lands on the charts list (critic 5 #32)
		go(host, "/desk/insights/metrics", { replace: true });
	} catch (e) {
		delete_error.value = error_text(e, __) || __("Could not delete the metric");
	} finally {
		busy.value = false;
	}
}

// -- the head's menus: About and Add to Dashboard open under their buttons

const about_at = ref(null);
const add_at = ref(null);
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

// a dashboard shows charts: the metric goes on as its card, the one Add Chart makes (metric_card.js);
// the way this person keeps on it stays theirs, not the shared chart's (U1)
async function number_chart() {
	const { name } = await write_chart(metric_card(m.name.value, { title: m.title.value }));
	return [name];
}

// -- saving

const naming = ref(null); // {doc, name}: the Metric Name dialog
const warning = ref(false);
const used = ref(null);
const values = ref(null);
const saving = ref(false);
const save_error = ref("");
// a Save refused because the metric changed since it was opened: the changes stay, and Reload
// reads it again once they may go
const stale = ref(false);
watch(
	() => m.name.value,
	() => (stale.value = false)
);
async function reload() {
	if (unsaved() && !(await discard_question.ask())) return;
	stale.value = false;
	await m.reload();
}

async function save() {
	if (m.is_new.value) {
		naming.value = { doc: m.new_doc(), name: m.value_label.value };
		return;
	}
	save_error.value = "";
	try {
		used.value = await m.where_used();
	} catch {
		used.value = null;
	}
	if (!is_used(used.value)) return store();
	values.value = null;
	warning.value = true;
	try {
		values.value = await m.before_after();
	} catch (e) {
		save_error.value = error_text(e, __);
	}
}
async function store() {
	saving.value = true;
	save_error.value = "";
	try {
		await m.save();
		warning.value = false;
		stale.value = false;
		host.notify?.(__("Saved"), "green");
	} catch (e) {
		if (is_changed_since(e)) {
			warning.value = false;
			stale.value = true;
			return;
		}
		const text = error_text(e, __);
		if (warning.value) save_error.value = text;
		else host.notify?.(text, "red");
	} finally {
		saving.value = false;
	}
}
function save_new() {
	warning.value = false;
	naming.value = { doc: m.new_doc(), name: "" };
}
function named(name) {
	host.notify?.(__("Saved as Metric {0}", [name]), "green");
	// what was typed is saved, as this metric or as a copy: nothing is left to ask about
	saved_as.value = name;
	// a new metric takes the place of the address it was made at, as a saved new form; a copy of
	// a saved one is a step Back can undo
	go(host, metric_href(name), { replace: m.is_new.value });
}

// -- the page head: Desk's, from what the page reports (decision 0010)

async function copy_link() {
	const link = `${host.base_url || window.location.origin}${metric_href(m.name.value)}`;
	try {
		await navigator.clipboard.writeText(link);
		host.notify?.(__("Link copied"), "green");
	} catch {
		host.notify?.(link, "blue");
	}
}
// a formula, a variant or a share opens as itself, on the one source it reads (ticket 221)
const explore_link = computed(() =>
	m.is_formula.value
		? m.home.value
			? explore_href({ ...m.home.value, metric: m.name.value })
			: ""
		: m.doc.dataset
		? explore_href({ dataset: m.doc.dataset, metric: m.name.value })
		: explore_href({ doctype: m.doc.document_type || undefined, metric: m.name.value })
);

function report() {
	emit("title", m.title.value);
	if (m.load_error.value || !m.ready.value || (m.is_new.value && !m.can_write.value))
		return emit("actions", []);
	const saved = !m.is_new.value;
	const writer = m.can_write.value;
	const actions = [];
	if (saved)
		actions.push({
			label: __("About this metric"),
			icon: "info",
			kind: "icon",
			onClick: (el) => toggle_menu("about", el),
		});
	// Explore opens on one source's rows: a formula, a variant or a share by its name when it reads
	// one source (`home`), else none
	const explorable = saved && Boolean(explore_link.value) && !m.refused.value;
	if (explorable)
		actions.push({
			label: __("Explore"),
			icon: "compass",
			kind: "button",
			onClick: () => go(host, explore_link.value),
		});
	// a card of numbers the person cannot read would show them only a lock
	if (saved && !m.refused.value)
		actions.push({
			label: __("Add to Dashboard"),
			icon: "layout-dashboard",
			kind: "button",
			onClick: (el) => toggle_menu("add", el),
		});
	actions.push({
		label: panel_open.value ? __("Hide panel") : __("Show panel"),
		icon: panel_open.value ? "panel-right-close" : "panel-right-open",
		kind: "icon",
		onClick: () => (panel_open.value = !panel_open.value),
	});
	if (writer)
		actions.push({
			label: __("Save"),
			icon: "save",
			kind: "primary",
			// a new metric has nothing to save until it has a source or a formula
			disabled:
				!m.dirty.value ||
				Boolean(m.invalid.value) ||
				(m.is_new.value && !m.has_source.value && !m.doc.formula),
			onClick: save,
		});
	if (saved) {
		if (writer) {
			actions.push({ label: __("Rename"), onClick: rename });
			actions.push({
				label: __("Delete"),
				onClick: ask_delete,
			});
		}
		actions.push(
			...standard_menu(
				{
					changers: changers.value,
					may: ship.may.value,
					on: { duplicate, ship: () => (shipping.value = true) },
				},
				__
			)
		);
		actions.push({ label: __("Copy Link"), onClick: copy_link });
		actions.push({
			label: __("Open as form"),
			onClick: () => host.navigate?.(`/desk/metric/${encodeURIComponent(m.name.value)}`),
		});
	}
	emit("actions", actions);
}
watch(
	() => [
		m.title.value,
		m.ready.value,
		m.load_error.value,
		m.can_write.value,
		m.dirty.value,
		m.invalid.value,
		m.is_new.value,
		panel_open.value,
		m.has_source.value,
		m.is_formula.value,
		m.refused.value,
		m.home.value,
		changers.value,
		ship.may.value,
	],
	report,
	{ immediate: true }
);

// -- unsaved work: every way off the page asks first, with the dashboard's question
// (leave_guard.js). A saved metric's changes; a new one's, once it has a source or a formula.
const saved_as = ref(null);
watch(
	() => m.name.value,
	() => (saved_as.value = null)
);
const discarding = ref(false);
const discard_question = pending_question(discarding);
function unsaved() {
	if (!m.ready.value || !m.can_write.value || saved_as.value) return false;
	if (m.is_new.value) return Boolean((m.has_source.value || m.doc.formula) && m.touched.value);
	return m.dirty.value;
}
ask_before_leaving(host, unsaved, async () => {
	if (!(await discard_question.ask())) return false;
	// the kept draft goes too, so it does not come back as "your unsaved changes"
	if (!m.is_new.value) m.discard();
	return true;
});
</script>

<template>
	<div class="h-full" data-metric="root">
		<ResultState
			v-if="m.load_error.value"
			kind="failed"
			:message="__('This metric could not open')"
			:detail="m.load_error.value"
			:actions="
				m.load_retry.value
					? [{ key: 'retry', label: __('Retry'), icon: 'lucide-rotate-cw' }]
					: []
			"
			data-metric="failed"
			@action="m.reopen()"
		/>
		<ResultState v-else-if="!m.ready.value" kind="loading" />
		<!-- a new metric for one who may not make one: no empty editor that cannot save -->
		<ResultState
			v-else-if="m.is_new.value && !m.can_write.value"
			kind="refused"
			:message="__('You cannot make a metric')"
			:detail="__('Ask your System Manager for the role that makes metrics.')"
			:actions="refused_ways(__)"
			data-metric="refused"
			@action="(k) => refused_go(host, k)"
		/>
		<!-- the panel first, so Tab reaches it before the rows; drawn on the right, under on a phone -->
		<div
			v-else
			ref="page_el"
			class="builder-page flex h-full min-h-0 w-full flex-col overflow-y-auto bg-surface-base"
			data-builder-page
		>
			<PanelTabs v-if="panel_open" :tabs="['Data']" class="builder-panel">
				<template #Data>
					<MetricPanel
						:m="m"
						:readonly_note="readonly_note"
						:copy_action="
							changers?.standard && changers.can_duplicate ? duplicate : null
						"
					/>
				</template>
			</PanelTabs>

			<main
				class="builder-result flex min-w-0 flex-1 flex-col gap-3 px-4 pb-3 pt-3"
				:aria-label="__('Result')"
				data-builder-main
			>
				<Alert
					v-if="stale"
					theme="amber"
					:title="__('This metric has been modified after you opened it')"
					:description="__('Your changes are not saved. Reload to see the latest.')"
					:primary-action="{ label: __('Reload'), onClick: reload }"
					data-metric-stale
				/>
				<!-- frappe-ui's one-line Alert wraps its sentence rather than cut it on a phone (B-10) -->
				<Alert
					v-if="m.restored.value"
					class="!h-auto [&_[data-slot=title]]:whitespace-normal"
					theme="blue"
					:title="__('Your unsaved changes are back.')"
					:primary-action="{ label: __('Discard'), onClick: m.discard }"
					dismissible
					@dismiss="m.restored.value = false"
				/>
				<!-- a metric the person may not read says so once, in the page's own state below -->
				<NumberCard
					v-if="(m.is_formula.value || m.has_source.value) && !m.refused.value"
					class="shrink-0 sm:max-w-sm"
					:class="dim"
					:aria-busy="replacing || undefined"
					:title="
						m.is_new.value ? m.value_label.value || __('New metric') : m.title.value
					"
					:subtitle="
						m.reads_before.value
							? number?.period || ''
							: m.doc.over_time === 'to_date'
							? __('Today')
							: level === 'snapshot'
							? number?.period || __('Any time')
							: __('Any time')
					"
					:figures="number?.figures || []"
					:loading="
						!number && !m.error.value && (m.is_formula.value || m.has_source.value)
					"
					:refused="m.refused.value ? m.error.value : ''"
					:error="
						m.refused.value ? '' : m.error.value || m.number.value?.refused?.says || ''
					"
					:retry="!m.number.value?.refused && m.error_retry.value"
					:empty="empty"
					:empty_message="empty ? empty_message : ''"
					:empty_actions="empty_actions"
					@action="on_empty_action"
					@retry="m.refresh()"
					:locale="host.locale"
					:formats="host.number_formats"
					data-metric="number"
				>
					<template v-if="m.doc.certified && !m.is_new.value" #title-suffix>
						<Badge
							theme="blue"
							:label="__('Certified')"
							data-metric="certified-badge"
						/>
					</template>
				</NumberCard>
				<ChartNote
					v-if="limited && !m.refused.value"
					:note="limited"
					data-metric="limited"
				/>
				<div
					v-if="show_chart"
					class="metric-chart h-[260px] shrink-0 overflow-hidden rounded-5 border border-outline-gray-2 p-3"
					:class="dim"
					:aria-busy="replacing || undefined"
					data-metric="chart"
				>
					<AnalyticsChart
						surface="base"
						:chart_type="m.doc.over_time || level ? 'Line' : 'Bar'"
						:columns="m.by_month.value.columns"
						:rows="m.by_month.value.rows"
						:partial="m.by_month.value.partial"
						:title="__('By month')"
						:subtitle="
							m.doc.end_date_field
								? __('At each month\'s end: what has started and not yet ended')
								: m.doc.over_time === 'to_date'
								? __('At each month\'s end: everything up to that day')
								: level === 'snapshot'
								? level_words
								: ''
						"
						:card="false"
					/>
				</div>

				<ResultState
					v-if="m.refused.value"
					kind="refused"
					:message="m.error.value"
					:detail="refused_detail(__)"
					:actions="refused_ways(__)"
					data-metric="refused"
					@action="(k) => refused_go(host, k)"
				/>
				<ResultState
					v-else-if="!m.is_formula.value && !m.has_source.value"
					kind="first"
					:message="__('What does this metric count?')"
					:detail="__('The DocType or Dataset whose rows the metric counts or adds up')"
					:actions="[
						{
							key: 'source',
							label: __('Pick a DocType or a Dataset'),
							icon: 'lucide-table',
						},
					]"
					data-metric="first"
					@action="pick_source"
				/>
				<ResultView
					v-else-if="!empty"
					class="metric-rows min-h-[320px]"
					:class="dim"
					:aria-busy="replacing || undefined"
					:columns="table?.columns || []"
					:rows="table?.rows || []"
					:state="table_state"
					:detail="m.error.value || ''"
					:actions="m.error_retry.value ? null : []"
					:total="table ? table.total : null"
					:total_capped="!!table?.total_capped"
					:sort="m.is_formula.value ? null : m.sort.value"
					:sortable="!m.is_formula.value"
					:doctype="table?.records ? m.doc.document_type || null : null"
					:more_loading="loading_more"
					data-metric="table"
					@sort="(v) => (m.sort.value = v)"
					@more="(loading_more = true), m.refresh({ more: true })"
					@action="(k) => k === 'retry' && m.refresh()"
				/>
			</main>
		</div>

		<MetricAbout
			v-if="about_at && m.info.value"
			:anchor="about_at"
			:info="m.info.value"
			:where_used="m.where_used"
			:shows="converted"
			@close="menu_closed('about')"
		/>
		<AddToDashboard
			v-if="add_at && m.name.value"
			:anchor="add_at"
			:prepare="number_chart"
			:width="METRIC_CARD_WIDTH"
			@close="menu_closed('add')"
		/>
		<SaveMetricDialog
			:open="Boolean(naming)"
			:doc="naming?.doc || null"
			:name="naming?.name || ''"
			@saved="named"
			@update:open="(v) => !v && (naming = null)"
		/>
		<DiscardDialog
			:open="discarding"
			:description="
				m.is_new.value
					? __('The new metric is not saved.')
					: __('The metric goes back to how it was saved.')
			"
			@update:open="(v) => !v && discard_question.answer(false)"
			@discard="discard_question.answer(true)"
		/>
		<RenameDialog v-model:open="renaming" :name="m.name.value || ''" @renamed="renamed" />
		<ShipDialog
			v-model:open="shipping"
			doctype="Metric"
			:name="m.name.value || ''"
			@shipped="shipped"
		/>
		<DeleteDialog
			v-model:open="deleting"
			:title="m.title.value"
			:holders="holders"
			:words="delete_words"
			:busy="busy"
			:error="delete_error"
			data-metric="delete"
			@delete="remove"
		/>
		<ChangeWarning
			v-model:open="warning"
			:title="m.title.value"
			:used="used"
			:values="values"
			:saving="saving"
			:error="save_error"
			@save="store"
			@save_new="save_new"
		/>
	</div>
</template>
