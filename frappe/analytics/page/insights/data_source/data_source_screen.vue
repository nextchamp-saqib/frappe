<script setup>
// A Data Source's page, design A of choice 51 (ticket 241): a document as Desk draws one. Its one
// primary action sits in the head and changes with the state (site_tree.js `page_state`); the body
// is the sections the state needs, in order; once it connects, the connection and the sync are a
// quiet side column. A Frappe site's page picks its DocTypes in frappe-ui's Tree, makes them into
// Datasets, then lists them and asks who reads them; any other source lists its Datasets where the
// tree is. Only a System Manager opens it: anyone else meets a plain refusal. Its password never
// reaches the page: a kept one is said to be kept and can only be replaced.
//
// Mounted by the Insights page for /desk/insights/data-sources/<name> and /new.
import { computed, onBeforeUnmount, reactive, ref, watch } from "vue";
import { Alert, Button, call, Dialog, Dropdown, ErrorMessage, MultiSelect } from "frappe-ui";
import { useHost } from "@framework/ui/island";
import { translate as __ } from "@framework/ui/utils";
import { error_text, is_changed_since, is_permission_error, plain } from "../errors.js";

import DeleteDialog from "../delete_dialog.vue";
import DiscardDialog from "../discard_dialog.vue";
import ListTable from "../list_table.vue";
import ResultState from "../builder_shell/result_state.vue";
import SaveMetricDialog from "../builder_shell/save_metric_dialog.vue";
import RenameDialog from "../metric/rename_dialog.vue";
import { ask_before_leaving, pending_question } from "../leave_guard.js";
import {
	chart_href,
	dataset_href,
	explore_href,
	go,
	refused_go,
	refused_ways,
} from "../explore_link.js";
import { relative_time } from "../dates.js";
import SiteTree from "./site_tree.vue";
import SourceForm from "./source_form.vue";
import {
	along_of,
	broken_words,
	cannot_connect_words,
	change_words,
	make_label,
	page_state,
	picks_of,
	rows_by_dataset,
} from "./site_tree.js";
import {
	account_words,
	blank_source,
	FIELDS,
	file_name_of,
	missing,
	outcome_theme,
	settings_of,
} from "./words.js";

const props = defineProps({
	route: { type: Array, default: () => [] },
	query: { type: Object, default: () => ({}) },
});
const emit = defineEmits(["title", "actions", "indicator"]);
const host = useHost();

const name = computed(() => props.route[0] || "new");
const is_new = computed(() => name.value === "new");
const source_href = (n) => `/desk/insights/data-sources/${encodeURIComponent(n)}`;
const when = (value) => (value ? relative_time(value, host.locale, host.timezone) : "—");

// -- the source as the page holds it, and as it was last read
const ready = ref(false);
const load_error = ref("");
const refused = ref(false);
const src = reactive(blank_source());
const saved = ref(null); // get_data_source's answer
const password = ref("");
const snapshot = ref("");
const dirty = computed(
	() => ready.value && (Boolean(password.value) || settings_of(src) !== snapshot.value)
);

const outcome = ref(null); // a test on this visit
const testing = ref(false);
const naming = ref(false);
const saving = ref(false);
const save_error = ref("");
const changed_since = ref(false);
const left = ref(false); // saved or deleted: leaving asks nothing
const editing = ref(false); // the connection asked from the menu

let loading = 0;
async function load() {
	const mine = ++loading;
	ready.value = false;
	load_error.value = "";
	refused.value = false;
	outcome.value = null;
	save_error.value = "";
	password.value = "";
	editing.value = false;
	saved.value = null;
	Object.assign(src, blank_source());
	try {
		// asked first, so a page one may not read is refused without a 403 for each of its calls
		const r = await call("frappe.client.has_permission", {
			doctype: "Data Source",
			docname: is_new.value ? "" : name.value,
			perm_type: is_new.value ? "create" : "read",
		});
		if (mine !== loading) return;
		refused.value = !r?.has_permission;
		if (!refused.value && !is_new.value) {
			const d = await call("frappe.analytics.page.insights.api.get_data_source", {
				name: name.value,
			});
			if (mine !== loading) return;
			took(d);
		}
	} catch (e) {
		if (mine !== loading) return;
		if (is_permission_error(e)) refused.value = true;
		else load_error.value = error_text(e, __);
	}
	snapshot.value = settings_of(src);
	ready.value = true;
}
function took(d) {
	saved.value = d;
	for (const f of ["title", ...FIELDS]) src[f] = d[f] ?? (f === "schema" ? "" : null);
	snapshot.value = settings_of(src);
}
watch(name, load, { immediate: true });
// the kinds of Data Source the server knows, with what each takes: asked once the page is not refused
const kinds = ref([]);
let kinds_asked = false;
watch(
	() => ready.value && !refused.value,
	(may) => {
		if (!may || kinds_asked) return;
		kinds_asked = true;
		call("frappe.analytics.page.insights.api.get_source_kinds")
			.then((k) => (kinds.value = k))
			.catch(() => {});
	},
	{ immediate: true }
);
async function refresh() {
	const d = await call("frappe.analytics.page.insights.api.get_data_source", {
		name: name.value,
	}).catch(() => null);
	if (d && saved.value) Object.assign(saved.value, d);
}

// the site's date, to say a time of today without its date
const today = () =>
	new Intl.DateTimeFormat("en-CA", { timeZone: host.timezone || undefined }).format(new Date());
const refusal = computed(() =>
	cannot_connect_words(
		saved.value?.last_checked,
		plain(saved.value?.last_error),
		today(),
		__,
		saved.value?.error_field
	)
);
const state = computed(() =>
	page_state(saved.value, { is_new: is_new.value, editing: editing.value })
);
const site = computed(() => Boolean(saved.value?.frappe_site));

// -- Test and Save: the connection tested as the fields stand; a good one is saved, and a new
// one's test is kept by the save
const lacking = computed(() =>
	missing(src, { saved: Boolean(saved.value?.password_kept), password: password.value }, __)
);
function payload() {
	return Object.fromEntries(["title", ...FIELDS].map((f) => [f, src[f]]));
}
async function test() {
	testing.value = true;
	try {
		outcome.value = await call("frappe.analytics.page.insights.api.test_data_source", {
			source: payload(),
			password: password.value || null,
			name: is_new.value ? null : name.value,
		});
	} catch (e) {
		outcome.value = { ok: false, title: error_text(e, __), detail: "" };
	} finally {
		testing.value = false;
	}
	return outcome.value.ok;
}
async function test_and_save() {
	if (testing.value || saving.value || lacking.value) return;
	save_error.value = "";
	const ok = await test();
	if (is_new.value) {
		if (ok) naming.value = true;
		return;
	}
	// a test of it as saved is kept as its last test: nothing else to save
	if (!dirty.value) {
		await refresh();
		if (ok) (editing.value = false), (outcome.value = null);
		return;
	}
	if (!ok) return;
	saving.value = true;
	try {
		const d = await call("frappe.analytics.page.insights.api.save_data_source", {
			source: { ...payload(), modified: saved.value.modified },
			password: password.value || null,
			name: name.value,
			test: 1,
		});
		password.value = "";
		took(d);
		changed_since.value = false;
		editing.value = false;
		outcome.value = null;
		host.notify?.(__("Saved"), "green");
	} catch (e) {
		if (is_changed_since(e)) changed_since.value = true;
		else save_error.value = error_text(e, __);
	} finally {
		saving.value = false;
	}
}
async function save_as(title) {
	const d = await call("frappe.analytics.page.insights.api.save_data_source", {
		source: { ...payload(), title },
		password: password.value || null,
		test: 1,
	});
	return d.name;
}
function named(n) {
	left.value = true;
	host.notify?.(__("Saved as Data Source {0}", [n]), "green");
	go(host, source_href(n), { replace: true });
}
function stop_editing() {
	took(saved.value);
	password.value = "";
	outcome.value = null;
	editing.value = false;
}
async function reload() {
	if (dirty.value && !(await discard_question.ask())) return;
	changed_since.value = false;
	await load();
}

// -- Turn off and on: a save of `enabled` alone
async function set_enabled(on) {
	if (dirty.value) {
		host.notify?.(__("Save or discard your changes first"), "orange");
		return;
	}
	try {
		const d = await call("frappe.analytics.page.insights.api.save_data_source", {
			source: { ...payload(), enabled: on ? 1 : 0, modified: saved.value.modified },
			name: name.value,
		});
		took(d);
		host.notify?.(on ? __("Turned on") : __("Turned off"), "green");
	} catch (e) {
		if (is_changed_since(e)) changed_since.value = true;
		else host.notify?.(error_text(e, __), "red");
	}
}

// -- a Frappe site's DocTypes: the tree, what is picked, what comes along, Make
const doctypes = ref(null);
const doctypes_error = ref("");
const picked = ref(new Set());
const left_out = ref([]);
const adding = ref(false);
const making = ref(false);
async function load_doctypes() {
	doctypes_error.value = "";
	try {
		const out = await call("frappe.analytics.page.insights.api.get_site_doctypes", {
			name: name.value,
		});
		doctypes.value = out.doctypes;
	} catch (e) {
		doctypes.value = doctypes.value || [];
		doctypes_error.value = error_text(e, __);
	}
}
watch(
	() => site.value && !saved.value?.last_error && [name.value, saved.value?.metadata_synced_on],
	(on) => on && load_doctypes(),
	{ immediate: true }
);
const picking = computed(
	() => state.value === "pick" || (adding.value && state.value !== "failed")
);
const along = computed(() =>
	along_of(doctypes.value || [], picked.value).filter((l) => !left_out.value.includes(l))
);
const picks = computed(() => picks_of(doctypes.value || [], picked.value, along.value));
// the child tables Make takes: said once, by the chips
const tables = computed(() => picks.value.filter((p) => p.parent).map((p) => p.doctype));
// a long list of linked DocTypes shows its first ones until asked
const ALONG_SHOWN = 8;
const all_along = ref(false);
const along_shown = computed(() =>
	all_along.value ? along.value : along.value.slice(0, ALONG_SHOWN)
);
watch(picked, () => (left_out.value = left_out.value.filter((l) => along.value.includes(l))));
async function make() {
	if (!picks.value.length || making.value) return;
	making.value = true;
	try {
		const out = await call("frappe.analytics.page.insights.api.make_site_datasets", {
			name: name.value,
			picks: JSON.stringify(picks.value),
		});
		doctypes.value = out.doctypes;
		picked.value = new Set();
		left_out.value = [];
		all_along.value = false;
		adding.value = false;
		await refresh();
		host.notify?.(
			out.made.length === 1
				? __("Made Dataset {0}", [out.made[0]])
				: __("Made {0} Datasets", [out.made.length]),
			"green"
		);
	} catch (e) {
		host.notify?.(error_text(e, __), "red");
	} finally {
		making.value = false;
	}
}
function stop_adding() {
	adding.value = false;
	picked.value = new Set();
	left_out.value = [];
}

// -- the Datasets it made, as Desk lists documents: its rows, and what the last sync changed
const datasets = computed(() => saved.value?.datasets || []);
// read now, or else as the far site last counted them (a failed connection), shown muted
const rows_fresh = computed(() => Boolean(doctypes.value?.length));
const rows_of = computed(() =>
	rows_fresh.value
		? rows_by_dataset(doctypes.value)
		: new Map(Object.entries(saved.value?.last_rows || {}))
);
const changes = computed(() => saved.value?.sync_changes || {});
const broken = computed(() => saved.value?.broken || []);
const number = (n) => (n == null ? "—" : Number(n).toLocaleString(host.locale || undefined));
function short_name(dataset) {
	const end = ` (${saved.value?.title || name.value})`;
	return dataset.endsWith(end) && dataset.length > end.length
		? dataset.slice(0, -end.length)
		: dataset;
}
const dataset_rows = computed(() =>
	datasets.value.map((d) => ({
		name: d,
		rows: rows_of.value.get(d) ?? null,
		change: change_words(changes.value[d], __),
	}))
);
const DATASET_COLUMNS = computed(() => [
	// on its source's own page a Dataset's name drops the source's: "Customer", not "Customer (ERP)"
	{ key: "name", label: __("Dataset"), format: (v) => short_name(v) },
	...(site.value
		? [{ key: "rows", label: __("Rows"), figure: true, align: "end", width: "7rem" }]
		: []),
	// what changed is said only where something did: no dash elsewhere
	...(state.value === "changed"
		? [{ key: "change", label: "", blank: "", width: "20rem" }]
		: []),
]);

// -- who reads its Datasets: System Manager, until roles are added
const readers = computed(() => saved.value?.readers || ["System Manager"]);
const asking_readers = ref(false);
const roles = ref([]);
const role_options = ref([]);
const roles_open = ref(false);
const giving = ref(false);
const readers_error = ref("");
watch(asking_readers, async (open) => {
	if (!open) return;
	roles.value = [];
	readers_error.value = "";
	if (role_options.value.length) return;
	const rows = await call("frappe.analytics.page.insights.api.get_reader_roles").catch(() => []);
	role_options.value = (rows || []).map((r) => ({ label: r.name, value: r.name }));
});
async function give_readers() {
	if (!roles.value.length || giving.value) return;
	giving.value = true;
	try {
		took(
			await call("frappe.analytics.page.insights.api.add_source_readers", {
				name: name.value,
				roles: JSON.stringify(roles.value),
			})
		);
		asking_readers.value = false;
	} catch (e) {
		readers_error.value = error_text(e, __);
	} finally {
		giving.value = false;
	}
}

// -- a Frappe site's sync: when it last ran, how often, and Sync now (in the menu)
const syncing = ref(false);
const SYNC_EVERY = [
	{ label: __("Day"), value: "Daily" },
	{ label: __("Week"), value: "Weekly" },
	{ label: __("By hand"), value: "By hand" },
];
async function sync_now() {
	if (syncing.value) return;
	syncing.value = true;
	try {
		const out = await call("frappe.analytics.page.insights.api.sync_site", {
			name: name.value,
		});
		Object.assign(saved.value, out.source);
		const failed = Object.keys(out.failed || {}).length;
		host.notify?.(
			failed
				? __("Synced; {0} Datasets could not be", [failed])
				: out.changed.length
				? __("Synced; {0} Datasets changed", [out.changed.length])
				: __("Synced; nothing changed"),
			failed ? "orange" : "green"
		);
	} catch (e) {
		host.notify?.(error_text(e, __), "red");
		refresh();
	} finally {
		syncing.value = false;
	}
}
const every_label = computed(
	() => SYNC_EVERY.find((o) => o.value === (saved.value?.sync_every || "Daily"))?.label
);
const every_options = computed(() =>
	SYNC_EVERY.map((o) => ({ label: o.label, onClick: () => set_sync_every(o.value) }))
);
async function set_sync_every(value) {
	if (dirty.value) {
		host.notify?.(__("Save or discard your changes first"), "orange");
		return;
	}
	try {
		const d = await call("frappe.analytics.page.insights.api.save_data_source", {
			source: { ...payload(), sync_every: value, modified: saved.value.modified },
			name: name.value,
		});
		took(d);
	} catch (e) {
		if (is_changed_since(e)) changed_since.value = true;
		else host.notify?.(error_text(e, __), "red");
	}
}

// -- how long a chart read from a MariaDB or Postgres source is shown again (`far_cache`)
const KEEP_RESULTS = [
	{ label: __("Not kept"), value: "Not kept" },
	{ label: __("15 minutes"), value: "15 minutes" },
	{ label: __("An hour"), value: "An hour" },
	{ label: __("A day"), value: "A day" },
];
const keeps = computed(() => ["MariaDB", "Postgres"].includes(saved.value?.database_type));
const keep_label = computed(
	() => KEEP_RESULTS.find((o) => o.value === (saved.value?.keep_results || "An hour"))?.label
);
const keep_options = computed(() =>
	KEEP_RESULTS.map((o) => ({ label: o.label, onClick: () => set_keep_results(o.value) }))
);
async function set_keep_results(value) {
	if (dirty.value) {
		host.notify?.(__("Save or discard your changes first"), "orange");
		return;
	}
	try {
		const d = await call("frappe.analytics.page.insights.api.save_data_source", {
			source: { ...payload(), keep_results: value, modified: saved.value.modified },
			name: name.value,
		});
		took(d);
	} catch (e) {
		if (is_changed_since(e)) changed_since.value = true;
		else host.notify?.(error_text(e, __), "red");
	}
}

// -- what the side column says of the connection
const where = computed(() => {
	const s = saved.value || {};
	if (s.database_type === "DuckDB")
		return { label: __("File"), value: s.file_name || file_name_of(s.duckdb_file) };
	return { label: __("Host"), value: s.host };
});
const account = computed(() => {
	const s = saved.value || {};
	if (!s.last_checked || s.last_error) return null;
	return account_words(s.account_can_write ?? null, __);
});

// -- Rename and Delete: refused while a Dataset reads it, naming each
const renaming = ref(false);
const deleting = ref(false);
const delete_error = ref("");
const busy = ref(false);
const holders = computed(() => ({
	items: datasets.value.map((d) => ({
		key: d,
		name: d,
		icon: "lucide-database",
		kind: __("Dataset"),
		href: dataset_href(d),
	})),
	unread: 0,
}));
const delete_words = computed(() => ({
	asking: "",
	held: src.enabled
		? __(
				"These Datasets read it. Move them to another source first, or turn it off to stop every read and keep them:"
		  )
		: __("These Datasets read it. Move them to another source first:"),
	unread: () => "",
	free: __("No Dataset reads it. This cannot be undone."),
}));
async function remove() {
	busy.value = true;
	delete_error.value = "";
	try {
		await call("frappe.client.delete", { doctype: "Data Source", name: name.value });
		deleting.value = false;
		left.value = true;
		host.notify?.(__("Deleted {0}", [name.value]), "green");
		go(host, "/desk/insights/data-sources", { replace: true });
	} catch (e) {
		delete_error.value = error_text(e, __) || __("Could not delete the Data Source");
	} finally {
		busy.value = false;
	}
}
function rename() {
	if (dirty.value) {
		host.notify?.(__("Save or discard your changes before you rename it"), "orange");
		return;
	}
	renaming.value = true;
}
function renamed(n) {
	host.notify?.(__("Renamed to {0}", [n]), "green");
	go(host, source_href(n), { replace: true });
}
const new_dataset = (table = null) =>
	go(
		host,
		`/desk/insights/datasets/new?data_source=${encodeURIComponent(name.value)}` +
			(table ? `&table=${encodeURIComponent(table)}` : "")
	);

// -- any other source: its tables, where a Frappe site's tree is; one picked is a new Dataset on it
const source_tables = ref(null);
watch(
	() => state.value === "saved" && name.value,
	async (on) => {
		if (!on) return;
		source_tables.value = await call("frappe.analytics.page.insights.api.get_source_tables", {
			name: name.value,
		}).catch(() => []);
	},
	{ immediate: true }
);
const TABLE_COLUMNS = [
	{ key: "name", label: __("Table") },
	{ key: "rows", label: __("Rows"), figure: true, align: "end", width: "7rem" },
];

// -- the page head: Desk's, from what the page reports (decision 0010): the title, the state
// beside it, the one primary action of the state, and the rest in the menu
const title = computed(() => (is_new.value ? __("New Data Source") : name.value));
function primary() {
	const s = state.value;
	if (s === "new" || s === "failed")
		return {
			label: __("Test and Save"),
			disabled: testing.value || saving.value || Boolean(lacking.value),
			title: lacking.value || undefined,
			onClick: test_and_save,
		};
	if (picking.value)
		return {
			label: make_label(picks.value.length, __),
			disabled: !picks.value.length || making.value,
			onClick: make,
		};
	if (s === "saved") return { label: __("New Dataset"), onClick: () => new_dataset() };
	// a sync that broke a chart: the warning's button is the one to press
	if (s === "changed" && broken.value.length) return null;
	if (readers.value.length === 1)
		return { label: __("Add readers"), onClick: () => (asking_readers.value = true) };
	return {
		label: __("Open in Explore"),
		icon: "compass",
		onClick: () => go(host, explore_href()),
	};
}
function report() {
	emit("title", title.value);
	if (!ready.value || load_error.value || refused.value) {
		emit("indicator", null);
		return emit("actions", []);
	}
	const s = state.value;
	emit(
		"indicator",
		s === "new"
			? { label: __("Not saved"), theme: "gray" }
			: saved.value?.last_error
			? { label: __("Cannot connect"), theme: "red" }
			: !src.enabled
			? { label: __("Turned off"), theme: "gray" }
			: saved.value?.last_checked
			? { label: __("Connected"), theme: "green" }
			: { label: __("Not tested"), theme: "gray" }
	);
	const actions = [];
	const main = primary();
	if (main) actions.push({ ...main, kind: "primary" });
	if (editing.value)
		actions.push({ label: __("Cancel"), kind: "button", onClick: stop_editing });
	else if (adding.value && picking.value)
		actions.push({ label: __("Cancel"), kind: "button", onClick: stop_adding });
	if (!is_new.value) {
		if (s !== "failed")
			actions.push({
				label: __("Edit connection"),
				icon: "plug-zap",
				onClick: () => (editing.value = true),
			});
		if (site.value && datasets.value.length)
			actions.push(
				{ label: __("Sync now"), icon: "refresh-cw", onClick: sync_now },
				{
					label: __("Add readers"),
					icon: "users",
					onClick: () => (asking_readers.value = true),
				}
			);
		if (site.value && !datasets.value.length)
			actions.push({ label: __("New Dataset"), icon: "plus", onClick: () => new_dataset() });
		actions.push(
			src.enabled
				? { label: __("Turn off"), onClick: () => set_enabled(false) }
				: { label: __("Turn on"), onClick: () => set_enabled(true) },
			{ label: __("Rename"), onClick: rename },
			{
				label: __("Delete"),
				theme: "red",
				onClick: () => {
					delete_error.value = "";
					deleting.value = true;
				},
			},
			{
				label: __("Open as form"),
				onClick: () =>
					host.navigate?.(`/desk/data-source/${encodeURIComponent(name.value)}`),
			}
		);
	}
	emit("actions", actions);
}
watch(
	() => [
		title.value,
		ready.value,
		load_error.value,
		refused.value,
		lacking.value,
		saving.value,
		testing.value,
		state.value,
		picking.value,
		picks.value.length,
		making.value,
		readers.value.length,
		broken.value.length,
		editing.value,
		adding.value,
		datasets.value.length,
		src.enabled,
		saved.value?.last_checked,
	],
	report,
	{ immediate: true }
);
onBeforeUnmount(() => emit("indicator", null));

// -- unsaved work: every way off the page asks first (leave_guard.js)
const discarding = ref(false);
const discard_question = pending_question(discarding);
function unsaved() {
	if (!ready.value || refused.value || left.value) return false;
	if (is_new.value)
		return Boolean(
			src.host ||
				src.database_name ||
				src.username ||
				src.duckdb_file ||
				src.file_name ||
				password.value
		);
	return dirty.value;
}
ask_before_leaving(host, unsaved, () => discard_question.ask());
</script>

<template>
	<div class="h-full" data-data-source="root">
		<ResultState v-if="!ready" kind="loading" />
		<ResultState
			v-else-if="refused"
			kind="refused"
			:message="__('You cannot open Data Sources')"
			:detail="
				__(
					'A Data Source holds another database\'s address and login, so only a System Manager sees one.'
				)
			"
			:actions="refused_ways(__)"
			data-data-source="refused"
			@action="(k) => refused_go(host, k)"
		/>
		<ResultState
			v-else-if="load_error"
			kind="failed"
			:message="__('This Data Source could not open')"
			:detail="load_error"
			:actions="[{ key: 'retry', label: __('Retry'), icon: 'lucide-rotate-cw' }]"
			data-data-source="failed"
			@action="load"
		/>
		<div
			v-else
			class="source-page flex h-full min-h-0 w-full bg-surface-base"
			:data-state="state"
			data-data-source="page"
		>
			<!-- the form's body: the sections this state needs -->
			<main
				class="flex min-w-0 flex-1 flex-col gap-6 overflow-y-auto px-6 py-5"
				:aria-label="__('Data Source')"
			>
				<Alert
					v-if="changed_since"
					theme="amber"
					:title="__('This Data Source has been modified after you opened it')"
					:description="__('Your changes are not saved. Reload to see the latest.')"
					:primary-action="{ label: __('Reload'), onClick: reload }"
					data-data-source="stale"
				/>
				<Alert
					v-if="save_error"
					theme="red"
					:title="__('Not saved')"
					:description="save_error"
					data-data-source="save-error"
				/>
				<Alert
					v-if="!is_new && !src.enabled"
					theme="gray"
					:title="__('Turned off')"
					:primary-action="{ label: __('Turn on'), onClick: () => set_enabled(true) }"
					data-data-source="off"
				/>

				<!-- new, failed, or asked from the menu: the connection -->
				<template v-if="state === 'new' || state === 'failed'">
					<Alert
						v-if="outcome && !testing"
						:theme="outcome_theme(outcome)"
						:title="plain(outcome.title)"
						:description="plain(outcome.detail) || undefined"
						class="!h-auto [overflow-wrap:anywhere] [&_[data-slot=title]]:whitespace-normal"
						:data-outcome="outcome.ok ? 'ok' : 'failed'"
					/>
					<!-- the database's own words on hover: explanation on demand (quiet screens, rule 2) -->
					<div
						v-else-if="saved?.last_error && !testing"
						:title="refusal.detail || undefined"
						data-data-source="cannot-connect"
					>
						<Alert
							theme="red"
							:title="refusal.title"
							class="!h-auto [overflow-wrap:anywhere] [&_[data-slot=title]]:whitespace-normal"
						/>
					</div>
					<section class="flex flex-col gap-4" data-data-source="connection">
						<SourceForm
							v-model:password="password"
							:source="src"
							:kept="Boolean(saved?.password_kept)"
							:kinds="kinds"
							:refused="
								saved?.last_error && !testing && !outcome
									? saved.error_field
									: null
							"
						/>
					</section>
				</template>

				<!-- a Frappe site, connected: its DocTypes to pick -->
				<section
					v-if="picking"
					class="flex min-h-[26rem] flex-1 flex-col gap-3"
					data-data-source="doctypes"
				>
					<h3 class="text-base font-semibold text-ink-gray-8">{{ __("DocTypes") }}</h3>
					<p v-if="doctypes_error" class="text-p-sm text-ink-red-7">
						{{ doctypes_error }}
						<button type="button" class="ml-1 underline" @click="load_doctypes">
							{{ __("Retry") }}
						</button>
					</p>
					<SiteTree
						v-model:picked="picked"
						:doctypes="doctypes || []"
						:loading="!doctypes"
					/>
					<div
						v-if="along.length || tables.length"
						class="flex flex-wrap items-center gap-1.5 border-t border-outline-gray-1 pt-3 text-sm"
						data-data-source="along"
					>
						<span class="text-ink-gray-5">{{ __("Also brings") }}</span>
						<span
							v-if="tables.length"
							class="text-ink-gray-7"
							:title="tables.join(', ')"
							data-along="tables"
							>{{
								tables.length === 1
									? __("1 child table")
									: __("{0} child tables", [tables.length])
							}}</span
						>
						<span
							v-for="l in along_shown"
							:key="l"
							class="flex h-6 items-center gap-1 rounded-full bg-surface-gray-2 pl-2.5 pr-1 text-ink-gray-8"
							:data-along-chip="l"
						>
							{{ l }}
							<button
								type="button"
								class="lucide-x size-3.5 text-ink-gray-5 hover:text-ink-gray-8"
								:aria-label="__('Leave {0} out', [l])"
								@click="left_out = [...left_out, l]"
							/>
						</span>
						<button
							v-if="along.length > along_shown.length"
							type="button"
							class="h-6 px-1 text-ink-gray-6 hover:text-ink-gray-8"
							:title="along.slice(ALONG_SHOWN).join(', ')"
							data-along="more"
							@click="all_along = true"
						>
							{{ __("{0} more", [along.length - along_shown.length]) }}
						</button>
					</div>
				</section>

				<!-- what it made: the Datasets, and what the last sync changed -->
				<template v-else-if="state !== 'new' && datasets.length">
					<Alert
						v-if="state === 'changed' && broken.length"
						theme="amber"
						class="!h-auto [&_[data-slot=title]]:whitespace-normal"
						:title="broken_words(broken, __)"
						:primary-action="{
							label: __('Open {0}', [broken[0].title]),
							variant: 'solid',
							onClick: () => go(host, chart_href(broken[0].chart)),
						}"
						data-data-source="broken"
					/>
					<section class="flex flex-col gap-3" data-data-source="datasets">
						<div class="flex items-center gap-2">
							<h3 class="text-base font-semibold text-ink-gray-8">
								{{ __("Datasets") }}
							</h3>
							<span class="text-base text-ink-gray-5">{{ datasets.length }}</span>
							<span class="flex-1" />
							<Button
								v-if="site && state !== 'failed'"
								variant="ghost"
								icon-left="lucide-plus"
								:label="__('DocTypes')"
								data-data-source="add-doctypes"
								@click="adding = true"
							/>
						</div>
						<p v-if="!datasets.length" class="text-base text-ink-gray-5">—</p>
						<ListTable
							v-else
							:columns="DATASET_COLUMNS"
							:rows="dataset_rows"
							row_key="name"
							:href="(r) => dataset_href(r.name)"
							:row_attrs="(r) => ({ 'data-dataset-row': r.name })"
							band
							@open="(r) => go(host, dataset_href(r.name))"
						>
							<template #cell-rows="{ row }">
								<span
									class="tabular-nums"
									:class="
										row.rows == null || !rows_fresh
											? 'text-ink-gray-4'
											: 'text-ink-gray-7'
									"
									:title="
										rows_fresh || row.rows == null
											? undefined
											: __('As the site last counted them')
									"
									>{{ number(row.rows) }}</span
								>
							</template>
							<template #cell-change="{ row }">
								<span
									v-if="row.change"
									class="flex min-w-0 items-center gap-1.5 text-sm text-ink-amber-6"
									data-dataset-change
								>
									<span class="lucide-triangle-alert size-3.5 shrink-0" />
									<span class="truncate" :title="row.change">{{
										row.change
									}}</span>
								</span>
								<span v-else />
							</template>
						</ListTable>
					</section>
				</template>
				<section
					v-if="state === 'saved'"
					class="flex flex-col gap-3"
					data-data-source="tables"
				>
					<div class="flex items-center gap-2">
						<h3 class="text-base font-semibold text-ink-gray-8">{{ __("Tables") }}</h3>
						<span v-if="source_tables" class="text-base text-ink-gray-5">{{
							source_tables.length
						}}</span>
					</div>
					<p
						v-if="source_tables && !source_tables.length"
						class="text-base text-ink-gray-5"
					>
						—
					</p>
					<ListTable
						v-else
						:columns="TABLE_COLUMNS"
						:rows="source_tables || []"
						:loading="!source_tables"
						row_key="name"
						clickable
						:row_attrs="(r) => ({ 'data-table-row': r.name })"
						band
						@open="(r) => new_dataset(r.name)"
					>
						<template #cell-rows="{ row }">
							<span
								class="tabular-nums"
								:class="row.rows == null ? 'text-ink-gray-4' : 'text-ink-gray-7'"
								>{{ number(row.rows) }}</span
							>
						</template>
					</ListTable>
				</section>
			</main>

			<!-- the side column: what is settled, small -->
			<aside
				v-if="state !== 'new'"
				class="source-side flex w-64 shrink-0 flex-col gap-5 border-l border-outline-gray-1 px-4 py-5 text-sm"
				data-data-source="side"
			>
				<div v-if="state !== 'failed'" class="flex flex-col gap-2" data-side="connection">
					<span class="font-medium text-ink-gray-7">{{ __("Connection") }}</span>
					<div class="grid grid-cols-[4.5rem_1fr] gap-x-2 gap-y-1.5">
						<span class="text-ink-gray-5">{{ where.label }}</span>
						<span class="truncate text-ink-gray-8" :title="where.value">{{
							where.value || "—"
						}}</span>
						<span class="text-ink-gray-5">{{ __("Account") }}</span>
						<span
							class="truncate"
							:class="
								account?.theme === 'amber' ? 'text-ink-amber-6' : 'text-ink-gray-8'
							"
							:title="account?.title"
							data-side="account"
							>{{ account?.text || "—" }}</span
						>
					</div>
				</div>
				<div
					v-if="keeps && state !== 'failed'"
					class="flex flex-col gap-2"
					data-side="results"
				>
					<span class="font-medium text-ink-gray-7">{{ __("Results") }}</span>
					<div class="grid grid-cols-[4.5rem_1fr] items-center gap-x-2 gap-y-1.5">
						<span class="text-ink-gray-5">{{ __("Kept for") }}</span>
						<Dropdown :options="keep_options" align="start">
							<button
								type="button"
								class="flex items-center gap-1 justify-self-start rounded text-ink-gray-8 hover:text-ink-gray-9"
								:aria-label="__('Keep results for')"
								:title="
									__(
										'A chart read from this database is shown again for this long. A card says when its figures were read; Refresh reads them anew.'
									)
								"
								data-field="keep_results"
							>
								{{ keep_label }}
								<span class="lucide-chevron-down size-3.5 text-ink-gray-5" />
							</button>
						</Dropdown>
					</div>
				</div>
				<div
					v-if="site && datasets.length && !picking"
					class="flex flex-col gap-2"
					data-side="readers"
				>
					<span class="font-medium text-ink-gray-7">{{ __("Readers") }}</span>
					<span class="text-ink-gray-8">{{ readers.join(", ") }}</span>
				</div>
				<div v-if="site" class="flex flex-col gap-2" data-side="sync">
					<span class="font-medium text-ink-gray-7">{{ __("Sync") }}</span>
					<div class="grid grid-cols-[4.5rem_1fr] items-center gap-x-2 gap-y-1.5">
						<span class="text-ink-gray-5">{{ __("Last") }}</span>
						<span class="text-ink-gray-8" data-synced-on>{{
							syncing ? __("Syncing…") : when(saved.metadata_synced_on)
						}}</span>
						<span class="text-ink-gray-5">{{ __("Every") }}</span>
						<Dropdown :options="every_options" align="start">
							<button
								type="button"
								class="flex items-center gap-1 justify-self-start rounded text-ink-gray-8 hover:text-ink-gray-9"
								:aria-label="__('Sync every')"
								data-field="sync_every"
							>
								{{ every_label }}
								<span class="lucide-chevron-down size-3.5 text-ink-gray-5" />
							</button>
						</Dropdown>
					</div>
					<p
						v-if="saved.metadata_error"
						class="text-ink-red-7 [overflow-wrap:anywhere]"
						data-sync-error
					>
						{{ plain(saved.metadata_error) }}
					</p>
				</div>
			</aside>
		</div>

		<Dialog
			v-model:open="asking_readers"
			size="sm"
			:title="__('Who reads the {0} Datasets?', [datasets.length])"
			:dismissible="!roles_open"
			data-data-source="readers-dialog"
		>
			<div class="flex flex-col gap-2">
				<MultiSelect
					v-model="roles"
					v-model:open="roles_open"
					:options="role_options"
					:placeholder="__('Pick roles')"
					data-data-source="roles"
				/>
				<ErrorMessage v-if="readers_error" :message="readers_error" />
			</div>
			<template #actions>
				<Button
					variant="solid"
					class="w-full"
					:label="__('Add readers')"
					:disabled="!roles.length"
					:loading="giving"
					@click="give_readers"
				/>
			</template>
		</Dialog>
		<SaveMetricDialog
			doctype="Data Source"
			:open="naming"
			:insert="save_as"
			@saved="named"
			@update:open="(v) => (naming = v)"
		/>
		<DiscardDialog
			:open="discarding"
			:description="
				is_new
					? __('The new Data Source is not saved.')
					: __('The Data Source goes back to how it was saved.')
			"
			@update:open="(v) => !v && discard_question.answer(false)"
			@discard="discard_question.answer(true)"
		/>
		<RenameDialog
			v-model:open="renaming"
			doctype="Data Source"
			:name="name"
			@renamed="renamed"
		/>
		<DeleteDialog
			v-model:open="deleting"
			:title="name"
			:holders="holders"
			:words="delete_words"
			:busy="busy"
			:error="delete_error"
			data-data-source="delete"
			@delete="remove"
		/>
	</div>
</template>

<style scoped>
/* a narrow page: the side column goes under the body */
@container insights (max-width: 39.99rem) {
	.source-page {
		flex-direction: column;
		overflow-y: auto;
	}
	.source-page > main {
		overflow: visible;
	}
	.source-side {
		width: 100%;
		border-left: 0;
		border-top: 1px solid var(--outline-gray-1);
	}
}
</style>
