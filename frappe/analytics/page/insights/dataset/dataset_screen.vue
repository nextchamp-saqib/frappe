<script setup>
// A Dataset's page (choice 24 A), as a Metric's is drawn: its query and the rows it gives at the
// left; Columns, Readers and Description in the panel on the right (dataset_panel.vue). A System
// Manager writes the query, runs it (Ctrl+Enter), confirms each column's type and saves. Anyone
// else who may read it sees its name, description, columns and rows, never its SQL.
//
// Mounted by the Insights page for /desk/insights/datasets/<name> and /desk/insights/datasets/new.
import { computed, onBeforeUnmount, reactive, ref, shallowRef, watch } from "vue";
import { Alert, Button, call, Dropdown, FileUploader, TabButtons } from "frappe-ui";
import { useHost } from "@framework/ui/island";
import { translate as __ } from "@framework/ui/utils";
import { error_text, is_changed_since, is_permission_error } from "../errors.js";

import DeleteDialog from "../delete_dialog.vue";
import DiscardDialog from "../discard_dialog.vue";
import PanelTabs from "../builder_shell/panel_tabs.vue";
import PickerPopover from "../builder_shell/picker_popover.vue";
import ResultState from "../builder_shell/result_state.vue";
import ResultView from "../explore/result_view.vue";
import { as_of_words, oldest_stored, rows_from } from "./stored_words.js";
import { wait_refresh } from "./refresh.js";
import { relative_time, today } from "../dates.js";
import { limited_note } from "../chart/chart_config.js";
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
import { copy_href, standard_menu, standard_note } from "../standard.js";
import ShipDialog from "../ship_dialog.vue";
import { use_ship } from "../use_ship.js";
import DatasetPanel from "./dataset_panel.vue";
import SqlBox from "./sql_box.vue";
import { column_problem, merge_columns, stored_columns } from "./columns.js";
import { refusal } from "./refusals.js";
import { failure_actions, read_failure } from "../data_source/words.js";
import { input_alias, input_label } from "./inputs.js";
import { uploads_folder } from "../uploads.js";

const props = defineProps({
	route: { type: Array, default: () => [] },
	query: { type: Object, default: () => ({}) },
});
const emit = defineEmits(["title", "actions"]);
const host = useHost();
const panel_open = ref(true);

const name = computed(() => props.route[0] || "new");
const is_new = computed(() => name.value === "new");

// -- the Dataset as the page holds it

const ready = ref(false);
const load_error = ref("");
const refused = ref("");
const can_write = ref(false);
// a Dataset made from a chart's steps (ticket 225): its steps, Live or Stored, and whether the user
// may rename or delete it
const steps_spec = ref(null);
const steps_refresh = ref("Live");
const may_change = ref(false);
// a standard one says whose it is (`get_dataset` answers `standard`), any other who can change it
const changers = ref(null);
// a System Manager reads a standard one's query, which no one changes here
const shows_query = ref(false);
const doc = reactive({
	dataset_name: "",
	description: null,
	query: "",
	columns: [],
	// the column whose value names one row: what a Link of another Dataset matches
	key_column: null,
	// the column a Link to one of its rows shows in place of the key
	title_column: null,
	roles: [],
	refresh: "Live",
	refresh_every: "Daily",
	// a Query Dataset's: the Datasets its query reads, each by its name there ({dataset, alias})
	inputs: [],
});
// another database it reads, by its Data Source's title, and what it holds there: SQL in that
// database's own dialect, or one table read whole (choice 28 A); or, of kind Query, other Datasets
// its SQL reads in DuckDB's dialect (ticket 210)
const source = ref(null);
const kind = ref("SQL");
const table = ref(null);
// of kind File, its uploaded Parquet or CSV file, by its URL (K2)
const file = ref(null);
const file_label = computed(() =>
	file.value ? decodeURIComponent(file.value.split("/").pop()) : ""
);
let full = null; // the document as last read or saved, for Save
const site_doc = ref(null); // the same, for what is said of a Frappe site's DocType it reads
const snapshot = ref("");
const reads = ref([]);
// how its rows are kept, as saved (`stored_state`, a System Manager's), and a Refresh now asked
const stored_state = ref(null);
const refresh_asking = ref(false);
// a Query Dataset's roles that cannot read one of its inputs, as saved (R232)
const wider = ref([]);
let watching = 0;
const state = () =>
	JSON.stringify({
		query: doc.query,
		description: doc.description || null,
		columns: stored_columns(doc.columns),
		key_column: doc.key_column || null,
		title_column: doc.title_column || null,
		roles: doc.roles,
		source: source.value,
		kind: kind.value,
		table: table.value,
		file: file.value,
		refresh: doc.refresh,
		refresh_every: doc.refresh === "Stored" ? doc.refresh_every : null,
		inputs: kind.value === "Query" ? doc.inputs : [],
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
// a read of its source that failed: the card's words, and for a System Manager "Open <source>"
const rows_failed = ref(null);
// what each of One table and SQL held when it was left this visit, so going back gives it again
let left_kinds = {};
const more_loading = ref(false);

let loading = 0;
async function load() {
	const mine = ++loading;
	ready.value = false;
	load_error.value = refused.value = "";
	run.value = rows.value = run_error.value = ran.value = null;
	shows_query.value = false;
	rows_error.value = "";
	rows_failed.value = null;
	full = null;
	site_doc.value = null;
	reads.value = [];
	stored_state.value = null;
	Object.assign(doc, {
		dataset_name: "",
		description: null,
		query: "",
		columns: [],
		key_column: null,
		title_column: null,
		roles: [],
		refresh: "Live",
		refresh_every: "Daily",
		inputs: [],
	});
	wider.value = [];
	source.value = null;
	kind.value = "SQL";
	table.value = null;
	if (is_new.value) {
		// "New Dataset on it", from a Data Source's page: one of its tables, to begin with
		if (props.query.data_source) {
			source.value = props.query.data_source;
			kind.value = "Table";
			// a table picked on the Data Source's page
			if (props.query.table) table.value = props.query.table;
		}
		const may = await call("frappe.analytics.page.insights.api.can_make_dataset").catch(
			() => false
		);
		if (mine !== loading) return;
		can_write.value = Boolean(may);
		snapshot.value = state();
		ready.value = true;
		return;
	}
	let d;
	try {
		d = await call("frappe.analytics.page.insights.api.get_dataset", { name: name.value });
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
	// one made from a chart's steps is changed there: here it is read, and renamed or deleted
	steps_spec.value = d.spec || null;
	steps_refresh.value = d.refresh || "Live";
	may_change.value = Boolean(d.can_write);
	can_write.value = Boolean(d.can_write) && !d.spec;
	changers.value = d.standard ? { standard: d.standard, can_duplicate: d.can_duplicate } : null;
	took(d);
	ready.value = true;
	if (can_write.value) run_query();
	else read_rows();
}
// what get_dataset gave, or a save answered: the page's copy and the snapshot it is compared with
function took(d) {
	full = d.doc || null;
	site_doc.value = full;
	left_kinds = {};
	Object.assign(doc, {
		dataset_name: d.name,
		description: d.description || null,
		query: full?.query || "",
		columns: (full?.columns || d.columns || []).map((c) => ({
			fieldname: c.fieldname,
			label: c.label || c.fieldname,
			fieldtype: c.fieldtype,
			link_to: c.link_to || null,
			options: c.options || null,
			ignore_user_permissions: c.ignore_user_permissions ? 1 : 0,
			// what a saved result's column is of its steps: shown, never sent (its steps say it)
			grain: c.grain || null,
			metric: c.metric || null,
			level_date: c.level_date || null,
		})),
		key_column: full?.key_column || d.key_column || null,
		title_column: full?.title_column || null,
		roles: (full?.roles || []).map((r) => r.role),
		refresh: full?.refresh || "Live",
		refresh_every: full?.refresh_every || "Daily",
		inputs: (full?.inputs || []).map((i) => ({ dataset: i.dataset, alias: i.alias })),
	});
	wider.value = d.wider_readers || [];
	source.value = d.data_source || full?.data_source || null;
	kind.value = ["Table", "Query", "File"].includes(full?.kind) ? full.kind : "SQL";
	table.value = full?.kind === "Table" ? full.table : null;
	file.value = full?.kind === "File" ? full.file : null;
	if (d.reads) reads.value = d.reads;
	if (d.stored) took_stored(d.stored);
	shows_query.value =
		Boolean(full) &&
		!can_write.value &&
		!steps_spec.value &&
		!["Table", "File"].includes(kind.value);
	snapshot.value = state();
}
watch(name, load, { immediate: true });

// a Frappe site's DocType it reads (ticket 236): its columns are the sync's, read as declared
const site = computed(() => {
	const f = site_doc.value;
	if (!f?.source_doctype) return null;
	let entries = [];
	try {
		entries = JSON.parse(f.source_fields || "[]");
	} catch {
		entries = [];
	}
	return {
		doctype: f.source_doctype,
		parent: f.source_parent_doctype || null,
		source: f.data_source,
		synced_on: f.synced_on ? relative_time(f.synced_on, host.locale, host.timezone) : "",
		entries,
	};
});
async function run_query() {
	if (!can_write.value || running.value) return;
	const query = doc.query;
	if (kind.value === "Table" && !table.value) return;
	if (kind.value === "File" && !file.value) return;
	if (kind.value === "Query" && !doc.inputs.length) {
		run.value = null;
		ran.value = query;
		run_error.value = {
			kind: "empty",
			message: __("Pick a Dataset it reads first"),
			detail: __("Its query reads only the Datasets named above it, each by its name."),
		};
		return;
	}
	if (!["Table", "File"].includes(kind.value) && !query.trim()) {
		run.value = null;
		ran.value = query;
		run_error.value = { kind: "empty", message: __("Write a SELECT first"), detail: "" };
		return;
	}
	running.value = true;
	try {
		const out = await call("frappe.analytics.page.insights.api.run_dataset_query", {
			query,
			data_source: source.value,
			kind: kind.value,
			table: table.value,
			inputs: kind.value === "Query" ? JSON.stringify(doc.inputs) : null,
			file: kind.value === "File" ? file.value : null,
			dataset: site.value ? name.value : null,
			columns: site.value ? JSON.stringify(doc.columns.map((c) => c.fieldname)) : null,
		});
		run.value = out;
		run_error.value = null;
		// a run keeps what was said of a column it still gives, and types a new one as it guessed;
		// a DocType's Dataset reads the columns it declares
		if (!site.value) doc.columns = merge_columns(doc.columns, out.columns);
		reads.value = out.reads || [];
	} catch (e) {
		run.value = null;
		run_error.value = run_refusal(e, query);
	} finally {
		ran.value = query;
		running.value = false;
	}
}

// a refusal of a run in the page's words; a Data Source that failed, with Retry and the way to it;
// a table too big to read whole, with the way to SQL
function run_refusal(e, query) {
	// a query not yet saved that ran too long names no Dataset to open, so `read_failure` would say
	// only "a System Manager can see why" to the System Manager: its own words say what to do
	const failed = e?.exc_type === "DatasetTooSlow" ? null : read_failure(e, __("The table"), __);
	if (failed)
		return {
			kind: "source",
			failed: true,
			message: failed.message,
			detail: failed.detail,
			actions: failure_actions(failed, __),
			href: failed.open?.href,
		};
	const said = refusal(error_text(e, __), query, __);
	// a file has no query to change
	if (kind.value === "File") return { ...said, detail: __("Upload another file in its place.") };
	if (said.kind === "row_cap" && kind.value === "Table")
		return {
			...said,
			message: __("{0} has more than {1} rows, and a table is read whole", [
				table.value,
				(100000).toLocaleString(host.locale || undefined),
			]),
			detail: __("Write SQL that groups or filters it, so it gives fewer rows."),
			actions: [{ key: "sql", label: __("Write SQL instead"), icon: "lucide-square-pen" }],
		};
	return said;
}
function on_refusal(key) {
	if (key === "retry") run_query();
	if (key === "open" && run_error.value?.href) go(host, run_error.value.href);
	if (key === "sql") set_kind("SQL");
}

// -- the top row (choice 28 A): what it reads, what it holds there, and which table
const sources = ref(null); // the Data Sources, for the Reads menu: a System Manager's
function load_sources() {
	if (sources.value) return;
	call("frappe.analytics.page.insights.api.get_data_sources")
		.then((rows) => (sources.value = rows || []))
		.catch(() => (sources.value = []));
}
watch(can_write, (w) => w && load_sources(), { immediate: true });
const source_type = computed(
	() => sources.value?.find((s) => s.name === source.value)?.database_type || ""
);
const reads_menu = computed(() => [
	{
		group: __("Reads"),
		hideLabel: true,
		options: [
			{
				label: __("This site's database"),
				icon: source.value ? "lucide-database" : "lucide-check",
				onClick: () => set_source(null),
			},
			...(sources.value || []).map((s) => ({
				label: s.enabled ? s.name : __("{0} (turned off)", [s.name]),
				icon: source.value === s.name ? "lucide-check" : "lucide-database-zap",
				onClick: () => set_source(s.name),
			})),
			{
				label: __("Other Datasets"),
				icon: kind.value === "Query" ? "lucide-check" : "lucide-layers",
				onClick: () => set_kind("Query"),
			},
			{
				label: __("An uploaded file"),
				icon: kind.value === "File" ? "lucide-check" : "lucide-file",
				onClick: () => set_kind("File"),
			},
			{
				label: __("Connect another database…"),
				icon: "lucide-plus",
				onClick: () => go(host, "/desk/insights/data-sources/new"),
			},
		],
	},
]);
// an upload goes to the analytics folder, where one never saved is removed after a day (R373)
const uploads_to = ref(null);
watch(
	() => kind.value === "File",
	(file) => file && !uploads_to.value && uploads_folder().then((f) => (uploads_to.value = f)),
	{ immediate: true }
);
// an upload takes the file's place, and its rows are read at once
function uploaded(f) {
	file.value = f.file_url;
	forget_run();
	run_query();
}
function forget_run() {
	run.value = run_error.value = ran.value = null;
	doc.columns = [];
}
function set_source(name) {
	if (name === source.value && !["Query", "File"].includes(kind.value)) return;
	if (["Query", "File"].includes(kind.value)) set_kind("SQL");
	source.value = name;
	table.value = null;
	left_kinds = {};
	if (!name) kind.value = "SQL";
	forget_run();
}
const KINDS = [
	{ value: "Table", label: __("One table") },
	{ value: "SQL", label: __("SQL") },
];
function set_kind(k) {
	if (k === kind.value) return;
	left_kinds[kind.value] = {
		table: table.value,
		file: file.value,
		query: doc.query,
		columns: doc.columns,
		run: run.value,
		ran: ran.value,
		run_error: run_error.value,
	};
	const was = left_kinds[k];
	const from_table = table.value;
	// other Datasets are read on no database of their own, and its rows are always stored
	if (k === "Query") {
		source.value = null;
		doc.refresh = "Stored";
	}
	// a file's rows are its own, read on every view
	if (k === "File") {
		source.value = null;
		doc.refresh = "Live";
	}
	kind.value = k;
	table.value = was?.table ?? null;
	file.value = was?.file ?? null;
	doc.query = was?.query || (k === "SQL" && from_table ? `select *\nfrom ${from_table}` : "");
	run.value = was?.run ?? null;
	ran.value = was?.ran ?? null;
	run_error.value = was?.run_error ?? null;
	doc.columns = was?.columns ?? [];
}
const picker = ref(null);
function open_tables(e) {
	const el = e.currentTarget;
	const root = reactive({
		title: __("Tables of {0}", [source.value]),
		placeholder: __("Search tables"),
		hints: "always",
		loading: true,
		error: "",
		groups: [],
	});
	const ask = () => {
		Object.assign(root, { loading: true, error: "" });
		call("frappe.analytics.page.insights.api.get_source_tables", { name: source.value })
			.then((tables) => {
				root.groups = [
					{
						label: "",
						items: (tables || []).map((t) => ({
							key: t.name,
							label: t.name,
							hint:
								t.rows == null
									? ""
									: t.rows === 1
									? __("1 row")
									: __("{0} rows", [
											Number(t.rows).toLocaleString(
												host.locale || undefined
											),
									  ]),
							icon: "lucide-table-2",
							table: t.name,
						})),
					},
				];
			})
			.catch((err) => {
				const failed = read_failure(err, source.value, __);
				root.error = failed ? failed.message : error_text(err, __);
			})
			.finally(() => (root.loading = false));
	};
	root.retry = ask;
	ask();
	picker.value = { anchor: el, opener: el, root };
}
function picked({ item }) {
	if (item?.dataset) {
		picker.value = null;
		add_input(item.dataset);
		return;
	}
	if (!item?.table) return;
	// SQL that only reads the table that was picked before reads the one picked now
	const draft = left_kinds.SQL?.query;
	if (draft && /^select \*\nfrom \S+$/.test(draft)) delete left_kinds.SQL;
	table.value = item.table;
	forget_run();
	run_query();
}
// -- a Query Dataset's inputs: each a Dataset the page names, picked from those the writer reads
function open_inputs(e) {
	const el = e.currentTarget;
	const root = reactive({
		title: __("Datasets it reads"),
		placeholder: __("Search datasets"),
		loading: true,
		error: "",
		groups: [],
	});
	call("frappe.analytics.page.insights.api.get_datasets")
		.then((rows) => {
			const taken = new Set(doc.inputs.map((i) => i.dataset));
			root.groups = [
				{
					label: "",
					items: (rows || [])
						.filter((r) => r.name !== name.value && !taken.has(r.name))
						.map((r) => ({
							key: r.name,
							label: r.name,
							hint: r.description || "",
							icon: "lucide-database",
							dataset: r.name,
						})),
				},
			];
		})
		.catch((err) => (root.error = error_text(err, __)))
		.finally(() => (root.loading = false));
	picker.value = { anchor: el, opener: el, root, inputs: true };
}
function add_input(dataset) {
	const alias = input_alias(
		dataset,
		doc.inputs.map((i) => i.alias)
	);
	doc.inputs.push({ dataset, alias });
	if (!doc.query.trim()) doc.query = `select *\nfrom ${alias}`;
	run_query();
}
function remove_input(input) {
	doc.inputs.splice(doc.inputs.indexOf(input), 1);
	run.value = run_error.value = ran.value = null;
}
const input_menu = (input) => [
	{
		label: __("Open {0}", [input.dataset]),
		icon: "lucide-arrow-up-right",
		onClick: () => go(host, dataset_href(input.dataset)),
	},
	{ label: __("Remove"), icon: "lucide-x", onClick: () => remove_input(input) },
];

const sql_hint = computed(() =>
	kind.value === "Query"
		? __(
				"A SELECT in DuckDB's SQL over the Datasets above, each by its name: read-only, for at most 15 seconds. Its rows are stored: refreshed as set under Rows, and after each of theirs."
		  )
		: source.value
		? __(
				"A SELECT in {0}'s own SQL, run on {1}: read-only, for at most 15 seconds and 100,000 rows.",
				[source_type.value || __("its database"), source.value]
		  )
		: ""
);

async function read_rows({ more = false } = {}) {
	const start = more ? rows.value?.rows.length || 0 : 0;
	if (more) more_loading.value = true;
	try {
		const out = await call("frappe.analytics.page.insights.api.get_rows", {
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
		rows_failed.value = null;
	} catch (e) {
		rows_failed.value = read_failure(e, name.value, __);
		rows_error.value = rows_failed.value?.detail || error_text(e, __);
	} finally {
		more_loading.value = false;
	}
}

// a Live one made from steps keeps no rows: a time on its foot is its sources' stored rows'
function steps_read_from(reads) {
	const words = { today: today(host.timezone), locale: host.locale };
	const stored = steps_spec.value && steps_refresh.value === "Live" && oldest_stored(reads);
	return stored
		? __("its sources' rows as of {0}", [as_of_words(stored.as_of, words)])
		: rows_from(reads, __, words);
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
					// a reader whose User Permissions narrow the rows is told, in a chart's words
					read_from: [
						steps_read_from(r.dataset_reads),
						limited_note(r.limited_by, { __ }),
					]
						.filter(Boolean)
						.join(" · "),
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
	// how many rows: the table's footer says it
	const line = __("Read in {0} s", [r.seconds]);
	const out = r.left_out?.length || 0;
	if (!out) return line;
	return out === 1
		? __("{0} · 1 column left out", [line])
		: __("{0} · {1} columns left out", [line, out]);
});
// a table's columns a chart cannot name, left out of a Table Dataset: which, and the way to them
const left_out_why = computed(() =>
	run.value?.left_out?.length
		? __(
				"Left out: {0}. A column's name must be lower-case letters, digits and _. Use SQL to rename one: {1}",
				[run.value.left_out.join(", "), "select ... as total_amount"]
		  )
		: ""
);
const rows_failed_actions = computed(() => failure_actions(rows_failed.value, __));
const table_state = computed(() => {
	if (can_write.value) return shown.value?.rows.length ? "rows" : "empty";
	if (rows_error.value) return "failed";
	if (!rows.value) return "loading";
	return rows.value.rows.length ? "rows" : "empty";
});

// -- how its rows are kept (ticket 196): a System Manager's Refresh now, and the wait for it
const stored_changed = computed(
	() => ready.value && (stored_state.value?.refresh || "Live") !== doc.refresh
);
onBeforeUnmount(() => watching++);
function took_stored(state) {
	stored_state.value = state;
	if (state?.refreshing) watch_refresh(state);
}
async function read_stored() {
	if (is_new.value || !stored_state.value) return;
	try {
		took_stored(
			await call("frappe.analytics.page.insights.api.get_stored_state", { name: name.value })
		);
	} catch {
		// the line keeps what it said; the next visit asks again
	}
}
// a refresh is a background job: wait while it runs, then say how it ended
async function watch_refresh(state) {
	const mine = ++watching;
	const at = name.value;
	const ended = await wait_refresh(call, at, state, {
		alive: () => mine === watching && at === name.value,
	});
	if (!ended) return;
	stored_state.value = ended;
	if (ended.refreshing) return;
	if (ended.last_error) host.notify?.(__("The refresh failed"), "red");
	else host.notify?.(__("Refreshed"), "green");
}
async function refresh_now() {
	refresh_asking.value = true;
	try {
		took_stored(
			await call("frappe.analytics.page.insights.api.refresh_dataset", { name: name.value })
		);
	} catch (e) {
		host.notify?.(error_text(e, __), "red");
	} finally {
		refresh_asking.value = false;
	}
}

// -- Save
const why_not_save = computed(() => {
	if (kind.value === "Table" && !table.value) return __("Pick a table first");
	if (kind.value === "File" && !file.value) return __("Upload a file first");
	if (kind.value === "Query" && !doc.inputs.length) return __("Pick a Dataset it reads first");
	if (!["Table", "File"].includes(kind.value) && !doc.query.trim())
		return __("Write a query first");
	if (run_error.value && !stale.value)
		return kind.value === "File"
			? __("The file is refused: upload another")
			: __("The query is refused: change it and run it again");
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
		data_source: source.value,
		kind: kind.value,
		table: kind.value === "Table" ? table.value : null,
		file: kind.value === "File" ? file.value : null,
		query: ["Table", "File"].includes(kind.value) ? "" : doc.query,
		description: doc.description || null,
		columns: stored_columns(doc.columns),
		key_column: doc.columns.some((c) => c.fieldname === doc.key_column)
			? doc.key_column
			: null,
		title_column:
			doc.key_column && doc.columns.some((c) => c.fieldname === doc.title_column)
				? doc.title_column
				: null,
		roles: doc.roles.map((role) => ({ role })),
		// a Query Dataset's rows are always stored
		refresh: kind.value === "Query" ? "Stored" : kind.value === "File" ? "Live" : doc.refresh,
		refresh_every: doc.refresh_every,
		inputs: kind.value === "Query" ? doc.inputs.map((i) => ({ ...i })) : [],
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
		read_stored();
		if (kind.value === "Query")
			call("frappe.analytics.page.insights.api.get_dataset", { name: name.value })
				.then((d) => (wider.value = d.wider_readers || []))
				.catch(() => null);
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
	call("frappe.analytics.page.insights.api.dataset_used_in", { name: name.value })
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

// Ship with an app (developer mode): it keeps its name, and opens again as standard
const ship = use_ship(host, "Dataset", () => (ready.value && !is_new.value ? name.value : null));
const shipping = ref(false);
function shipped() {
	host.notify?.(__("Shipped {0}", [name.value]), "green");
	load();
	ship.ask();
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
		if (steps_spec.value)
			actions.push({
				label: __("Open its steps in Explore"),
				onClick: () => go(host, explore_href({ spec: steps_spec.value })),
			});
		if (can_write.value || may_change.value) {
			actions.push({ label: __("Rename"), onClick: rename });
			actions.push({ label: __("Delete"), onClick: ask_delete });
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
		changers.value,
		ship.may.value,
	],
	report,
	{ immediate: true }
);

// -- unsaved work: every way off the page asks first (leave_guard.js)
const discarding = ref(false);
const discard_question = pending_question(discarding);
function unsaved() {
	if (!ready.value || !can_write.value || saved_as.value) return false;
	return is_new.value ? Boolean(doc.query.trim() || table.value) : dirty.value;
}
ask_before_leaving(host, unsaved, () => discard_question.ask());

const readonly_note = computed(
	() =>
		standard_note(changers.value, __) ||
		(steps_spec.value ? __("Read only") : __("Read only. System Manager can change it."))
);
// a standard one is changed as a copy, which opens in its place
async function duplicate() {
	try {
		const out = await call("frappe.analytics.page.insights.api.duplicate", {
			doctype: "Dataset",
			name: name.value,
		});
		go(host, copy_href("Dataset", out.name));
	} catch (e) {
		host.notify?.(error_text(e, __), "red");
	}
}
const columns_empty = computed(() => {
	if (kind.value === "File")
		return run_error.value
			? __("Its columns show when a file is read")
			: __("Upload a file to find its columns");
	if (kind.value === "Table")
		return run_error.value
			? __("Its columns show when a table is read")
			: __("Pick a table to find its columns");
	return run_error.value
		? __("Its columns show again when the query runs")
		: __("Run the query to find its columns");
});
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
						:total="shown ? shown.total : null"
						:readonly_note="readonly_note"
						:copy_action="
							changers?.standard && changers.can_duplicate ? duplicate : null
						"
						:stored_state="stored_state"
						:stored_changed="stored_changed"
						:refresh_asking="refresh_asking"
						:query_kind="kind === 'Query'"
						:file_kind="kind === 'File'"
						:wider="wider"
						:site="site"
						@refresh="refresh_now"
						@added="run_query"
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
				<!-- a writer's top row: what it reads, what it holds there, and which table (28 A) -->
				<p
					v-if="can_write && site && run && said"
					class="text-right text-sm tabular-nums text-ink-gray-5"
					data-dataset="table-said"
				>
					{{ said }}
				</p>
				<div
					v-else-if="can_write && !site"
					class="flex flex-wrap items-center gap-2"
					data-dataset="top-row"
				>
					<span class="text-sm text-ink-gray-6">{{ __("Reads") }}</span>
					<Dropdown :options="reads_menu" align="start">
						<Button
							:icon-left="
								kind === 'Query'
									? 'lucide-layers'
									: kind === 'File'
									? 'lucide-file'
									: source
									? 'lucide-database-zap'
									: 'lucide-database'
							"
							icon-right="lucide-chevron-down"
							:label="
								kind === 'Query'
									? __('Other Datasets')
									: kind === 'File'
									? __('An uploaded file')
									: source || __('This site\'s database')
							"
							data-dataset="reads"
						/>
					</Dropdown>
					<template v-if="kind === 'Query'">
						<Dropdown
							v-for="i in doc.inputs"
							:key="i.alias"
							:options="input_menu(i)"
							align="start"
						>
							<Button
								icon-left="lucide-database"
								:label="input_label(i)"
								:data-input="i.alias"
							/>
						</Dropdown>
						<Button
							variant="subtle"
							icon-left="lucide-plus"
							:label="doc.inputs.length ? __('Dataset') : __('Pick a Dataset')"
							data-dataset="add-input"
							@click="open_inputs"
						/>
					</template>
					<FileUploader
						v-if="kind === 'File'"
						:file-types="['.parquet', '.csv']"
						:private="true"
						:folder="uploads_to || undefined"
						@success="uploaded"
					>
						<template #default="{ openFileSelector, uploading, progress, error }">
							<div class="flex items-center gap-2">
								<Button
									:icon-left="file ? 'lucide-file-spreadsheet' : 'lucide-upload'"
									:label="
										uploading
											? __('Uploading {0}%', [progress])
											: file_label || __('Upload a Parquet or CSV file')
									"
									:loading="uploading"
									:title="
										file ? __('Upload another file in its place') : undefined
									"
									data-dataset="file"
									@click="openFileSelector"
								/>
								<span v-if="error" class="text-sm text-ink-red-4">{{
									error
								}}</span>
							</div>
						</template>
					</FileUploader>
					<TabButtons
						v-if="source"
						:model-value="kind"
						:options="KINDS"
						data-dataset="kind"
						@update:model-value="set_kind"
					/>
					<Button
						v-if="source && kind === 'Table'"
						:icon-left="table ? 'lucide-table-2' : undefined"
						icon-right="lucide-chevron-down"
						:label="table || __('Pick a table')"
						data-dataset="table"
						@click="open_tables"
					/>
					<p
						v-if="['Table', 'File'].includes(kind) && run && said"
						class="ml-auto text-sm tabular-nums text-ink-gray-5"
						data-dataset="table-said"
						:title="left_out_why || undefined"
					>
						{{ said }}
					</p>
				</div>
				<p v-else-if="source" class="text-sm text-ink-gray-6" data-dataset="source">
					{{ __("Reads Data Source {0}", [source]) }}
				</p>
				<SqlBox
					v-if="shows_query"
					v-model="doc.query"
					readonly
					:rows="1"
					:hint="__('The query it runs. It changes in a copy.')"
					data-dataset="query-read"
				/>
				<SqlBox
					v-if="can_write && !['Table', 'File'].includes(kind)"
					v-model="doc.query"
					:rows="6"
					:running="running"
					:said="said"
					:hint="sql_hint"
					:placeholder="
						kind === 'Query'
							? __('select … from bills join accounts on …')
							: source
							? __('select … from orders')
							: ''
					"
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
						:kind="run_error.failed ? 'failed' : 'refused'"
						class="min-h-[16rem]"
						:icon="run_error.kind === 'empty' ? 'lucide-square-pen' : undefined"
						:message="run_error.message"
						:detail="run_error.detail"
						:actions="run_error.actions || []"
						:data-refusal="run_error.kind"
						data-dataset="refusal"
						@action="on_refusal"
					/>
					<ResultState
						v-else-if="kind === 'File' && !run"
						kind="empty"
						icon="lucide-upload"
						class="min-h-[16rem]"
						:message="__('Its rows come from a file')"
						:detail="
							__(
								'It is kept as a private file, and its rows are read from it, at most 1,000,000. Its columns are found from it, and you confirm their types.'
							)
						"
						:actions="[]"
						data-dataset="upload-file"
					/>
					<ResultState
						v-else-if="kind === 'Table' && !run"
						kind="empty"
						icon="lucide-table-2"
						class="min-h-[16rem]"
						:message="__('Pick a table of {0}', [source])"
						:detail="
							__(
								'It is read whole. Its columns are found from it, and you confirm their types.'
							)
						"
						:actions="[]"
						data-dataset="pick-table"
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
					:message="rows_failed?.message || __('It gives no rows')"
					:detail="rows_error"
					:actions="rows_failed ? rows_failed_actions : null"
					:total="shown ? shown.total : null"
					:read_from="shown?.read_from || ''"
					:pages="true"
					:more_loading="more_loading"
					data-dataset="rows"
					@more="read_rows({ more: true })"
					@action="
						(k) =>
							k === 'open'
								? go(host, rows_failed.open.href)
								: k === 'retry' && read_rows()
					"
				/>
			</main>
		</div>

		<PickerPopover
			v-if="picker"
			:anchor="picker.anchor"
			:opener="picker.opener"
			:width="300"
			:root="picker.root"
			:current="picker.inputs ? [] : table ? [table] : []"
			@pick="picked"
			@close="picker = null"
		/>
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
