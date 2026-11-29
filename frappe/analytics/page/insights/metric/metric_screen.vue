<script setup>
// The metric's page: the builder page in metric mode. The number at any time
// over its chart by month, over the rows it counts; the panel on the right (metric_panel.vue).
// One who may write the Metric changes it in place and saves; a change to a metric in use warns
// first with what uses it and the number before and after. A reader sees the same page with
// nothing to change.
//
// Mounted by the Insights page for /desk/insights/metrics/<name> and /desk/insights/metrics/new.
import { computed, ref, watch } from "vue";
import { Alert, Badge, call } from "frappe-ui";
import { useHost } from "@framework/ui/island";
import { translate as __ } from "@framework/ui/utils";

import AnalyticsChart from "../chart/chart.vue";
import { write_chart } from "../charts.js";
import DiscardDialog from "../discard_dialog.vue";
import EmptyState from "../empty_state.vue";
import BuilderPage from "../builder_shell/builder_page.vue";
import ResultTable from "../builder_shell/result_table.vue";
import SaveMetricDialog from "../builder_shell/save_metric_dialog.vue";
import NewDashboardDialog from "../new_dashboard_dialog.vue";
import AddToDashboard from "../explore/add_to_dashboard.vue";
import { dashboard_href, explore_href, go, metric_href } from "../explore_link.js";
import { ask_before_leaving, pending_question } from "../leave_guard.js";
import ChangeWarning from "./change_warning.vue";
import MetricAbout from "./metric_about.vue";
import MetricPanel from "./metric_panel.vue";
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

const number = computed(() => m.number.value);
// amounts of several currencies added up with no reading per currency (a formula's parts): said
// plainly, with what to do, and the table prints them as plain numbers, not in one currency
const plain = (c) => (c.mixed_currency ? { ...c, fieldtype: "Float", format: "Number" } : c);
const mixed_hint = computed(() => {
	const r = number.value;
	const c = r?.columns.find((x) => x.kind === "metric");
	if (!c?.mixed_currency || r.currency_split) return null;
	return {
		hint: true,
		message: m.is_formula.value
			? __(
					"Its parts add up amounts in several currencies. Open a part to read it by company."
			  )
			: __("This adds up amounts in several currencies. Add a Company filter to read one."),
	};
});
const show_chart = computed(
	() => m.has_chart.value && Boolean(m.by_month.value?.rows?.length) && !m.error.value
);
const table = computed(() => {
	if (m.is_formula.value) {
		// a formula has no rows of its own: its value by month
		const r = m.by_month.value;
		return r
			? { columns: r.columns.map(plain), rows: r.rows, total: r.rows.length, records: false }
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

// -- the head's menus: About and Add to Dashboard open under their buttons

const about_at = ref(null);
const add_at = ref(null);
const new_dashboard = ref(false);
const new_dashboard_chart = ref(null);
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

// a dashboard shows charts: the metric goes on as a Number chart of it
async function number_chart() {
	const chart = await write_chart({
		title: m.title.value,
		chart_type: "Number",
		spec: { version: 1, metrics: [{ metric: m.name.value }] },
	});
	return [chart];
}
async function to_new_dashboard() {
	try {
		new_dashboard_chart.value = (await number_chart())[0];
		new_dashboard.value = true;
	} catch (e) {
		host.notify?.(e.messages?.join(" ") || e.message, "red");
	}
}
function added(name) {
	host.notify?.(__("Added to {0}", [name]), "green");
	go(host, dashboard_href(name));
}

// -- saving

const naming = ref(null); // {doc, name}: the Metric Name dialog
const warning = ref(false);
const used = ref(null);
const values = ref(null);
const saving = ref(false);
const save_error = ref("");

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
		save_error.value = e.messages?.join(" ") || e.message;
	}
}
async function store() {
	saving.value = true;
	save_error.value = "";
	try {
		await m.save();
		warning.value = false;
		host.notify?.(__("Saved"), "green");
	} catch (e) {
		const text = e.messages?.join(" ") || e.message;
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
const explore_link = computed(() =>
	explore_href({ doctype: m.doc.document_type || undefined, metric: m.name.value })
);

function report() {
	emit("title", m.title.value);
	if (m.load_error.value || !m.ready.value) return emit("actions", []);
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
	// Explore opens on one DocType's rows: a formula has none of its own
	const explorable = saved && !m.is_formula.value;
	if (explorable && !writer)
		actions.push({
			label: __("Explore"),
			icon: "compass",
			kind: "button",
			onClick: () => go(host, explore_link.value),
		});
	if (saved)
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
			disabled: !m.dirty.value,
			onClick: save,
		});
	if (saved) {
		if (writer && explorable)
			actions.push({ label: __("Explore"), onClick: () => go(host, explore_link.value) });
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
		m.is_new.value,
		panel_open.value,
		m.doc.document_type,
		m.is_formula.value,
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
	if (m.is_new.value) return Boolean(m.doc.document_type || m.doc.formula);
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
		<EmptyState
			v-if="m.load_error.value"
			icon="lucide-circle-alert"
			:title="__('This metric could not open')"
			:description="m.load_error.value"
		/>
		<BuilderPage
			v-else-if="m.ready.value"
			:panel_open="panel_open"
			:show_chart="show_chart"
			:tabs="['Data']"
		>
			<template #notes>
				<Alert
					v-if="m.restored.value"
					theme="blue"
					:title="__('Your unsaved changes are back.')"
					:primary-action="{ label: __('Discard'), onClick: m.discard }"
					dismissible
					@dismiss="m.restored.value = false"
				/>
				<div
					class="relative min-h-[84px] shrink-0 rounded-5 border border-outline-gray-2 px-4 py-3"
					data-metric="number"
				>
					<Badge
						v-if="m.doc.certified && !m.is_new.value"
						class="absolute right-3 top-3"
						theme="blue"
						:label="__('Certified')"
						data-metric="certified-badge"
					/>
					<AnalyticsChart
						chart_type="Number"
						:columns="number?.columns || []"
						:rows="number?.rows || []"
						:currency_split="number?.currency_split"
						:title="m.is_new.value ? '' : m.title.value"
						:subtitle="__('Any time')"
						:loading="!number && m.loading.value"
						:error="m.error.value || mixed_hint"
						:card="false"
					/>
				</div>
			</template>
			<template #chart>
				<div class="h-full" data-metric="chart">
					<AnalyticsChart
						chart_type="Bar"
						:columns="m.by_month.value.columns"
						:rows="m.by_month.value.rows"
						:partial="m.by_month.value.partial"
						:currency_split="m.by_month.value.currency_split"
						:card="false"
					/>
				</div>
			</template>

			<EmptyState
				v-if="m.error.value"
				icon="lucide-circle-alert"
				:title="__('Could not show this')"
				:description="m.error.value"
			/>
			<EmptyState
				v-else-if="!m.is_formula.value && !m.doc.document_type"
				icon="lucide-file-text"
				:title="__('Pick a Source')"
				:description="__('The DocType whose rows the metric counts or adds up')"
			/>
			<ResultTable
				v-else
				:columns="table?.columns || []"
				:rows="table?.rows || []"
				:total="table ? table.total : null"
				:total_capped="!!table?.total_capped"
				:sort="m.is_formula.value ? null : m.sort.value"
				:loading="m.loading.value"
				:records="Boolean(table?.records)"
				:doctype="m.doc.document_type || null"
				:page_size="m.page_size.value"
				data-metric="table"
				@sort="(v) => (m.sort.value = v)"
				@more="m.refresh({ more: true })"
				@page-size="(n) => (m.page_size.value = n)"
			/>

			<template #data_tab>
				<MetricPanel :m="m" />
			</template>
		</BuilderPage>

		<MetricAbout
			v-if="about_at && m.info.value"
			:anchor="about_at"
			:info="m.info.value"
			:where_used="m.where_used"
			@close="menu_closed('about')"
		/>
		<AddToDashboard
			v-if="add_at && m.name.value"
			:anchor="add_at"
			:prepare="number_chart"
			@new="to_new_dashboard"
			@close="menu_closed('add')"
		/>
		<NewDashboardDialog
			v-model:open="new_dashboard"
			:chart="new_dashboard_chart"
			@created="added"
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
