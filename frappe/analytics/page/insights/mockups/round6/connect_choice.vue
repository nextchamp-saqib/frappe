<script setup>
// Choice 27 (ticket 185): where Data Sources live, and how one is connected. A System Manager gives
// a type, a host, a port, a database, an account and its password, tests it and saves. The ideas
// differ in where that happens:
//   A  a page of its own under Definitions, beside Metrics and Datasets: a list, and a page laid
//      out as a Dataset's (the fields left, the last test and the Datasets on it in the panel)
//   B  a dialog opened from the Datasets list's ⋯: a source is rarely made, so it has no place
//   C  met only where it is needed: the Dataset page's "Reads" menu ends with "Connect another
//      database…", which opens the same fields as a step of that page
// Cases: none yet, a new one, saved ones (the list, a source reopened, delete refused), and what
// someone who is not a System Manager sees. The far side's answer to a test is picked above.
import { computed, ref, watch } from "vue";
import { Alert, Button, Dialog, Dialogs, Dropdown, TabButtons, dialog } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import Item from "../../builder_shell/item.vue";
import Section from "../../builder_shell/section.vue";
import RecordList from "../../record_list.vue";
import SqlBox from "./sql_box6.vue";
import ConnectForm from "./connect_form.vue";
import Page6 from "./page6.vue";
import TestSaid from "./test_said.vue";
import { DATASETS, SOURCES, TABLES, source_copy, table_of } from "./sample6.js";
import { guess_columns, test_outcome } from "./run6.js";
import DatasetPage from "./dataset_page6.vue";

const props = defineProps({ idea: { type: String, required: true } });

const CASES = [
	{ value: "none", label: __("None yet") },
	{ value: "new", label: __("A new one") },
	{ value: "saved", label: __("Saved ones") },
	{ value: "reader", label: __("Not a System Manager") },
];
const which = ref("none");
const SCENARIOS = [
	{ value: "read_only", label: __("Answers, read-only") },
	{ value: "can_write", label: __("Answers, can write") },
	{ value: "not_known", label: __("Answers, not known") },
	{ value: "login", label: __("Wrong login") },
	{ value: "unreached", label: __("Not reached") },
	{ value: "private", label: __("Private address") },
];
const scenario = ref("read_only");

// the sources saved so far in this visit, and the one open now (null: a list)
const saved_names = ref([]);
const src = ref(null);
const is_saved = ref(false);
const password = ref("");
const outcome = ref(null);
const testing = ref(false);
const save_error = ref(null);
const deleting = ref(false);
// C: the Dataset page's step that connects one, and the source the Dataset reads
const step_open = ref(false);
const reads = ref("");
// B: the dialog over the Datasets list is open
const dialog_open = ref(false);
const SAVED_HERE = {};

function open_case(c) {
	which.value = c;
	src.value = null;
	is_saved.value = false;
	outcome.value = save_error.value = null;
	password.value = "";
	step_open.value = false;
	reads.value = "";
	dialog_open.value = false;
	if (c === "none") saved_names.value = [];
	if (c === "new") {
		saved_names.value = [];
		start_new();
		if (props.idea === "B") dialog_open.value = true;
	}
	if (c === "saved") {
		saved_names.value = Object.keys(SOURCES);
		if (props.idea === "B") dialog_open.value = true;
		if (props.idea === "C") reads.value = "Helpdesk";
	}
}
watch(which, (c, was) => c !== was && open_case(c));
// a new answer of the far side starts from no answer
watch(scenario, () => (outcome.value = save_error.value = null));
open_case("none");

function start_new() {
	if (which.value === "none") which.value = "new";
	src.value = source_copy(null);
	is_saved.value = false;
	outcome.value = save_error.value = null;
	password.value = "";
	if (props.idea === "C") step_open.value = true;
}
// a saved source as it was opened: Save waits for a change to it
const snap = ref("");
const fields = (x) =>
	JSON.stringify([
		x.database_type,
		x.host,
		x.port,
		x.database_name,
		x.schema,
		x.username,
		x.ssl_mode,
		x.enabled,
	]);
const unchanged = computed(
	() => is_saved.value && src.value && !password.value && fields(src.value) === snap.value
);
function open_source(name) {
	src.value = source_copy(name);
	snap.value = fields(src.value);
	is_saved.value = true;
	outcome.value = save_error.value = null;
	password.value = "";
	if (props.idea === "C") step_open.value = true;
}
function to_list() {
	src.value = null;
	outcome.value = save_error.value = null;
}

// -- Test and Save
const missing = computed(() => {
	const s = src.value;
	if (!s) return "";
	if (!s.host.trim()) return __("Give its host");
	if (!s.database_name.trim()) return __("Give its database");
	if (!s.username.trim()) return __("Give its user");
	if (!is_saved.value && !password.value) return __("Give its password");
	return "";
});
function test() {
	if (missing.value) {
		outcome.value = { ok: false, theme: "red", title: missing.value, detail: "" };
		return;
	}
	testing.value = true;
	setTimeout(
		() => {
			testing.value = false;
			outcome.value = test_outcome(scenario.value, { ...src.value }, __);
			src.value.last_checked = __("Just now");
			src.value.last_error = outcome.value.ok ? "" : outcome.value.title;
			if (outcome.value.ok) src.value.account_can_write = outcome.value.can_write;
		},
		scenario.value === "unreached" ? 900 : 400
	);
}
// a save is refused only by the address guard: the rest is said by a test, and saved all the same
function save() {
	if (missing.value) return;
	save_error.value = null;
	if (scenario.value === "private") {
		const o = test_outcome("private", { ...src.value }, __);
		outcome.value = { ...o, title: __("Not saved: {0}", [o.title]) };
		return;
	}
	if (is_saved.value || props.idea !== "A") return finish(src.value.title);
	dialog.prompt({
		title: __("Save Data Source"),
		fields: [
			{ name: "title", label: __("Title"), type: "text", defaultValue: "", required: true },
		],
		confirmLabel: __("Save"),
		onConfirm: ({ values, close, setError }) => {
			if (!values.title?.trim()) return setError(__("A Data Source needs a title"));
			close();
			finish(values.title.trim());
		},
	});
}
function finish(title) {
	if (!title?.trim()) {
		save_error.value = { title: __("A Data Source needs a title"), detail: "", theme: "red" };
		return;
	}
	src.value.title = title.trim();
	if (!saved_names.value.includes(src.value.title)) {
		saved_names.value = [...saved_names.value, src.value.title];
		SAVED_HERE[src.value.title] = { ...src.value, datasets: [] };
	}
	is_saved.value = true;
	password.value = "";
	snap.value = fields(src.value);
	if (props.idea === "B") to_list();
	if (props.idea === "C") {
		reads.value = src.value.title;
		step_open.value = false;
	}
}
const source_of = (name) => SOURCES[name] || SAVED_HERE[name];

// -- Delete: refused while a Dataset reads it
const can_delete = computed(() => !src.value?.datasets?.length);
function ask_delete() {
	deleting.value = true;
}
function remove() {
	saved_names.value = saved_names.value.filter((n) => n !== src.value.title);
	deleting.value = false;
	if (props.idea === "C") {
		reads.value = "";
		step_open.value = false;
	}
	to_list();
}
const head_menu = computed(() => [
	{
		label: src.value?.enabled ? __("Turn off") : __("Turn on"),
		icon: "lucide-power",
		onClick: () => (src.value.enabled = !src.value.enabled),
	},
	{ label: __("Delete"), icon: "lucide-trash-2", onClick: ask_delete },
]);

// -- the list of sources, A's page and B's dialog
const rows = computed(() =>
	saved_names.value.map((n) => {
		const s = source_of(n);
		return {
			name: n,
			title: n,
			type: s.database_type,
			where: `${s.host} · ${s.database_name}`,
			datasets: s.datasets.length,
			status: s.last_error ? __("Failed: {0}", [s.last_error]) : __("Connected"),
			failed: Boolean(s.last_error),
			modified: "2026-12-05 09:12:00",
		};
	})
);
const search = ref("");
const listed = computed(() =>
	rows.value.filter((r) => r.title.toLowerCase().includes(search.value.trim().toLowerCase()))
);
const LIST_COLUMNS = [
	{ key: "title", label: __("Title"), sort: (r) => r.title.toLowerCase() },
	{ key: "type", label: __("Type") },
	{ key: "where", label: __("Host and database") },
	{ key: "datasets", label: __("Datasets"), align: "end", figure: true },
	{ key: "status", label: __("Last test"), slot: "cell-status", measure: (r) => r.status },
];

// -- B: the dialog over the Datasets list
const DATASET_ROWS = computed(() =>
	DATASETS.filter((d) => !d.source || saved_names.value.includes(d.source)).map((d) => ({
		name: d.name,
		title: d.name,
		reads: d.source || __("ToDo and Comment"),
		readers: d.roles.join(", "),
		description: "",
		modified: "2026-12-04 10:00:00",
	}))
);
const DATASET_COLUMNS = [
	{ key: "title", label: __("Title"), sort: (r) => r.title.toLowerCase() },
	{ key: "reads", label: __("Reads") },
	{ key: "readers", label: __("Readers") },
];
const READER_ROWS = DATASETS.filter((d) => d.roles.includes("Support Team")).map((d) => ({
	name: d.name,
	title: d.name,
	description:
		d.name === "Tickets"
			? __("Every ticket of the help desk, read live.")
			: __("How fast a ticket gets its first reply, by day and channel."),
	modified: "2026-12-04 10:00:00",
}));
const READER_COLUMNS = [
	{ key: "title", label: __("Title"), sort: (r) => r.title.toLowerCase() },
	{ key: "description", label: __("Description") },
];
const datasets_menu = [
	{
		label: __("Data Sources…"),
		icon: "lucide-database-zap",
		onClick: () => (dialog_open.value = true),
	},
];
const dialog_title = computed(() => {
	if (!src.value) return __("Data Sources");
	return is_saved.value ? src.value.title : __("New Data Source");
});

// -- what a reader of a Dataset on Helpdesk sees, in every idea
const READER_COLUMNS_TYPED = guess_columns(table_of("Helpdesk", "tickets")).map((c) =>
	c.names_of === "User" ? { ...c, fieldtype: "Link", options: "User" } : c
);
const READER_TICKETS = table_of("Helpdesk", "tickets").sample;

// -- C: the Dataset page's "Reads" menu
const reads_menu = computed(() => [
	{
		group: __("Reads"),
		hideLabel: true,
		options: [
			{
				label: __("This site's database"),
				icon: reads.value ? "lucide-database" : "lucide-check",
				onClick: () => (reads.value = ""),
			},
			...saved_names.value.map((n) => ({
				label: n,
				icon: reads.value === n ? "lucide-check" : "lucide-database-zap",
				onClick: () => {
					reads.value = n;
					step_open.value = false;
				},
			})),
		],
	},
	{
		group: __("More"),
		hideLabel: true,
		options: [
			...(reads.value
				? [
						{
							label: __("{0}'s connection…", [reads.value]),
							icon: "lucide-settings-2",
							onClick: () => open_source(reads.value),
						},
				  ]
				: []),
			{
				label: __("Connect another database…"),
				icon: "lucide-plus",
				onClick: () => start_new(),
			},
		],
	},
]);
const sql = ref("");
watch(reads, () => (sql.value = ""));
const sql_placeholder = computed(() =>
	reads.value ? `select … from ${(TABLES[reads.value] || [])[0]?.name || "…"}` : ""
);
const sql_hint = computed(() =>
	reads.value
		? __(
				"A SELECT in {0}'s own SQL, run on {1}: read-only, for at most 15 seconds and 100,000 rows.",
				[source_of(reads.value)?.database_type, reads.value]
		  )
		: __(
				"A SELECT on this site's database. It is run read-only, for at most 15 seconds and 100,000 rows."
		  )
);
</script>

<template>
	<div class="flex flex-col gap-2">
		<Dialogs />
		<div class="flex flex-wrap items-center gap-2">
			<div class="max-w-full self-start overflow-x-auto">
				<TabButtons v-model="which" :options="CASES" data-cases />
			</div>
			<div
				v-if="which === 'new' || which === 'saved'"
				class="flex max-w-full items-center gap-2 self-start overflow-x-auto"
			>
				<span class="shrink-0 text-sm text-ink-gray-5">{{ __("On a test, it:") }}</span>
				<TabButtons v-model="scenario" :options="SCENARIOS" data-reasons />
			</div>
		</div>

		<!-- ======================= A: a page of its own under Definitions ======================= -->
		<template v-if="idea === 'A'">
			<Page6 v-if="which === 'reader'" :title="__('Datasets')" nav="Datasets" :height="440">
				<div class="flex min-w-0 flex-1 flex-col overflow-auto p-4">
					<RecordList
						name="mock-datasets"
						:rows="READER_ROWS"
						:columns="READER_COLUMNS"
						:href="() => '#'"
						:icon="() => 'lucide-database'"
						:count_words="__('2 datasets')"
						:search_label="__('Search datasets by name')"
					/>
				</div>
			</Page6>
			<Page6
				v-else-if="!src"
				:title="__('Data Sources')"
				nav="Data Sources"
				sources_item
				:height="440"
			>
				<template #actions>
					<Button
						variant="solid"
						icon-left="lucide-plus"
						:label="__('New Data Source')"
						data-new
						@click="start_new"
					/>
				</template>
				<div class="flex min-w-0 flex-1 flex-col overflow-auto p-4">
					<div
						v-if="!rows.length"
						class="flex flex-1 flex-col items-center justify-center px-6 text-center"
						data-empty
					>
						<div class="grid size-10 place-items-center rounded-4 bg-surface-gray-2">
							<span
								class="lucide-database-zap size-5 text-ink-gray-5"
								aria-hidden="true"
							/>
						</div>
						<div class="mt-3 text-base-medium text-ink-gray-8">
							{{ __("No Data Sources yet") }}
						</div>
						<p class="mt-1 max-w-md text-p-base text-ink-gray-5">
							{{
								__(
									"A Data Source is another database this site reads, such as a support system's or a web shop's. Datasets read their rows from it; only System Managers see it."
								)
							}}
						</p>
						<Button
							class="mt-4"
							icon-left="lucide-plus"
							:label="__('New Data Source')"
							@click="start_new"
						/>
					</div>
					<RecordList
						v-else
						v-model:search="search"
						name="mock-sources"
						:rows="listed"
						:columns="LIST_COLUMNS"
						:href="() => '#'"
						:icon="() => 'lucide-database-zap'"
						:count_words="__('{0} data sources', [listed.length])"
						:search_label="__('Search data sources by name')"
						@open="(r) => open_source(r.name)"
					>
						<template #cell-status="{ row }">
							<span
								class="truncate"
								:class="row.failed ? 'text-ink-red-7' : 'text-ink-gray-7'"
								>{{ row.status }}</span
							>
						</template>
					</RecordList>
				</div>
			</Page6>
			<Page6
				v-else
				:title="is_saved ? src.title : __('New Data Source')"
				nav="Data Sources"
				sources_item
				:height="640"
				@nav="(n) => n === 'Data Sources' && to_list()"
			>
				<template #badge>
					<span
						v-if="is_saved && !src.enabled"
						class="ml-1 rounded-full bg-surface-gray-3 px-2 py-0.5 text-xs font-medium text-ink-gray-6"
						>{{ __("Off") }}</span
					>
				</template>
				<template #actions>
					<Button
						icon-left="lucide-plug-zap"
						:label="__('Test Connection')"
						:loading="testing"
						data-test-connection
						@click="test"
					/>
					<Dropdown v-if="is_saved" :options="head_menu" align="end">
						<Button icon="lucide-ellipsis" :aria-label="__('More')" data-more />
					</Dropdown>
					<Button
						variant="solid"
						icon-left="lucide-save"
						:label="__('Save')"
						:disabled="Boolean(missing) || unchanged"
						:title="missing || (unchanged ? __('Nothing changed') : undefined)"
						data-save
						@click="save"
					/>
				</template>
				<div class="flex min-w-0 flex-1 flex-col gap-4 overflow-auto px-6 py-5">
					<Alert
						v-if="save_error"
						theme="red"
						:title="__('Not saved: {0}', [save_error.title])"
						:description="save_error.detail || undefined"
						data-save-error
					/>
					<ConnectForm
						v-model:password="password"
						:source="src"
						:saved="is_saved"
						wide
					/>
				</div>
				<aside
					class="flex w-[19rem] shrink-0 flex-col overflow-y-auto border-l border-outline-gray-1 px-4"
					data-panel
				>
					<Section :title="__('Connection')" :can_add="false" :count="1">
						<TestSaid :outcome="outcome" :source="src" :testing="testing" />
					</Section>
					<Section
						:title="__('Datasets on it')"
						:can_add="false"
						:count="src.datasets.length"
						:empty="is_saved ? __('None yet') : __('Save it first')"
						data-datasets
					>
						<Item
							v-for="d in src.datasets"
							:key="d"
							icon="lucide-database"
							:label="d"
							:removable="false"
						/>
						<Button
							v-if="is_saved"
							class="mt-1 self-start"
							variant="ghost"
							icon-left="lucide-plus"
							:label="__('New Dataset on it')"
						/>
					</Section>
				</aside>
			</Page6>
		</template>

		<!-- ================= B: a dialog from the Datasets list's ⋯, no place of its own ================= -->
		<template v-else-if="idea === 'B'">
			<Page6 :title="__('Datasets')" nav="Datasets" :height="440">
				<template #actions>
					<Dropdown v-if="which !== 'reader'" :options="datasets_menu" align="end">
						<Button icon="lucide-ellipsis" :aria-label="__('More')" data-more />
					</Dropdown>
					<Button
						v-if="which !== 'reader'"
						variant="solid"
						icon-left="lucide-plus"
						:label="__('New Dataset')"
					/>
				</template>
				<div class="flex min-w-0 flex-1 flex-col overflow-auto p-4">
					<RecordList
						name="mock-datasets"
						:rows="which === 'reader' ? READER_ROWS : DATASET_ROWS"
						:columns="which === 'reader' ? READER_COLUMNS : DATASET_COLUMNS"
						:href="() => '#'"
						:icon="() => 'lucide-database'"
						:count_words="
							__('{0} datasets', [which === 'reader' ? 2 : DATASET_ROWS.length])
						"
						:search_label="__('Search datasets by name')"
					/>
				</div>
			</Page6>
			<Dialog
				v-model:open="dialog_open"
				:size="src ? '2xl' : 'xl'"
				:title="dialog_title"
				data-sources-dialog
			>
				<!-- the list: every source, then "New Data Source…" at its end -->
				<div v-if="!src" class="flex flex-col gap-1">
					<p v-if="!rows.length" class="pb-2 text-p-base text-ink-gray-6">
						{{
							__(
								"None yet. A Data Source is another database this site reads, such as a support system's or a web shop's. Datasets read their rows from it; only System Managers see it."
							)
						}}
					</p>
					<button
						v-for="r in rows"
						:key="r.name"
						type="button"
						class="flex items-center gap-3 rounded-4 px-2 py-2 text-left hover:bg-surface-gray-2"
						:data-source="r.name"
						@click="open_source(r.name)"
					>
						<span
							class="lucide-database-zap size-4 shrink-0 text-ink-gray-6"
							aria-hidden="true"
						/>
						<span class="flex min-w-0 flex-1 flex-col">
							<span class="text-base text-ink-gray-8">{{ r.title }}</span>
							<span class="truncate text-p-sm text-ink-gray-5"
								>{{ r.type }} · {{ r.where }} ·
								{{
									r.datasets === 1
										? __("1 dataset")
										: __("{0} datasets", [r.datasets])
								}}</span
							>
						</span>
						<span
							class="shrink-0 text-p-sm"
							:class="r.failed ? 'text-ink-red-7' : 'text-ink-gray-5'"
							>{{ r.failed ? __("Last test failed") : __("Connected") }}</span
						>
						<span
							class="lucide-chevron-right size-4 text-ink-gray-4"
							aria-hidden="true"
						/>
					</button>
					<button
						type="button"
						class="flex items-center gap-3 rounded-4 px-2 py-2 text-left text-ink-gray-7 hover:bg-surface-gray-2"
						data-new
						@click="start_new"
					>
						<span class="lucide-plus size-4 text-ink-gray-6" aria-hidden="true" />
						{{ __("New Data Source…") }}
					</button>
				</div>
				<!-- one source: its fields, its last test, Test and Save -->
				<div v-else class="flex flex-col gap-5">
					<!-- the mockup's own control, as above the frame: the dialog covers that one -->
					<div
						class="flex flex-wrap items-center gap-2 rounded-4 border border-dashed border-outline-gray-3 px-2 py-1.5"
					>
						<span class="text-sm text-ink-gray-5">{{
							__("Mockup: on a test, it")
						}}</span>
						<div class="max-w-full overflow-x-auto">
							<TabButtons v-model="scenario" :options="SCENARIOS" data-reasons />
						</div>
					</div>
					<Button
						class="self-start"
						variant="ghost"
						icon-left="lucide-arrow-left"
						:label="__('Every Data Source')"
						data-back
						@click="to_list"
					/>
					<TestSaid
						:outcome="outcome"
						:source="src"
						:testing="testing"
						:rows="is_saved"
					/>
					<Alert
						v-if="save_error"
						theme="red"
						:title="__('Not saved: {0}', [save_error.title])"
						:description="save_error.detail || undefined"
					/>
					<ConnectForm
						v-model:password="password"
						:source="src"
						:saved="is_saved"
						:ask_title="!is_saved"
						wide
					/>
					<p v-if="is_saved" class="text-p-sm text-ink-gray-5">
						{{
							src.datasets.length
								? __("Read by {0}.", [src.datasets.join(", ")])
								: __("No Dataset reads it yet.")
						}}
					</p>
				</div>
				<template v-if="src" #actions>
					<div class="flex w-full items-center gap-2">
						<Button
							v-if="is_saved"
							variant="ghost"
							theme="red"
							:label="__('Delete')"
							data-delete
							@click="ask_delete"
						/>
						<span class="flex-1" />
						<Button
							icon-left="lucide-plug-zap"
							:label="__('Test Connection')"
							:loading="testing"
							data-test-connection
							@click="test"
						/>
						<Button
							variant="solid"
							:label="__('Save')"
							:disabled="Boolean(missing) || unchanged"
							:title="missing || (unchanged ? __('Nothing changed') : undefined)"
							data-save
							@click="save"
						/>
					</div>
				</template>
			</Dialog>
		</template>

		<!-- ============ C: met only where it is needed, as a step of the Dataset page ============ -->
		<template v-else>
			<DatasetPage
				v-if="which === 'reader'"
				title="Tickets"
				:height="520"
				:reads_line="__('Reads Data Source {0}', ['Helpdesk'])"
				:columns="READER_COLUMNS_TYPED"
				:rows="READER_TICKETS"
				said="12,480 rows"
				reader
				:description="__('Every ticket of the help desk, read live.')"
			/>
			<Page6
				v-else
				:title="
					step_open
						? is_saved
							? __('{0}\'s connection', [src.title])
							: __('Connect a database')
						: __('New Dataset')
				"
				nav="Datasets"
				:height="step_open ? 700 : 480"
			>
				<template #actions>
					<template v-if="step_open">
						<Dropdown v-if="is_saved" :options="head_menu" align="end">
							<Button icon="lucide-ellipsis" :aria-label="__('More')" data-more />
						</Dropdown>
						<Button
							variant="ghost"
							:label="__('Cancel')"
							data-cancel
							@click="step_open = false"
						/>
						<Button
							icon-left="lucide-plug-zap"
							:label="__('Test Connection')"
							:loading="testing"
							data-test-connection
							@click="test"
						/>
						<Button
							variant="solid"
							:label="is_saved ? __('Save') : __('Connect and use it')"
							:disabled="Boolean(missing) || unchanged"
							:title="missing || (unchanged ? __('Nothing changed') : undefined)"
							data-save
							@click="save"
						/>
					</template>
					<Button
						v-else
						variant="solid"
						icon-left="lucide-save"
						:label="__('Save')"
						disabled
						:title="__('Run the query first')"
					/>
				</template>
				<!-- the step: the fields where the query would be -->
				<div v-if="step_open" class="flex min-w-0 flex-1 flex-col overflow-auto px-6 py-5">
					<div class="flex max-w-3xl flex-col gap-4">
						<p class="max-w-2xl text-p-base text-ink-gray-6">
							{{
								is_saved
									? __(
											"{0} is read by {1}. A change here changes where they all read.",
											[
												src.title,
												src.datasets.join(", ") || __("no Dataset yet"),
											]
									  )
									: __(
											"Another database this Dataset reads, such as a support system's or a web shop's. Saved once, any Dataset can read it; only System Managers see it."
									  )
							}}
						</p>
						<TestSaid
							v-if="is_saved || outcome || testing"
							:outcome="outcome"
							:source="src"
							:testing="testing"
							:rows="is_saved"
						/>
						<Alert
							v-if="save_error"
							theme="red"
							:title="__('Not saved: {0}', [save_error.title])"
							:description="save_error.detail || undefined"
						/>
						<ConnectForm
							v-model:password="password"
							:source="src"
							:saved="is_saved"
							:ask_title="!is_saved"
							wide
						/>
					</div>
				</div>
				<!-- the Dataset page: what it reads, then the query -->
				<div v-else class="flex min-w-0 flex-1 flex-col gap-3 overflow-auto p-4">
					<div class="flex items-center gap-2">
						<span class="text-sm text-ink-gray-6">{{ __("Reads") }}</span>
						<Dropdown :options="reads_menu" align="start">
							<Button
								:icon-left="reads ? 'lucide-database-zap' : 'lucide-database'"
								icon-right="lucide-chevron-down"
								:label="reads || __('This site\'s database')"
								data-reads
							/>
						</Dropdown>
					</div>
					<SqlBox
						v-model="sql"
						:rows="7"
						:hint="sql_hint"
						:placeholder="sql_placeholder"
					/>
				</div>
				<aside
					v-if="!step_open"
					class="flex w-[19rem] shrink-0 flex-col overflow-y-auto border-l border-outline-gray-1 px-4"
				>
					<Section
						:title="__('Columns')"
						:can_add="false"
						:count="0"
						:empty="__('Run the query to find its columns')"
					/>
					<Section
						:title="__('Readers')"
						:add_label="__('Add readers')"
						:count="0"
						:empty="__('System Manager only')"
					/>
				</aside>
			</Page6>
		</template>

		<!-- Delete: refused while a Dataset reads it, naming each -->
		<Dialog
			v-if="src"
			v-model:open="deleting"
			size="md"
			:title="
				can_delete
					? __('Delete {0}?', [src.title])
					: __('{0} cannot be deleted', [src.title])
			"
			data-delete-dialog
		>
			<div class="flex flex-col gap-3 text-p-base text-ink-gray-7">
				<template v-if="!can_delete">
					<p>{{ __("These Datasets read it. Move them to another source first:") }}</p>
					<ul class="flex flex-col gap-1">
						<li v-for="d in src.datasets" :key="d" class="flex items-center gap-2">
							<Button variant="ghost" icon-left="lucide-database" :label="d" />
							<span class="text-p-sm text-ink-gray-5">{{ __("Dataset") }}</span>
						</li>
					</ul>
					<p v-if="idea !== 'B'" class="text-p-sm text-ink-gray-5">
						{{ __("To stop every read now and keep them, turn it off instead.") }}
					</p>
				</template>
				<p v-else>{{ __("No Dataset reads it. This cannot be undone.") }}</p>
			</div>
			<template #actions>
				<div class="flex justify-end gap-2">
					<Button
						variant="outline"
						:label="can_delete ? __('Cancel') : __('Close')"
						@click="deleting = false"
					/>
					<Button
						v-if="can_delete"
						variant="solid"
						theme="red"
						:label="__('Delete')"
						@click="remove"
					/>
				</div>
			</template>
		</Dialog>
	</div>
</template>
