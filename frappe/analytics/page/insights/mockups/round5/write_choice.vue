<script setup>
// Choice 24 (ticket 179): where Datasets live and how one is written. A System Manager writes a
// SELECT, runs it, confirms each column's type (a Link names its DocType: the one place a join is
// defined; a Currency names its currency), and says which roles read it. The list is the same in
// every idea (Definitions › Datasets, as Metrics); the ideas differ in the page that writes one:
//   A  a page like a Metric's: the query and its rows at the left, Columns and Readers in the panel
//   B  three steps on one page: Query, Columns, Readers
//   C  the result is the editor: a column's head says its type and its menu sets it
// Cases: the list, a new one from empty, a saved one reopened, a refused query (four reasons).
import { computed, nextTick, ref, watch } from "vue";
import {
	Button,
	Dialogs,
	Dropdown,
	MultiSelect,
	TabButtons,
	TabList,
	TabTrigger,
	Tabs,
	TextInput,
	Textarea,
	dialog,
} from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import Item from "../../builder_shell/item.vue";
import PickerPopover from "../../builder_shell/picker_popover.vue";
import Section from "../../builder_shell/section.vue";
import { field_icon } from "../../builder_shell/use_field_picker.js";
import ListTable from "../../list_table.vue";
import Page5 from "./page5.vue";
import Result5 from "./result5.vue";
import SqlBox from "../../dataset/sql_box.vue";
import { role_level, type_current, type_level } from "./levels5.js";
import {
	ASSIGNMENTS_SQL,
	DATASETS,
	REFUSALS,
	ROLES,
	TYPES,
	editable,
	people_of,
	run,
	cell,
	type_words,
} from "./sample5.js";

const props = defineProps({ idea: { type: String, required: true } });

const CASES = [
	{ value: "list", label: __("The list") },
	{ value: "new", label: __("A new one") },
	{ value: "saved", label: __("A saved one") },
	{ value: "refused", label: __("A refused query") },
];
const which = ref("list");
const REASONS = Object.entries(REFUSALS).map(([value, r]) => ({ value, label: r.label }));
const reason = ref("write");

// the Dataset on the page, what its last run gave, and the query as it was then
const ds = ref(null);
const sql = ref("");
const outcome = ref(null);
const ran_sql = ref(null);
const running = ref(false);
const saved = ref(false);
const step = ref("Query");
// the picker open now: a column's type, or a role to add
const open = ref(null);
// the idea's own box: the page is drawn in a shadow root, which `document` does not search
const here = ref(null);

let case_now = null;
function open_case(c, key = null) {
	case_now = c;
	which.value = c;
	open.value = null;
	step.value = "Query";
	if (c === "new") {
		ds.value = { ...editable("assignments"), title: "", columns: [], roles: [] };
		sql.value = "";
		outcome.value = null;
		ran_sql.value = null;
		saved.value = false;
	} else if (c === "saved") {
		ds.value = editable(key || "invoices");
		sql.value = ds.value.sql;
		outcome.value = { dataset: ds.value.key };
		ran_sql.value = sql.value;
		saved.value = true;
	} else if (c === "refused") {
		ds.value = { ...editable("assignments"), title: "", columns: [], roles: [] };
		sql.value = REFUSALS[reason.value].sql;
		outcome.value = { refused: reason.value };
		ran_sql.value = sql.value;
		saved.value = false;
	}
}
watch(which, (c) => c !== case_now && open_case(c));
watch(reason, () => which.value === "refused" && open_case("refused"));
open_case("list");

const rows_ok = computed(() => Boolean(outcome.value?.dataset));
const stale = computed(() => rows_ok.value && sql.value !== ran_sql.value);
// the rows are those of the sample the query reads; a new one finds its columns on its first run
const shown = computed(() => {
	if (!rows_ok.value) return ds.value;
	const d = DATASETS[outcome.value.dataset];
	return { ...ds.value, rows: d.rows };
});
const said = computed(() => {
	if (!rows_ok.value) return "";
	const d = DATASETS[outcome.value.dataset];
	return __("{0} rows · read in {1} s", [d.total.toLocaleString("en-IN"), d.seconds]);
});
function do_run() {
	running.value = true;
	setTimeout(() => {
		running.value = false;
		const o = run(sql.value);
		outcome.value = o;
		ran_sql.value = sql.value;
		if (o.dataset) {
			// a run keeps the types already said for a column of the same name
			const said_before = new Map(ds.value.columns.map((c) => [c.fieldname, c]));
			ds.value.columns = DATASETS[o.dataset].columns.map((c) => ({
				...(said_before.get(c.fieldname) || c),
			}));
			if (props.idea === "B" && which.value === "new" && !said_before.size)
				nextTick(() => (step.value = "Columns"));
		}
	}, 350);
}
function fill_sample() {
	sql.value = ASSIGNMENTS_SQL;
}

const title = computed(() =>
	which.value === "list" ? __("Datasets") : ds.value?.title || __("New Dataset")
);
const why_not_save = computed(() => {
	if (!outcome.value || !rows_ok.value)
		return outcome.value?.refused
			? __("The query is refused: change it and run it again")
			: __("Run the query first");
	if (stale.value) return __("Run the changed query first");
	return "";
});
const dirty = ref(false);
function save() {
	if (why_not_save.value) return;
	if (saved.value) {
		dirty.value = false;
		return;
	}
	dialog.prompt({
		title: __("Save Dataset"),
		fields: [
			{ name: "title", label: __("Title"), type: "text", defaultValue: "", required: true },
		],
		confirmLabel: __("Save"),
		onConfirm: ({ values, close, setError }) => {
			if (!values.title?.trim()) return setError(__("A Dataset needs a title"));
			ds.value.title = values.title.trim();
			saved.value = true;
			dirty.value = false;
			close();
		},
	});
}
watch(
	() => [sql.value, JSON.stringify(ds.value?.columns), JSON.stringify(ds.value?.roles)],
	(now, before) => {
		if (before && which.value !== "list") dirty.value = true;
	}
);
watch(which, () => nextTick(() => (dirty.value = false)));

// ---- the picker: a column's type, or a role to add
function anchor_of(el) {
	return el?.closest?.("section")?.querySelector("[data-section-head]") || el;
}
function open_type(c, el, anchor = null) {
	open.value = {
		kind: "type",
		col: c,
		anchor: anchor || anchor_of(el),
		opener: el,
		root: type_level(c, ds.value.columns),
		current: type_current(c),
		width: anchor ? 272 : "anchor",
		// a Link or a Currency opens on its DocType or its currency, Back to the types
		depth: ["Link", "Currency"].includes(c.fieldtype) ? 1 : 0,
	};
}
function open_roles({ anchor, opener }) {
	open.value = { kind: "role", anchor, opener, root: role_level(ds.value.roles), current: [] };
}
function picked({ item }) {
	if (!open.value || !item) return;
	if (open.value.kind === "type" && item.set) Object.assign(open.value.col, item.set);
	if (open.value.kind === "role" && item.role) ds.value.roles.push(item.role);
}
function remove_role(r) {
	ds.value.roles = ds.value.roles.filter((x) => x !== r);
}
const people = (r) => __("{0} people", [people_of(r)]);

// ---- B: the Columns step's table, a row a column with its first values
const first_values = (c) =>
	(shown.value?.rows || [])
		.slice(0, 3)
		.map((r) => cell(c, r))
		.join(", ");
const column_rows = computed(() =>
	(ds.value?.columns || []).map((c) => ({
		name: c.fieldname,
		col: c,
		type: type_words(c),
		values: first_values(c),
	}))
);
function open_column_row(row) {
	const el = here.value?.querySelector(`[data-col="${row.name}"]`);
	open_type(row.col, el, el);
}
const STEPS = ["Query", "Columns", "Readers"];
// a step after Query opens only on rows of the query as it stands, as Next does
const step_disabled = computed(() =>
	rows_ok.value && !stale.value
		? {}
		: { Columns: why_not_save.value, Readers: why_not_save.value }
);

// ---- C: a head says its column's type, and its menu sets it
const head_label = (c) => `${c.fieldname} · ${type_words(c)}`;
function head_menu(c) {
	const set = (s) => () => Object.assign(c, s);
	const at = () => here.value?.querySelector(`[data-head="${c.fieldname}"]`);
	const groups = [];
	if (c.names_of && !(c.fieldtype === "Link" && c.options === c.names_of))
		groups.push({
			group: __("Its values are names of a DocType"),
			options: [
				{
					label: `Link · ${c.names_of}`,
					icon: "lucide-sparkles",
					onClick: set({ fieldtype: "Link", options: c.names_of }),
				},
			],
		});
	groups.push({
		group: __("Type"),
		options: TYPES.map((t) => ({
			label: ["Link", "Currency"].includes(t.type) ? `${t.type}…` : t.type,
			icon: field_icon({ fieldtype: t.type }),
			selected: c.fieldtype === t.type,
			onClick: ["Link", "Currency"].includes(t.type)
				? () =>
						setTimeout(() => {
							const el = at();
							open.value = {
								kind: "type",
								col: c,
								anchor: el,
								opener: el?.querySelector("button") || el,
								root: type_level(c, ds.value.columns),
								current: type_current(c),
								width: 272,
								start: t.type,
							};
						}, 0)
				: set({ fieldtype: t.type, options: "" }),
		})),
	});
	return groups;
}
// C opens the picker straight on the DocTypes or the currencies: the type was said in the menu
const c_root = computed(() => {
	const o = open.value;
	if (!o?.start) return o?.root;
	const item = o.root.groups.flatMap((g) => g.items).find((i) => i.key === o.start);
	return item?.next ? item.next() : o.root;
});
const role_options = computed(() =>
	ROLES.filter((r) => r.name !== "System Manager").map((r) => ({
		label: r.name,
		value: r.name,
		description: people(r.name),
	}))
);

// ---- the list
const LIST_ROWS = Object.values(DATASETS).map((d) => ({
	name: d.key,
	title: d.key === "assignments" ? __("Open Assignments") : d.title,
	reads: d.reads.join(", "),
	readers: d.roles.length ? d.roles.join(", ") : __("System Manager only"),
	changed: d.changed === __("Not saved") ? __("Administrator · today") : d.changed,
}));
const search = ref("");
const listed = computed(() =>
	LIST_ROWS.filter((r) => r.title.toLowerCase().includes(search.value.trim().toLowerCase()))
);
function open_listed(row) {
	open_case("saved", row.name);
	if (row.name === "assignments") ds.value.title = __("Open Assignments");
}
</script>

<template>
	<div ref="here" class="flex flex-col gap-2">
		<div class="flex flex-wrap items-center gap-2">
			<div class="max-w-full self-start overflow-x-auto">
				<TabButtons v-model="which" :options="CASES" data-cases />
			</div>
			<div v-if="which === 'refused'" class="max-w-full self-start overflow-x-auto">
				<TabButtons v-model="reason" :options="REASONS" data-reasons />
			</div>
			<Button
				v-if="which === 'new'"
				variant="ghost"
				icon-left="lucide-clipboard-paste"
				:label="__('Type the sample query')"
				data-fill
				@click="fill_sample"
			/>
		</div>

		<!-- the list: the same in every idea, under Definitions beside Metrics -->
		<Page5 v-if="which === 'list'" :title="__('Datasets')" :height="420">
			<template #actions>
				<Button
					variant="solid"
					icon-left="lucide-plus"
					:label="__('New Dataset')"
					data-new
					@click="open_case('new')"
				/>
			</template>
			<div class="flex min-w-0 flex-1 flex-col gap-3 overflow-auto p-4">
				<div class="flex items-center gap-3">
					<div class="w-full max-w-72">
						<TextInput
							v-model="search"
							type="search"
							:placeholder="__('Search datasets by name')"
						>
							<template #prefix
								><span
									class="lucide-search size-4 text-ink-gray-5"
									aria-hidden="true"
							/></template>
						</TextInput>
					</div>
					<span class="ml-auto text-sm text-ink-gray-5">{{
						__("{0} datasets", [listed.length])
					}}</span>
				</div>
				<ListTable
					:columns="[
						{ key: 'title', label: __('Title'), width: 'minmax(10rem,2fr)' },
						{ key: 'reads', label: __('Reads'), width: 'minmax(8rem,1.4fr)' },
						{
							key: 'readers',
							label: __('Readers'),
							width: 'minmax(8rem,1.4fr)',
							phone: false,
						},
						{
							key: 'changed',
							label: __('Changed'),
							width: 'minmax(10rem,1.3fr)',
							phone: false,
						},
					]"
					:rows="listed"
					clickable
					@open="open_listed"
				/>
			</div>
		</Page5>

		<!-- A: a page like a Metric's -->
		<Page5 v-else-if="idea === 'A'" :title="title" :parent="__('Datasets')" :height="560">
			<template #actions>
				<span v-if="saved && !dirty" class="text-sm text-ink-gray-5">{{
					__("Saved")
				}}</span>
				<Button
					variant="solid"
					icon-left="lucide-save"
					:label="__('Save')"
					:disabled="Boolean(why_not_save) || (saved && !dirty)"
					:title="why_not_save || undefined"
					data-save
					@click="save"
				/>
			</template>
			<div class="flex min-h-0 min-w-0 flex-1 flex-col gap-3 overflow-auto p-4">
				<SqlBox
					v-model="sql"
					:rows="which === 'saved' ? 7 : 6"
					:running="running"
					:said="stale ? __('Changed since the last run') : said"
					@run="do_run"
				/>
				<div
					class="flex min-h-[16rem] flex-1 flex-col overflow-hidden rounded-4 border border-outline-gray-2"
				>
					<Result5 :outcome="outcome" :dataset="shown" />
				</div>
			</div>
			<aside
				class="flex w-full shrink-0 flex-col overflow-y-auto border-outline-gray-1 px-4 max-md:border-t md:w-[19rem] md:border-l"
				data-panel
			>
				<Section
					:title="__('Columns')"
					:can_add="false"
					:count="rows_ok ? ds.columns.length : 0"
					:empty="
						outcome?.refused
							? __('Its columns show again when the query runs')
							: __('Run the query to find its columns')
					"
				>
					<Item
						v-for="c in rows_ok ? ds.columns : []"
						:key="c.fieldname"
						:icon="field_icon(c)"
						:label="c.fieldname"
						:value="type_words(c)"
						:removable="false"
						:active="open?.col === c"
						:data-row="'col-' + c.fieldname"
						@open="(el) => open_type(c, el)"
					/>
				</Section>
				<Section
					:title="__('Readers')"
					:add_label="__('Add readers')"
					:adding="open?.kind === 'role'"
					:count="ds.roles.length"
					:empty="__('System Manager only')"
					data-readers
					@add="open_roles"
				>
					<Item
						v-for="r in ds.roles"
						:key="r"
						icon="lucide-users"
						:label="r"
						:value="people(r)"
						@remove="remove_role(r)"
					/>
				</Section>
				<Section :title="__('Description')" :can_add="false" :count="1">
					<Textarea
						v-model="ds.description"
						:rows="3"
						:placeholder="__('What its rows are, for whoever reads it')"
					/>
				</Section>
			</aside>
		</Page5>

		<!-- B: three steps on one page -->
		<Page5 v-else-if="idea === 'B'" :title="title" :parent="__('Datasets')" :height="560">
			<template #actions>
				<span v-if="saved && !dirty" class="text-sm text-ink-gray-5">{{
					__("Saved")
				}}</span>
				<Button
					variant="solid"
					icon-left="lucide-save"
					:label="__('Save')"
					:disabled="Boolean(why_not_save) || (saved && !dirty)"
					:title="why_not_save || undefined"
					data-save
					@click="save"
				/>
			</template>
			<Tabs v-model="step" class="flex min-h-0 min-w-0 flex-1 flex-col">
				<TabList class="shrink-0 px-4" data-steps>
					<TabTrigger
						v-for="(s, i) in STEPS"
						:key="s"
						:value="s"
						:label="`${i + 1}  ${__(s)}`"
						:disabled="!!step_disabled[s]"
						:title="step_disabled[s] || undefined"
					/>
				</TabList>
				<div class="flex min-h-0 flex-1 flex-col overflow-auto p-4">
					<template v-if="step === 'Query'">
						<div class="flex min-h-0 flex-1 flex-col gap-3">
							<SqlBox
								v-model="sql"
								:rows="6"
								:running="running"
								:said="stale ? __('Changed since the last run') : said"
								@run="do_run"
							/>
							<div
								class="flex min-h-[14rem] flex-1 flex-col overflow-hidden rounded-4 border border-outline-gray-2"
							>
								<Result5 :outcome="outcome" :dataset="shown" />
							</div>
						</div>
					</template>
					<template v-else-if="step === 'Columns'">
						<div class="flex flex-col gap-3">
							<p class="text-p-base text-ink-gray-6">
								{{
									__(
										"Each type was guessed from the first rows. Click a column whose type is wrong. A Link names the DocType its values are records of: charts reach that DocType's fields through it."
									)
								}}
							</p>
							<ListTable
								:columns="[
									{
										key: 'name',
										label: __('Column'),
										width: 'minmax(8rem,1fr)',
									},
									{ key: 'type', label: __('Type'), width: 'minmax(9rem,1fr)' },
									{
										key: 'values',
										label: __('First values'),
										width: 'minmax(10rem,2fr)',
										phone: false,
									},
								]"
								:rows="column_rows"
								:row_attrs="(r) => ({ 'data-col': r.name })"
								clickable
								@open="open_column_row"
							/>
						</div>
					</template>
					<template v-else>
						<div class="flex max-w-xl flex-col">
							<Section
								:title="__('Readers')"
								:add_label="__('Add readers')"
								:adding="open?.kind === 'role'"
								:count="ds.roles.length"
								:empty="__('System Manager only')"
								data-readers
								@add="open_roles"
							>
								<Item
									v-for="r in ds.roles"
									:key="r"
									icon="lucide-users"
									:label="r"
									:value="people(r)"
									@remove="remove_role(r)"
								/>
							</Section>
							<Section :title="__('Description')" :can_add="false" :count="1">
								<Textarea
									v-model="ds.description"
									:rows="3"
									:placeholder="__('What its rows are, for whoever reads it')"
								/>
							</Section>
						</div>
					</template>
				</div>
				<div
					class="flex shrink-0 items-center justify-end gap-2 border-t border-outline-gray-1 px-4 py-2.5"
				>
					<Button
						v-if="step !== 'Query'"
						variant="ghost"
						icon-left="lucide-arrow-left"
						:label="__('Back')"
						@click="step = STEPS[STEPS.indexOf(step) - 1]"
					/>
					<Button
						v-if="step !== 'Readers'"
						icon-right="lucide-arrow-right"
						:label="__('Next: {0}', [__(STEPS[STEPS.indexOf(step) + 1])])"
						:disabled="!rows_ok || stale"
						:title="!rows_ok || stale ? why_not_save : undefined"
						data-next
						@click="step = STEPS[STEPS.indexOf(step) + 1]"
					/>
				</div>
			</Tabs>
		</Page5>

		<!-- C: the result is the editor -->
		<Page5 v-else :title="title" :parent="__('Datasets')" :height="560">
			<template #actions>
				<span v-if="saved && !dirty" class="text-sm text-ink-gray-5">{{
					__("Saved")
				}}</span>
				<Dropdown
					:options="[
						{
							label: __('Description…'),
							icon: 'lucide-text',
							onClick: () =>
								dialog.prompt({
									title: __('Description'),
									fields: [
										{
											name: 'd',
											label: __('What its rows are'),
											type: 'textarea',
											defaultValue: ds.description,
										},
									],
									confirmLabel: __('Apply'),
									onConfirm: ({ values, close }) => {
										ds.description = values.d;
										close();
									},
								}),
						},
					]"
					align="end"
				>
					<Button icon="lucide-ellipsis" :aria-label="__('More')" variant="ghost" />
				</Dropdown>
				<Button
					variant="solid"
					icon-left="lucide-save"
					:label="__('Save')"
					:disabled="Boolean(why_not_save) || (saved && !dirty)"
					:title="why_not_save || undefined"
					data-save
					@click="save"
				/>
			</template>
			<div class="flex min-h-0 min-w-0 flex-1 flex-col gap-3 overflow-auto p-4">
				<div class="flex flex-wrap items-center gap-x-3 gap-y-1.5" data-readers>
					<span class="text-sm font-semibold text-ink-gray-8">{{ __("Readers") }}</span>
					<div class="w-full max-w-sm">
						<MultiSelect
							v-model="ds.roles"
							:options="role_options"
							:placeholder="__('System Manager only')"
						/>
					</div>
				</div>
				<SqlBox
					v-model="sql"
					:rows="5"
					:running="running"
					:said="stale ? __('Changed since the last run') : said"
					@run="do_run"
				/>
				<p v-if="rows_ok" class="text-p-sm text-ink-gray-5">
					{{
						__(
							"Each head says its column's type, guessed from the first rows. Click a head to change it."
						)
					}}
				</p>
				<div
					class="flex min-h-[15rem] flex-1 flex-col overflow-hidden rounded-4 border border-outline-gray-2"
				>
					<Result5
						:outcome="outcome"
						:dataset="shown"
						:head_label="head_label"
						:head_menu="head_menu"
					/>
				</div>
			</div>
		</Page5>

		<!-- the imperative dialogs' host: the island's mount renders no FrappeUIProvider -->
		<Dialogs />
		<PickerPopover
			v-if="open"
			:key="open.kind + (open.col?.fieldname || '') + (open.start || '')"
			:anchor="open.anchor"
			:opener="open.opener"
			:width="open.width || 'anchor'"
			:root="open.start ? c_root : open.root"
			:current="open.start ? open.current.slice(1) : open.current"
			:open_depth="open.start ? 0 : open.depth || 0"
			@pick="picked"
			@close="open = null"
		/>
	</div>
</template>
