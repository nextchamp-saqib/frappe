<script setup>
// A Dataset's page (choice 24 A), as a Metric's is drawn: its query and the rows it gives at the
// left; Columns, Readers and Description in the panel on the right (dataset_panel.vue). A System
// Manager writes the query, runs it (Ctrl+Enter), confirms each column's type and saves. Anyone
// else who may read it sees its name, description, columns and rows, never its SQL.
//
// Mounted by the Insights page for /desk/insights/datasets/<name> and /desk/insights/datasets/new.
import { computed, reactive, ref, shallowRef, watch } from "vue";
import { Alert, call } from "frappe-ui";
import { useHost } from "@framework/ui/island";
import { translate as __ } from "@framework/ui/utils";
import { error_text, is_changed_since, is_permission_error } from "../errors.js";

import DeleteDialog from "../delete_dialog.vue";
import DiscardDialog from "../discard_dialog.vue";
import PanelTabs from "../builder_shell/panel_tabs.vue";
import ResultState from "../builder_shell/result_state.vue";
import ResultView from "../explore/result_view.vue";
import { read_from_query } from "../explore/state.js";
import SaveMetricDialog from "../builder_shell/save_metric_dialog.vue";
import RenameDialog from "../metric/rename_dialog.vue";
import { metric_holders } from "../in_use.js";
import { ask_before_leaving, pending_question } from "../leave_guard.js";
import {
	dataset_href,
	explore_href,
	go,
	refused_detail,
	refused_go,
	refused_ways,
} from "../explore_link.js";
import DatasetPanel from "./dataset_panel.vue";
import SqlBox from "./sql_box.vue";
import { column_problem, merge_columns, stored_columns } from "./columns.js";
import { refusal } from "./refusals.js";

const props = defineProps({
	route: { type: Array, default: () => [] },
	query: { type: Object, default: () => ({}) },
});
const emit = defineEmits(["title", "actions"]);
const host = useHost();
const panel_open = ref(true);

const name = computed(() => (props.route[0] ? decodeURIComponent(props.route[0]) : "new"));
const is_new = computed(() => name.value === "new");

// -- the Dataset as the page holds it

const ready = ref(false);
const load_error = ref("");
const refused = ref("");
const can_write = ref(false);
const doc = reactive({ dataset_name: "", description: null, query: "", columns: [], roles: [] });
// another database it reads, by its Data Source's title, and whether it reads one table there: their
// screens come later, so this page runs and saves them as they are
const source = ref(null);
const table = ref(null);
let full = null; // the document as last read or saved, for Save
const snapshot = ref("");
const reads = ref([]);
const state = () =>
	JSON.stringify({
		query: doc.query,
		description: doc.description || null,
		columns: stored_columns(doc.columns),
		roles: doc.roles,
	});
const dirty = computed(() => ready.value && state() !== snapshot.value);

// -- a run of the query: its first rows, how many and how long, or its refusal
const run = shallowRef(null);
const run_error = ref(null);
const ran = ref(null); // the query as it was run
const running = ref(false);
const stale = computed(() => ran.value !== null && ran.value !== doc.query);

// -- what a reader sees: the rows as Explore reads them
const rows = shallowRef(null);
const rows_error = ref("");
const more_loading = ref(false);

let loading = 0;
async function load() {
	const mine = ++loading;
	ready.value = false;
	load_error.value = refused.value = "";
	run.value = rows.value = run_error.value = ran.value = null;
	rows_error.value = "";
	full = null;
	reads.value = [];
	Object.assign(doc, { dataset_name: "", description: null, query: "", columns: [], roles: [] });
	source.value = null;
	table.value = null;
	if (is_new.value) {
		const r = await call("frappe.client.has_permission", {
			doctype: "Dataset",
			docname: "",
			perm_type: "create",
		}).catch(() => null);
		if (mine !== loading) return;
		can_write.value = Boolean(r?.has_permission);
		snapshot.value = state();
		ready.value = true;
		return;
	}
	let d;
	try {
		d = await call("frappe.analytics.api.get_dataset", { name: name.value });
	} catch (e) {
		if (mine !== loading) return;
		// a reader without the role meets the lock a DocType's reader meets (choice 25 A)
		if (is_permission_error(e))
			refused.value = __("You cannot read {0}", [__("Dataset {0}", [name.value])]);
		else load_error.value = error_text(e, __);
		ready.value = true;
		return;
	}
	if (mine !== loading) return;
	can_write.value = Boolean(d.can_write);
	took(d);
	ready.value = true;
	if (can_write.value) run_query();
	else read_rows();
}
// what get_dataset gave, or a save answered: the page's copy and the snapshot it is compared with
function took(d) {
	full = d.doc || null;
	Object.assign(doc, {
		dataset_name: d.name,
		description: d.description || null,
		query: full?.query || "",
		columns: (full?.columns || d.columns || []).map((c) => ({
			fieldname: c.fieldname,
			label: c.label || c.fieldname,
			fieldtype: c.fieldtype,
			options: c.options || null,
		})),
		roles: (full?.roles || []).map((r) => r.role),
	});
	source.value = d.data_source || full?.data_source || null;
	table.value = full?.kind === "Table" ? full.table : null;
	if (d.reads) reads.value = d.reads;
	snapshot.value = state();
}
watch(name, load, { immediate: true });

async function run_query() {
	if (!can_write.value || running.value) return;
	const query = doc.query;
	if (!table.value && !query.trim()) {
		run.value = null;
		ran.value = query;
		run_error.value = { kind: "empty", message: __("Write a SELECT first"), detail: "" };
		return;
	}
	running.value = true;
	try {
		const out = await call("frappe.analytics.api.run_dataset_query", {
			query,
			data_source: source.value,
			kind: table.value ? "Table" : "SQL",
			table: table.value,
		});
		run.value = out;
		run_error.value = null;
		// a run keeps what was said of a column it still gives, and types a new one as it guessed
		doc.columns = merge_columns(doc.columns, out.columns);
		reads.value = out.reads || [];
	} catch (e) {
		run.value = null;
		run_error.value = refusal(error_text(e, __), query, __);
	} finally {
		ran.value = query;
		running.value = false;
	}
}

async function read_rows({ more = false } = {}) {
	const start = more ? rows.value?.rows.length || 0 : 0;
	if (more) more_loading.value = true;
	try {
		const out = await call("frappe.analytics.api.get_rows", {
			rows: {
				version: 2,
				source: { dataset: name.value },
				columns: doc.columns.map((c) => c.fieldname),
			},
			start,
			limit: 20,
		});
		rows.value = more ? { ...out, rows: [...rows.value.rows, ...out.rows] } : out;
		rows_error.value = "";
	} catch (e) {
		rows_error.value = error_text(e, __);
	} finally {
		more_loading.value = false;
	}
}

// -- the rows on screen: a run's first rows under the columns as they are typed now
const shown = computed(() => {
	if (!can_write.value) {
		const r = rows.value;
		return r
			? {
					columns: r.columns,
					rows: r.rows,
					total: r.total,
					pages: true,
					read_from: read_from_query(r.dataset_reads, __),
			  }
			: null;
	}
	const r = run.value;
	if (!r) return null;
	const at = Object.fromEntries(r.columns.map((c, i) => [c.fieldname, i]));
	const columns = doc.columns
		.filter((c) => c.fieldname in at)
		.map((c) => {
			const column = { name: c.fieldname, label: c.label, fieldtype: c.fieldtype };
			if (c.fieldtype === "Currency" && /^[A-Z]{3}$/.test(c.options || ""))
				column.currency = c.options;
			else if (c.fieldtype === "Currency" && c.options in at)
				column.currency_field = c.options;
			else if (c.fieldtype === "Currency") column.fieldtype = "Float";
			return column;
		});
	return {
		columns,
		rows: r.rows.map((row) => columns.map((c) => row[at[c.name]])),
		total: r.total,
		pages: false,
	};
});
const said = computed(() => {
	if (stale.value) return __("Changed since the last run");
	const r = run.value;
	if (!r) return "";
	const n = r.total.toLocaleString(host.locale || undefined);
	return r.total === 1
		? __("1 row · read in {0} s", [r.seconds])
		: __("{0} rows · read in {1} s", [n, r.seconds]);
});
const table_state = computed(() => {
	if (can_write.value) return shown.value?.rows.length ? "rows" : "empty";
	if (rows_error.value) return "failed";
	if (!rows.value) return "loading";
	return rows.value.rows.length ? "rows" : "empty";
});

// -- Save
const why_not_save = computed(() => {
	if (!table.value && !doc.query.trim()) return __("Write a query first");
	if (run_error.value && !stale.value)
		return __("The query is refused: change it and run it again");
	if (!run.value || stale.value)
		return ran.value === null ? __("Run the query first") : __("Run the changed query first");
	for (const c of doc.columns) {
		const problem = column_problem(c, doc.columns, __);
		if (problem) return __("Column {0}: {1}", [c.label || c.fieldname, problem]);
	}
	return "";
});
const naming = ref(null); // the Save Dataset dialog's document
const saving = ref(false);
const changed_since = ref(false);
const saved_as = ref(null);
watch(name, () => (saved_as.value = null));
function payload() {
	return {
		query: doc.query,
		description: doc.description || null,
		columns: stored_columns(doc.columns),
		roles: doc.roles.map((role) => ({ role })),
	};
}
async function save() {
	if (why_not_save.value) return;
	if (is_new.value) {
		naming.value = payload();
		return;
	}
	saving.value = true;
	try {
		const out = await call("frappe.client.save", { doc: { ...full, ...payload() } });
		took({
			name: out.name,
			description: out.description,
			doc: out,
			reads: reads.value,
		});
		changed_since.value = false;
		host.notify?.(__("Saved"), "green");
	} catch (e) {
		if (is_changed_since(e)) changed_since.value = true;
		else host.notify?.(error_text(e, __), "red");
	} finally {
		saving.value = false;
	}
}
function named(n) {
	host.notify?.(__("Saved as Dataset {0}", [n]), "green");
	saved_as.value = n;
	go(host, dataset_href(n), { replace: true });
}
async function reload() {
	if (dirty.value && !(await discard_question.ask())) return;
	changed_since.value = false;
	await load();
}

// -- Rename and Delete, the writer's, from the head's menu
const renaming = ref(false);
const deleting = ref(false);
const delete_error = ref("");
const holders = ref(null);
const busy = ref(false);
const delete_words = {
	asking: __("Looking for the charts and metrics that read it…"),
	held: __("These charts and metrics read it. Remove it from them first:"),
	unread: (n) =>
		n === 1
			? __("1 more that you cannot read reads it.")
			: __("{0} more that you cannot read read it.", [n]),
	free: __("No chart or metric reads it. This cannot be undone."),
};
function ask_delete() {
	delete_error.value = "";
	holders.value = null;
	deleting.value = true;
	call("frappe.analytics.api.dataset_used_in", { name: name.value })
		.then((used) => (holders.value = metric_holders(used || {})))
		.catch((e) => {
			holders.value = metric_holders({});
			delete_error.value = error_text(e, __);
		});
}
async function remove() {
	busy.value = true;
	delete_error.value = "";
	try {
		await call("frappe.client.delete", { doctype: "Dataset", name: name.value });
		deleting.value = false;
		saved_as.value = name.value;
		host.notify?.(__("Deleted {0}", [name.value]), "green");
		go(host, "/desk/insights/datasets", { replace: true });
	} catch (e) {
		delete_error.value = error_text(e, __) || __("Could not delete the dataset");
	} finally {
		busy.value = false;
	}
}
function rename() {
	if (dirty.value) {
		host.notify?.(__("Save or discard your changes before you rename the dataset"), "orange");
		return;
	}
	renaming.value = true;
}
function renamed(n) {
	host.notify?.(__("Renamed to {0}", [n]), "green");
	go(host, dataset_href(n), { replace: true });
}
async function copy_link() {
	const link = `${host.base_url || window.location.origin}${dataset_href(name.value)}`;
	try {
		await navigator.clipboard.writeText(link);
		host.notify?.(__("Link copied"), "green");
	} catch {
		host.notify?.(link, "blue");
	}
}

// -- the page head: Desk's, from what the page reports (decision 0010)
const title = computed(() => (is_new.value ? __("New Dataset") : doc.dataset_name || name.value));
function report() {
	emit("title", title.value);
	if (!ready.value || load_error.value || refused.value || (is_new.value && !can_write.value))
		return emit("actions", []);
	const saved = !is_new.value;
	const actions = [];
	if (saved)
		actions.push({
			label: __("Explore"),
			icon: "compass",
			kind: "button",
			onClick: () => go(host, explore_href({ dataset: name.value })),
		});
	actions.push({
		label: panel_open.value ? __("Hide panel") : __("Show panel"),
		icon: panel_open.value ? "panel-right-close" : "panel-right-open",
		kind: "icon",
		onClick: () => (panel_open.value = !panel_open.value),
	});
	if (can_write.value)
		actions.push({
			label: __("Save"),
			icon: "save",
			kind: "primary",
			disabled: Boolean(why_not_save.value) || (saved && !dirty.value) || saving.value,
			title: why_not_save.value || undefined,
			onClick: save,
		});
	if (saved) {
		if (can_write.value) {
			actions.push({ label: __("Rename"), onClick: rename });
			actions.push({ label: __("Delete"), onClick: ask_delete });
		}
		actions.push({ label: __("Copy Link"), onClick: copy_link });
		if (can_write.value)
			actions.push({
				label: __("Open as form"),
				onClick: () => host.navigate?.(`/desk/dataset/${encodeURIComponent(name.value)}`),
			});
	}
	emit("actions", actions);
}
watch(
	() => [
		title.value,
		ready.value,
		load_error.value,
		refused.value,
		can_write.value,
		dirty.value,
		why_not_save.value,
		saving.value,
		panel_open.value,
	],
	report,
	{ immediate: true }
);

// -- unsaved work: every way off the page asks first (leave_guard.js)
const discarding = ref(false);
const discard_question = pending_question(discarding);
function unsaved() {
	if (!ready.value || !can_write.value || saved_as.value) return false;
	return is_new.value ? Boolean(doc.query.trim()) : dirty.value;
}
ask_before_leaving(host, unsaved, () => discard_question.ask());

const readonly_note = __("Read only. System Manager can change it.");
const columns_empty = computed(() =>
	run_error.value
		? __("Its columns show again when the query runs")
		: __("Run the query to find its columns")
);
</script>

<template>
	<div class="h-full" data-dataset="root">
		<ResultState v-if="!ready" kind="loading" />
		<ResultState
			v-else-if="load_error"
			kind="failed"
			:message="__('This dataset could not open')"
			:detail="load_error"
			:actions="[{ key: 'retry', label: __('Retry'), icon: 'lucide-rotate-cw' }]"
			data-dataset="failed"
			@action="load"
		/>
		<ResultState
			v-else-if="refused"
			kind="refused"
			:message="refused"
			:detail="refused_detail(__)"
			:actions="refused_ways(__)"
			data-dataset="refused"
			@action="(k) => refused_go(host, k)"
		/>
		<ResultState
			v-else-if="is_new && !can_write"
			kind="refused"
			:message="__('You cannot make a Dataset')"
			:detail="
				__('A Dataset reads the database with SQL, so only a System Manager writes one.')
			"
			:actions="refused_ways(__)"
			data-dataset="refused"
			@action="(k) => refused_go(host, k)"
		/>
		<!-- the panel first, so Tab reaches it before the rows; drawn on the right, under on a phone -->
		<div
			v-else
			class="builder-page flex h-full min-h-0 w-full flex-col overflow-y-auto bg-surface-base"
			data-builder-page
		>
			<PanelTabs v-if="panel_open" :tabs="['Data']" class="builder-panel">
				<template #Data>
					<DatasetPanel
						:doc="doc"
						:can_write="can_write"
						:columns_ready="!can_write || !run_error || stale"
						:columns_empty="columns_empty"
						:reads="reads"
						:total="run && !stale ? run.total : null"
						:readonly_note="readonly_note"
					/>
				</template>
			</PanelTabs>

			<main
				class="builder-result flex min-w-0 flex-1 flex-col gap-3 px-4 pb-3 pt-3"
				:aria-label="__('Result')"
				data-builder-main
			>
				<Alert
					v-if="changed_since"
					theme="amber"
					:title="__('This dataset has been modified after you opened it')"
					:description="__('Your changes are not saved. Reload to see the latest.')"
					:primary-action="{ label: __('Reload'), onClick: reload }"
					data-dataset="stale"
				/>
				<p v-if="source" class="text-sm text-ink-gray-6" data-dataset="source">
					{{
						can_write && table
							? __("Reads table {0} of Data Source {1}", [table, source])
							: __("Reads Data Source {0}", [source])
					}}
				</p>
				<SqlBox
					v-if="can_write && !table"
					v-model="doc.query"
					:rows="6"
					:running="running"
					:said="said"
					@run="run_query"
				/>

				<template v-if="can_write">
					<ResultState
						v-if="running && !run"
						kind="loading"
						class="min-h-[16rem] rounded-4 border border-outline-gray-2"
					/>
					<ResultState
						v-else-if="run_error"
						kind="refused"
						class="min-h-[16rem]"
						:icon="run_error.kind === 'empty' ? 'lucide-square-pen' : undefined"
						:message="run_error.message"
						:detail="run_error.detail"
						:actions="[]"
						:data-refusal="run_error.kind"
						data-dataset="refusal"
					/>
					<ResultState
						v-else-if="!run"
						kind="empty"
						icon="lucide-play"
						class="min-h-[16rem]"
						:message="__('Run the query to see its rows')"
						:detail="
							__(
								'Its columns are found from what it gives, and you confirm their types.'
							)
						"
						:actions="[]"
						data-dataset="not-run"
					/>
					<ResultView
						v-else
						class="min-h-[320px]"
						:class="
							running ? 'opacity-40 transition-opacity delay-150 duration-200' : ''
						"
						:columns="shown.columns"
						:rows="shown.rows"
						:state="table_state"
						:message="__('The query gives no rows')"
						:total="shown.total"
						data-dataset="rows"
					/>
				</template>
				<ResultView
					v-else
					class="min-h-[320px]"
					:columns="shown?.columns || []"
					:rows="shown?.rows || []"
					:state="table_state"
					:message="__('It gives no rows')"
					:detail="rows_error"
					:total="shown ? shown.total : null"
					:read_from="shown?.read_from || ''"
					:pages="true"
					:more_loading="more_loading"
					data-dataset="rows"
					@more="read_rows({ more: true })"
					@action="(k) => k === 'retry' && read_rows()"
				/>
			</main>
		</div>

		<SaveMetricDialog
			doctype="Dataset"
			:open="Boolean(naming)"
			:doc="naming"
			@saved="named"
			@update:open="(v) => !v && (naming = null)"
		/>
		<DiscardDialog
			:open="discarding"
			:description="
				is_new
					? __('The new dataset is not saved.')
					: __('The dataset goes back to how it was saved.')
			"
			@update:open="(v) => !v && discard_question.answer(false)"
			@discard="discard_question.answer(true)"
		/>
		<RenameDialog v-model:open="renaming" doctype="Dataset" :name="name" @renamed="renamed" />
		<DeleteDialog
			v-model:open="deleting"
			:title="name"
			:holders="holders"
			:words="delete_words"
			:busy="busy"
			:error="delete_error"
			data-dataset="delete"
			@delete="remove"
		/>
	</div>
</template>
