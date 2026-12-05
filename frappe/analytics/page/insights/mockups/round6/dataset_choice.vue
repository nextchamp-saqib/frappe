<script setup>
// Choice 28 (ticket 185): a Dataset on a Data Source. The Dataset page says where its rows come
// from (this site's database, or a source) and what it holds (SQL in that database's own dialect,
// or one table read whole). The ideas differ in how a writer gets there:
//   A  a source picker and a kind switch at the top of the Dataset page as it is built (24 A); the
//      table is picked from the source's tables
//   B  a new Dataset begins by browsing: sources, their tables, a table's columns, then "Make a
//      Dataset of it"; SQL is the other way in, at the end of the tables
//   C  the source's own page lists its tables, each with "Make a Dataset"
// Cases: a table (its columns arrive typed as guessed; raised_by is fixed to Link · User from the
// hint), SQL on a source, the source down while writing, and what a reader sees.
import { computed, reactive, ref, watch } from "vue";
import { Button, Dropdown, TabButtons } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import PickerPopover from "../../builder_shell/picker_popover.vue";
import ResultState from "../../builder_shell/result_state.vue";
import ConnectForm from "./connect_form.vue";
import DatasetPage from "./dataset_page6.vue";
import Page6 from "./page6.vue";
import { guess_columns } from "./run6.js";
import { SOURCES, SOURCE_SQL, SQL_RESULT, TABLES, source_copy, table_of } from "./sample6.js";

const props = defineProps({ idea: { type: String, required: true } });

const CASES = [
	{ value: "table", label: __("A table") },
	{ value: "sql", label: __("SQL on a source") },
	{ value: "down", label: __("The source is down") },
	{ value: "reader", label: __("What a reader sees") },
];
const which = ref("table");

// where the writer is: B's browser, C's source page, or the Dataset page
const screen = ref("dataset");
const ds = reactive({ source: "Helpdesk", kind: "Table", table: null, columns: [], rows: null });
const sql = ref("");
const ran = ref(null);
const running = ref(false);
const refusal = ref(null);
const said = ref("");
// B's browser: the source and the table it shows
const browse = reactive({ source: "Helpdesk", table: "tickets" });
const source_tab = ref("Tables");

const down = computed(() => which.value === "down");
const fmt = (n) => n.toLocaleString("en-US");

function open_case(c) {
	which.value = c;
	Object.assign(ds, {
		source: "Helpdesk",
		kind: c === "sql" ? "SQL" : "Table",
		table: null,
		columns: [],
		rows: null,
	});
	sql.value = "";
	ran.value = null;
	refusal.value = null;
	said.value = "";
	picker.value = null;
	Object.assign(browse, { source: "Helpdesk", table: "tickets" });
	source_tab.value = "Tables";
	screen.value = props.idea === "B" ? "browse" : props.idea === "C" ? "source" : "dataset";
	if (c === "down" && props.idea === "A") refusal.value = down_refusal();
	if (c === "reader") {
		screen.value = "dataset";
		read_table("tickets");
		fix_link();
	}
}
watch(which, (c, was) => c !== was && open_case(c));

function down_refusal() {
	return {
		kind: "failed",
		message: __("Data Source {0}: {1} did not answer within {2} seconds", [
			ds.source,
			SOURCES[ds.source].host,
			5,
		]),
		detail: __(
			"Its tables and rows show when it answers. Nothing is lost: the Dataset is not saved yet."
		),
		actions: [
			{ key: "retry", label: __("Retry"), icon: "lucide-rotate-cw" },
			{ key: "open", label: __("Open {0}", [ds.source]), icon: "lucide-database-zap" },
		],
	};
}

// -- reading a table, or running SQL
const sample_rows = (t) => {
	if (t.sample) return t.sample;
	const emails = ["ana.ruiz@example.com", "li.wei@example.com", "omar.haddad@example.com"];
	return Array.from({ length: 6 }, (_, i) =>
		t.columns.map((c, at) => {
			if (c.names_of === "User") return emails[i % 3];
			if (c.names_of === "Currency") return ["EUR", "USD", "EUR"][i % 3];
			if (/int|numeric/.test(c.type))
				return c.type === "tinyint(1)"
					? Number(i % 3 === 0)
					: at === 0
					? 48210 - i
					: c.name.endsWith("_id")
					? 10481 - i * 2
					: 1 + (i % 4);
			if (/date|time/.test(c.type)) return `2026-12-0${5 - (i % 4)} 1${i}:2${i}`;
			if (c.type === "boolean") return i % 2 ? "Yes" : "No";
			return `${c.name.replace(/_/g, " ")} ${i + 1}`;
		})
	);
};
function read_table(name) {
	const t = table_of(ds.source, name);
	ds.kind = "Table";
	ds.table = name;
	refusal.value = null;
	if (down.value) {
		refusal.value = down_refusal();
		return;
	}
	if (t.rows > 100000) {
		ds.columns = [];
		ds.rows = null;
		refusal.value = {
			message: __(
				"{0} has {1} rows. A table is read whole, so it may have at most 100,000.",
				[name, fmt(t.rows)]
			),
			detail: __("Write SQL that groups or filters it, so it gives fewer rows."),
			actions: [{ key: "sql", label: __("Write SQL instead"), icon: "lucide-square-pen" }],
		};
		return;
	}
	running.value = true;
	setTimeout(() => {
		running.value = false;
		ds.columns = guess_columns(t);
		ds.rows = sample_rows(t);
		said.value = __("{0} rows · read in {1} s", [fmt(t.rows), "0.31"]);
	}, 350);
}
function fix_link() {
	setTimeout(() => {
		for (const c of ds.columns)
			if (c.names_of === "User") Object.assign(c, { fieldtype: "Link", options: "User" });
	}, 400);
}
function run() {
	running.value = true;
	setTimeout(() => {
		running.value = false;
		ran.value = sql.value;
		if (!sql.value.trim()) {
			refusal.value = {
				icon: "lucide-square-pen",
				kind: "empty",
				message: __("Write a SELECT first"),
			};
			return;
		}
		if (down.value) {
			refusal.value = down_refusal();
			return;
		}
		const r = SQL_RESULT[ds.source];
		refusal.value = null;
		ds.columns = r.columns.map((c) => ({ ...c }));
		ds.rows = r.rows;
		said.value = __("{0} rows · read in {1} s", [fmt(r.total), r.seconds]);
	}, 450);
}
function act(key) {
	if (key === "retry") {
		refusal.value = null;
		running.value = true;
		setTimeout(() => {
			running.value = false;
			refusal.value = down_refusal();
		}, 500);
	}
	if (key === "sql") to_sql();
}
function to_sql() {
	Object.assign(ds, { kind: "SQL", table: null, columns: [], rows: null });
	refusal.value = null;
	said.value = "";
	screen.value = "dataset";
}
function fill_sample() {
	sql.value = SOURCE_SQL[ds.source];
}

// -- A: the top row: Reads, the kind, the table
const reads_menu = computed(() => [
	{
		group: __("Reads"),
		hideLabel: true,
		options: [
			{
				label: __("This site's database"),
				icon: "lucide-database",
				onClick: () => set_source(""),
			},
			...Object.keys(SOURCES).map((n) => ({
				label: n,
				icon: ds.source === n ? "lucide-check" : "lucide-database-zap",
				onClick: () => set_source(n),
			})),
		],
	},
]);
function set_source(n) {
	ds.source = n;
	Object.assign(ds, { table: null, columns: [], rows: null });
	refusal.value = down.value && n ? down_refusal() : null;
	said.value = "";
}
const KINDS = [
	{ value: "Table", label: __("One table") },
	{ value: "SQL", label: __("SQL") },
];
watch(
	() => ds.kind,
	(k, was) => {
		if (was && k !== was && props.idea === "A") {
			Object.assign(ds, { table: null, columns: [], rows: null });
			refusal.value = down.value && ds.source ? down_refusal() : null;
			said.value = "";
		}
	}
);
const picker = ref(null);
function open_tables(e) {
	const el = e.currentTarget;
	picker.value = {
		anchor: el,
		opener: el,
		root: {
			title: __("Tables of {0}", [ds.source]),
			placeholder: __("Search tables"),
			hints: "always",
			...(down.value
				? {
						error: __("{0} did not answer within {1} seconds", [
							SOURCES[ds.source].host,
							5,
						]),
						groups: [],
				  }
				: {
						groups: [
							{
								label: "",
								items: TABLES[ds.source].map((t) => ({
									key: t.name,
									label: t.name,
									hint: __("{0} rows", [fmt(t.rows)]),
									icon: "lucide-table-2",
									table: t.name,
								})),
							},
						],
				  }),
		},
	};
}
function picked({ item }) {
	if (item?.table) read_table(item.table);
}

// -- the Dataset page's words
const dialect = (n) => SOURCES[n]?.database_type;
const hint = computed(() =>
	ds.source
		? __(
				"A SELECT in {0}'s own SQL, run on {1}: read-only, for at most 15 seconds and 100,000 rows.",
				[dialect(ds.source), ds.source]
		  )
		: ""
);
const reads_line = computed(() => {
	if (which.value === "reader") return __("Reads Data Source {0}", [ds.source]);
	if (props.idea === "A") return "";
	if (ds.kind === "Table" && ds.table)
		return __("Reads table {0} of Data Source {1}", [ds.table, ds.source]);
	return __("Reads Data Source {0}, in {1}'s own SQL", [ds.source, dialect(ds.source)]);
});
const save_disabled = computed(() => {
	if (refusal.value) return __("It could not be read: read it again first");
	if (!ds.rows) return ds.kind === "SQL" ? __("Run the query first") : __("Pick a table first");
	return "";
});
const waiting = computed(() =>
	ds.kind === "Table" && !ds.source
		? {
				icon: "lucide-table-2",
				message: __("This site's tables are its DocTypes"),
				detail: __("Explore a DocType for its rows, or write SQL over several."),
		  }
		: ds.kind === "Table"
		? {
				icon: "lucide-table-2",
				message: ds.source ? __("Pick a table of {0}", [ds.source]) : __("Pick a table"),
				detail: __(
					"It is read whole. Its columns are found from it, and you confirm their types."
				),
		  }
		: null
);
const title = computed(() => {
	if (which.value === "reader") return "Tickets";
	return __("New Dataset");
});

// -- B: the browser
const browse_tables = computed(() => TABLES[browse.source] || []);
const browse_table = computed(() => table_of(browse.source, browse.table));
const guessed = computed(() => (browse_table.value ? guess_columns(browse_table.value) : []));
function make_from(source, table) {
	ds.source = source;
	screen.value = "dataset";
	read_table(table);
}
function sql_on(source) {
	ds.source = source;
	to_sql();
}

// -- C: the source's page
const source_view = computed(() => source_copy("Helpdesk"));

open_case("table");
</script>

<template>
	<div class="flex flex-col gap-2">
		<div class="flex flex-wrap items-center gap-2">
			<div class="max-w-full self-start overflow-x-auto">
				<TabButtons v-model="which" :options="CASES" data-cases />
			</div>
			<Button
				v-if="screen === 'dataset' && ds.kind === 'SQL' && which !== 'reader'"
				variant="ghost"
				icon-left="lucide-clipboard-paste"
				:label="__('Type the sample query')"
				data-fill
				@click="fill_sample"
			/>
		</div>

		<!-- B: browse first -->
		<Page6 v-if="screen === 'browse'" :title="__('New Dataset')" nav="Datasets" :height="560">
			<div class="flex min-w-0 flex-1 flex-col">
				<p class="border-b border-outline-gray-1 px-4 py-3 text-p-base text-ink-gray-6">
					{{ __("Where are its rows? Pick a table to read it whole, or write SQL.") }}
				</p>
				<div class="grid min-h-0 flex-1 grid-cols-[12rem_15rem_1fr]">
					<div
						class="flex flex-col gap-0.5 overflow-y-auto border-r border-outline-gray-1 p-2"
					>
						<span class="px-2 pb-1 pt-1 text-xs font-medium text-ink-gray-5">{{
							__("Database")
						}}</span>
						<button
							v-for="n in ['', ...Object.keys(SOURCES)]"
							:key="n"
							type="button"
							class="flex h-8 items-center gap-2 rounded-3 px-2 text-left text-base text-ink-gray-8 hover:bg-surface-gray-2"
							:class="browse.source === n ? 'bg-surface-gray-3' : ''"
							:data-browse-source="n || 'site'"
							@click="
								Object.assign(browse, {
									source: n,
									table: n ? TABLES[n][0].name : null,
								})
							"
						>
							<span
								:class="n ? 'lucide-database-zap' : 'lucide-database'"
								class="size-4 text-ink-gray-6"
							/>
							<span class="truncate">{{ n || __("This site's database") }}</span>
						</button>
					</div>
					<div
						class="flex flex-col gap-0.5 overflow-y-auto border-r border-outline-gray-1 p-2"
					>
						<span class="px-2 pb-1 pt-1 text-xs font-medium text-ink-gray-5">{{
							browse.source ? __("Tables") : __("This site's database")
						}}</span>
						<template v-if="!browse.source">
							<p class="px-2 py-1 text-p-sm text-ink-gray-6">
								{{
									__(
										"This site's tables are its DocTypes: explore one, or write SQL over several."
									)
								}}
							</p>
						</template>
						<ResultState
							v-else-if="down && browse.source === 'Helpdesk'"
							kind="failed"
							class="!min-h-0 !px-2 !py-6"
							:message="__('{0} did not answer', [browse.source])"
							:detail="
								__(
									'Nothing answered at {0} within 5 seconds. Its tables show when it answers.',
									[SOURCES.Helpdesk.host]
								)
							"
							:actions="[
								{ key: 'retry', label: __('Retry'), icon: 'lucide-rotate-cw' },
								{
									key: 'open',
									label: __('Open {0}', ['Helpdesk']),
									icon: 'lucide-database-zap',
								},
							]"
							data-refusal
						/>
						<template v-else>
							<button
								v-for="t in browse_tables"
								:key="t.name"
								type="button"
								class="flex h-8 items-center gap-2 rounded-3 px-2 text-left hover:bg-surface-gray-2"
								:class="browse.table === t.name ? 'bg-surface-gray-3' : ''"
								:data-browse-table="t.name"
								@click="browse.table = t.name"
							>
								<span
									class="lucide-table-2 size-4 text-ink-gray-6"
									aria-hidden="true"
								/>
								<span class="flex-1 truncate text-base text-ink-gray-8">{{
									t.name
								}}</span>
								<span class="text-sm tabular-nums text-ink-gray-5">{{
									fmt(t.rows)
								}}</span>
							</button>
						</template>
						<button
							v-if="!(down && browse.source === 'Helpdesk')"
							type="button"
							class="mt-1 flex h-8 items-center gap-2 rounded-3 px-2 text-left text-base text-ink-gray-7 hover:bg-surface-gray-2"
							data-write-sql
							@click="sql_on(browse.source)"
						>
							<span
								class="lucide-square-pen size-4 text-ink-gray-6"
								aria-hidden="true"
							/>
							{{ __("Write SQL instead…") }}
						</button>
					</div>
					<div class="flex min-w-0 flex-col overflow-y-auto p-4">
						<template v-if="browse_table && !(down && browse.source === 'Helpdesk')">
							<div class="flex items-baseline justify-between gap-3">
								<h4 class="text-base font-semibold text-ink-gray-8">
									{{ browse_table.name }}
								</h4>
								<span class="text-sm text-ink-gray-5">{{
									__("{0} rows · {1} columns", [
										fmt(browse_table.rows),
										browse_table.columns.length,
									])
								}}</span>
							</div>
							<div
								class="mt-3 grid grid-cols-[1fr_auto_auto] gap-x-6 gap-y-2 text-sm"
							>
								<span class="text-ink-gray-5">{{ __("Column") }}</span>
								<span class="text-ink-gray-5">{{ __("In the database") }}</span>
								<span class="text-ink-gray-5">{{ __("Read as") }}</span>
								<template v-for="c in guessed" :key="c.fieldname">
									<span class="text-ink-gray-8">{{ c.fieldname }}</span>
									<span class="font-mono text-ink-gray-6">{{ c.db_type }}</span>
									<span class="text-ink-gray-8">{{ c.fieldtype }}</span>
								</template>
							</div>
							<p
								v-if="browse_table.rows > 100000"
								class="mt-4 text-p-sm text-ink-red-7"
							>
								{{
									__(
										"Over 100,000 rows: a table is read whole, so write SQL that groups it."
									)
								}}
							</p>
							<div class="mt-auto flex items-center justify-end gap-2 pt-4">
								<Button
									variant="solid"
									icon-left="lucide-database"
									:label="__('Make a Dataset of {0}', [browse_table.name])"
									:disabled="browse_table.rows > 100000"
									data-make
									@click="make_from(browse.source, browse_table.name)"
								/>
							</div>
						</template>
					</div>
				</div>
			</div>
		</Page6>

		<!-- C: the source's page lists its tables -->
		<Page6
			v-else-if="screen === 'source'"
			title="Helpdesk"
			nav="Data Sources"
			sources_item
			:height="source_tab === 'Connection' ? 700 : 560"
		>
			<template #actions>
				<Button icon-left="lucide-plug-zap" :label="__('Test Connection')" />
				<Button variant="solid" icon-left="lucide-save" :label="__('Save')" disabled />
			</template>
			<div class="flex min-w-0 flex-1 flex-col gap-4 overflow-auto px-6 py-4">
				<div class="self-start">
					<TabButtons
						v-model="source_tab"
						:options="[
							{ value: 'Tables', label: __('Tables') },
							{ value: 'Connection', label: __('Connection') },
						]"
						data-source-tabs
					/>
				</div>
				<ConnectForm v-if="source_tab === 'Connection'" :source="source_view" saved wide />
				<ResultState
					v-else-if="down"
					kind="failed"
					:message="
						__('Data Source {0}: {1} did not answer within {2} seconds', [
							'Helpdesk',
							'db.helpdesk.example.com',
							5,
						])
					"
					:detail="
						__('Its tables show when it answers. Test Connection says what fails.')
					"
					data-refusal
				/>
				<div v-else class="flex flex-col" data-tables>
					<div
						class="grid grid-cols-[1fr_7rem_6rem_10rem] items-center gap-4 border-b border-outline-gray-2 px-3 pb-2 text-sm text-ink-gray-5"
					>
						<span>{{ __("Table") }}</span>
						<span class="text-right">{{ __("Rows") }}</span>
						<span class="text-right">{{ __("Columns") }}</span>
						<span />
					</div>
					<div
						v-for="t in TABLES.Helpdesk"
						:key="t.name"
						class="grid h-11 grid-cols-[1fr_7rem_6rem_10rem] items-center gap-4 border-b border-outline-gray-1 px-3"
					>
						<span class="flex items-center gap-2 text-base text-ink-gray-8">
							<span
								class="lucide-table-2 size-4 text-ink-gray-6"
								aria-hidden="true"
							/>{{ t.name }}
						</span>
						<span class="text-right text-base tabular-nums text-ink-gray-7">{{
							fmt(t.rows)
						}}</span>
						<span class="text-right text-base tabular-nums text-ink-gray-7">{{
							t.columns.length
						}}</span>
						<span class="flex justify-end">
							<Button
								v-if="t.rows <= 100000"
								:label="__('Make a Dataset')"
								:data-make="t.name"
								@click="make_from('Helpdesk', t.name)"
							/>
							<span v-else class="text-p-sm text-ink-gray-5">{{
								__("Too many rows")
							}}</span>
						</span>
					</div>
					<button
						type="button"
						class="mt-2 flex h-8 items-center gap-2 self-start rounded-3 px-2 text-base text-ink-gray-7 hover:bg-surface-gray-2"
						data-write-sql
						@click="sql_on('Helpdesk')"
					>
						<span class="lucide-plus size-4 text-ink-gray-6" aria-hidden="true" />
						{{ __("New SQL Dataset on Helpdesk") }}
					</button>
				</div>
			</div>
		</Page6>

		<!-- the Dataset page, every idea -->
		<DatasetPage
			v-else
			v-model:sql="sql"
			:title="title"
			:height="600"
			:reads_line="reads_line"
			:sql_box="ds.kind === 'SQL'"
			:hint="hint"
			:placeholder="ds.source ? `select … from ${TABLES[ds.source][0].name}` : ''"
			:running="running"
			:said="ran !== null && ran !== sql ? __('Changed since the last run') : said"
			:columns="ds.columns"
			:rows="ds.rows"
			:refusal="refusal"
			:waiting="waiting"
			:reader="which === 'reader'"
			:roles="[]"
			:description="
				which === 'reader' ? __('Every ticket of the help desk, read live.') : ''
			"
			:save_disabled="save_disabled"
			@run="run"
			@action="act"
		>
			<template v-if="idea === 'A' && which !== 'reader'" #top>
				<div class="flex flex-wrap items-center gap-2" data-top-row>
					<span class="text-sm text-ink-gray-6">{{ __("Reads") }}</span>
					<Dropdown :options="reads_menu" align="start">
						<Button
							:icon-left="ds.source ? 'lucide-database-zap' : 'lucide-database'"
							icon-right="lucide-chevron-down"
							:label="ds.source || __('This site\'s database')"
							data-reads
						/>
					</Dropdown>
					<TabButtons v-model="ds.kind" :options="KINDS" data-kind />
					<Button
						v-if="ds.kind === 'Table' && ds.source"
						:icon-left="ds.table ? 'lucide-table-2' : undefined"
						icon-right="lucide-chevron-down"
						:label="ds.table || __('Pick a table')"
						data-pick-table
						@click="open_tables"
					/>
				</div>
			</template>
		</DatasetPage>

		<PickerPopover
			v-if="picker"
			:anchor="picker.anchor"
			:opener="picker.opener"
			:width="300"
			:root="picker.root"
			@pick="picked"
			@close="picker = null"
		/>
	</div>
</template>
