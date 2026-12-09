<script setup>
// A Data Source's page (choice 27 A), laid out as a Dataset's: its fields at the left; the last
// test and the Datasets that read it in the panel; Test Connection and Save in the head. Only a
// System Manager opens it: anyone else meets a plain refusal. Its password never reaches the
// page: a kept one is said to be kept and can only be replaced.
//
// Mounted by the Insights page for /desk/insights/data-sources/<name> and /new.
import { computed, reactive, ref, watch } from "vue";
import { Alert, Button, FormControl, call } from "frappe-ui";
import { useHost } from "@framework/ui/island";
import { translate as __ } from "@framework/ui/utils";
import { error_text, is_changed_since, is_permission_error } from "../errors.js";

import DeleteDialog from "../delete_dialog.vue";
import DiscardDialog from "../discard_dialog.vue";
import Item from "../builder_shell/item.vue";
import PanelTabs from "../builder_shell/panel_tabs.vue";
import ResultState from "../builder_shell/result_state.vue";
import SaveMetricDialog from "../builder_shell/save_metric_dialog.vue";
import Section from "../builder_shell/section.vue";
import RenameDialog from "../metric/rename_dialog.vue";
import { ask_before_leaving, pending_question } from "../leave_guard.js";
import { dataset_href, go, refused_go, refused_ways } from "../explore_link.js";
import SiteDoctypes from "./site_doctypes.vue";
import SourceForm from "./source_form.vue";
import TestSaid from "./test_said.vue";
import { blank_source, FIELDS, missing, settings_of } from "./words.js";
import { relative_time } from "../dates.js";
import { plain } from "../errors.js";

const props = defineProps({
	route: { type: Array, default: () => [] },
	query: { type: Object, default: () => ({}) },
});
const emit = defineEmits(["title", "actions"]);
const host = useHost();
const panel_open = ref(true);

const name = computed(() => props.route[0] || "new");
const is_new = computed(() => name.value === "new");
const source_href = (n) => `/desk/insights/data-sources/${encodeURIComponent(n)}`;

// -- the source as the page holds it, and as it was last read
const ready = ref(false);
const load_error = ref("");
const refused = ref(false);
const src = reactive(blank_source());
const saved = ref(null); // get_data_source's answer: the last test, the Datasets on it
const password = ref("");
const snapshot = ref("");
const dirty = computed(
	() => ready.value && (Boolean(password.value) || settings_of(src) !== snapshot.value)
);

// a test on this visit, and the save's state
const outcome = ref(null);
const testing = ref(false);
const naming = ref(false);
const saving = ref(false);
const save_error = ref("");
const changed_since = ref(false);
const left = ref(false); // saved or deleted: leaving asks nothing

let loading = 0;
async function load() {
	const mine = ++loading;
	ready.value = false;
	load_error.value = "";
	refused.value = false;
	outcome.value = null;
	save_error.value = "";
	password.value = "";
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

// -- Test Connection: the fields as they stand, with a typed password or the kept one
const lacking = computed(() =>
	missing(src, { saved: Boolean(saved.value?.password_kept), password: password.value }, __)
);
function payload() {
	return Object.fromEntries(["title", ...FIELDS].map((f) => [f, src[f]]));
}
async function test() {
	if (testing.value || lacking.value) return;
	testing.value = true;
	try {
		outcome.value = await call("frappe.analytics.page.insights.api.test_data_source", {
			source: payload(),
			password: password.value || null,
			name: is_new.value ? null : name.value,
		});
		// a test of it as saved is kept as its last test
		if (!is_new.value && !dirty.value) refresh_last();
	} catch (e) {
		outcome.value = { ok: false, title: error_text(e, __), detail: "" };
	} finally {
		testing.value = false;
	}
}
async function refresh_last() {
	const d = await call("frappe.analytics.page.insights.api.get_data_source", {
		name: name.value,
	}).catch(() => null);
	if (d && saved.value) Object.assign(saved.value, d);
}

// -- Save: a new one asks its title; a refusal (a private address) is said above the fields
async function save_as(title) {
	const d = await call("frappe.analytics.page.insights.api.save_data_source", {
		source: { ...payload(), title },
		password: password.value || null,
	});
	return d.name;
}
function named(n) {
	left.value = true;
	host.notify?.(__("Saved as Data Source {0}", [n]), "green");
	go(host, source_href(n), { replace: true });
}
async function save() {
	if (lacking.value || saving.value) return;
	save_error.value = "";
	if (is_new.value) {
		naming.value = true;
		return;
	}
	saving.value = true;
	try {
		const d = await call("frappe.analytics.page.insights.api.save_data_source", {
			source: { ...payload(), modified: saved.value.modified },
			password: password.value || null,
			name: name.value,
		});
		password.value = "";
		took(d);
		changed_since.value = false;
		host.notify?.(__("Saved"), "green");
	} catch (e) {
		if (is_changed_since(e)) changed_since.value = true;
		else save_error.value = error_text(e, __);
	} finally {
		saving.value = false;
	}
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

// -- a Frappe site's sync (ticket 236): when it last ran, how often, and Sync now
const syncing = ref(false);
const SYNC_EVERY = [
	{ label: __("Daily"), value: "Daily" },
	{ label: __("Weekly"), value: "Weekly" },
	{ label: __("By hand"), value: "By hand" },
];
const synced_words = computed(() =>
	saved.value?.metadata_synced_on
		? relative_time(saved.value.metadata_synced_on, host.locale, host.timezone)
		: "—"
);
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
		refresh_last();
	} finally {
		syncing.value = false;
	}
}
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

// -- Rename and Delete: refused while a Dataset reads it, naming each
const renaming = ref(false);
const deleting = ref(false);
const delete_error = ref("");
const busy = ref(false);
const datasets = computed(() => saved.value?.datasets || []);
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
const new_dataset = () =>
	go(host, `/desk/insights/datasets/new?data_source=${encodeURIComponent(name.value)}`);

// -- the page head: Desk's, from what the page reports (decision 0010)
const title = computed(() => (is_new.value ? __("New Data Source") : name.value));
const unchanged = computed(() => !is_new.value && !dirty.value);
function report() {
	emit("title", title.value);
	if (!ready.value || load_error.value || refused.value) return emit("actions", []);
	const actions = [
		{
			label: __("Test Connection"),
			icon: "plug-zap",
			kind: "button",
			// as Save: a field it needs is named, not tested and logged as a failure
			disabled: testing.value || Boolean(lacking.value),
			title: lacking.value || undefined,
			onClick: test,
		},
		{
			label: panel_open.value ? __("Hide panel") : __("Show panel"),
			icon: panel_open.value ? "panel-right-close" : "panel-right-open",
			kind: "icon",
			onClick: () => (panel_open.value = !panel_open.value),
		},
		{
			label: __("Save"),
			icon: "save",
			kind: "primary",
			disabled: Boolean(lacking.value) || unchanged.value || saving.value,
			title: lacking.value || (unchanged.value ? __("Nothing changed") : undefined),
			onClick: save,
		},
	];
	if (!is_new.value) {
		actions.push(
			src.enabled
				? { label: __("Turn off"), onClick: () => set_enabled(false) }
				: { label: __("Turn on"), onClick: () => set_enabled(true) },
			{ label: __("Rename"), onClick: rename },
			{
				label: __("Delete"),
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
		unchanged.value,
		saving.value,
		testing.value,
		panel_open.value,
		src.enabled,
	],
	report,
	{ immediate: true }
);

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
			class="builder-page flex h-full min-h-0 w-full flex-col overflow-y-auto bg-surface-base"
			data-builder-page
		>
			<PanelTabs v-if="panel_open" :tabs="['Data']" class="builder-panel">
				<template #Data>
					<Section :title="__('Connection')" :can_add="false" :count="1">
						<TestSaid :outcome="outcome" :source="saved" :testing="testing" />
					</Section>
					<Section
						v-if="!is_new && saved?.frappe_site"
						:title="__('Sync')"
						:can_add="false"
						:count="1"
						data-data-source="sync"
					>
						<dl class="grid grid-cols-[6.5rem_1fr] gap-x-3 gap-y-2 text-sm">
							<dt class="text-ink-gray-5">{{ __("Last sync") }}</dt>
							<dd class="text-ink-gray-8" data-synced-on>{{ synced_words }}</dd>
							<template v-if="saved.metadata_error">
								<dt class="text-ink-gray-5">{{ __("Last error") }}</dt>
								<dd
									class="text-ink-red-7 [overflow-wrap:anywhere]"
									data-sync-error
								>
									{{ plain(saved.metadata_error) }}
								</dd>
							</template>
						</dl>
						<FormControl
							type="select"
							side="bottom"
							:label="__('Sync every')"
							:options="SYNC_EVERY"
							:model-value="saved.sync_every || 'Daily'"
							data-field="sync_every"
							@update:model-value="set_sync_every"
						/>
						<Button
							class="self-start"
							:label="__('Sync now')"
							icon-left="lucide-refresh-cw"
							:loading="syncing"
							data-data-source="sync-now"
							@click="sync_now"
						/>
					</Section>
					<Section
						v-if="!is_new"
						:title="__('Datasets')"
						:can_add="false"
						:count="datasets.length"
						:empty="__('None yet')"
						data-data-source="datasets"
					>
						<Item
							v-for="d in datasets"
							:key="d"
							icon="lucide-database"
							:label="d"
							:removable="false"
							@open="go(host, dataset_href(d))"
						/>
					</Section>
					<Button
						v-if="!is_new"
						class="-mt-1 self-start"
						variant="ghost"
						icon-left="lucide-plus"
						:label="__('New Dataset on it')"
						data-data-source="new-dataset"
						@click="new_dataset"
					/>
				</template>
			</PanelTabs>

			<main
				class="builder-result flex min-w-0 flex-1 flex-col gap-4 px-6 pb-6 pt-5"
				:aria-label="__('Data Source')"
				data-builder-main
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
					:description="
						__(
							'No Dataset reads it until it is turned on: their charts say it is turned off.'
						)
					"
					:primary-action="{ label: __('Turn on'), onClick: () => set_enabled(true) }"
					data-data-source="off"
				/>
				<SourceForm
					v-model:password="password"
					:source="src"
					:kept="Boolean(saved?.password_kept)"
					:kinds="kinds"
				/>
				<SiteDoctypes
					v-if="!is_new && saved?.frappe_site"
					:name="name"
					:synced_on="saved.metadata_synced_on"
					class="border-t border-outline-gray-1 pt-5"
					@made="refresh_last"
				/>
			</main>
		</div>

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
