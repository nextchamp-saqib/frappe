<script setup>
// Choice 26 (ticket 179): who reads a Dataset, said honestly. Its role list is the only gate: a
// reader with a role on it reads every row the query gives, and what limits them on the DocTypes
// the query reads (a DocType's own rules, User Permissions) does not apply. An empty list is
// System Manager only. The ideas differ in when the writer is told, and whether a reader is:
//   A  a line beside the roles, always; a reader is told nothing
//   B  a step when a role is added: who it is and what they will see; a reader's About says it
//   C  who, by name: how many read more here than on the DocType, and a list of them; a reader
//      sees a line over the rows
// Two Datasets: Open Assignments over ToDo (ToDo shows a person only their own), and Submitted
// Invoices (User Permissions limit some Sales Users to one Company).
import { computed, ref, watch } from "vue";
import { Button, Dialog, Popover, TabButtons } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import EditorStep from "../../builder_shell/editor_step.vue";
import Item from "../../builder_shell/item.vue";
import PickerPopover from "../../builder_shell/picker_popover.vue";
import Section from "../../builder_shell/section.vue";
import { field_icon } from "../../builder_shell/use_field_picker.js";
import ListTable from "../../list_table.vue";
import Frame4 from "../round4/frame4.vue";
import Page5 from "./page5.vue";
import SqlBox from "./sql_box.vue";
import { role_level } from "./levels5.js";
import { LIMITS, cell, editable, people_of, type_words } from "./sample5.js";

const props = defineProps({ idea: { type: String, required: true } });

const CASES = [
	{ value: "assignments", label: __("Open Assignments, over ToDo") },
	{ value: "invoices", label: __("Submitted Invoices") },
	{ value: "reader", label: __("What a reader sees") },
];
const which = ref("assignments");

// each Dataset as its writer has it now; Open Assignments starts with no readers
// saved: its writer has said assigned_to is a Link to User
const assignments = { ...editable("assignments"), title: __("Open Assignments") };
Object.assign(assignments.columns[0], { fieldtype: "Link", options: "User" });
const sets = ref({
	assignments,
	invoices: editable("invoices"),
});
const ds = computed(() => sets.value[which.value === "reader" ? "assignments" : which.value]);
const limits = computed(() => LIMITS[ds.value.key]);
const total = computed(() => ds.value.total.toLocaleString("en-IN"));
const people = (r) => people_of(r);
const limited = (r) => limits.value.limited[r] || 0;

// what is said of one role, in B's step and C's list
function said_of(role, d = ds.value) {
	const l = LIMITS[d.key];
	const n = people_of(role);
	const k = l.limited[role] || 0;
	const all = __("They will read all {0} rows.", [d.total.toLocaleString("en-IN")]);
	if (!k) return all;
	return d.key === "assignments"
		? __(
				"{0} On ToDo, {1} of them see only the ToDos assigned to them or by them; here they see everyone's.",
				[all, k]
		  )
		: __(
				"{0} On Sales Invoice, {1} of them are limited to one Company by User Permissions; here they see every company's.",
				[all, k]
		  );
}
// every reader together, for C
const readers_total = computed(() => ds.value.roles.reduce((s, r) => s + people_of(r), 0));
const readers_limited = computed(() => ds.value.roles.reduce((s, r) => s + limited(r), 0));

// ---- the picker: a role to add; in B a step that says what adding it means
const open = ref(null);
const draft = ref(null);
function open_roles({ anchor, opener }) {
	open.value = {
		anchor,
		opener,
		root: role_level(ds.value.roles, {
			then:
				props.idea === "B"
					? (role) => {
							draft.value = role;
							return {
								kind: "editor",
								title: role,
								editor: "confirm",
								full: 230,
							};
					  }
					: null,
		}),
	};
}
function picked({ item, value }) {
	const role = value || item?.role;
	if (role && !ds.value.roles.includes(role)) ds.value.roles.push(role);
}
function remove_role(r) {
	ds.value.roles = ds.value.roles.filter((x) => x !== r);
}
watch(which, () => (open.value = null));

// ---- C: who, by name
const who_open = ref(false);
const FIRST = [
	"Meera Iyer",
	"Ravi Menon",
	"Ana Costa",
	"Jon Park",
	"Li Wei",
	"Sara Khan",
	"Omar Haddad",
	"Priya Nair",
	"Tom Berg",
	"Aiko Sato",
	"Lucas Silva",
	"Nina Roy",
	"Dev Patel",
	"Ella Novak",
];
const who_rows = computed(() => {
	const rows = [];
	for (const role of ds.value.roles) {
		const n = people_of(role);
		const k = limited(role);
		for (let i = 0; i < n; i++)
			rows.push({
				name: `${role}-${i}`,
				person: FIRST[(i + role.length) % FIRST.length],
				role,
				there:
					i < k
						? ds.value.key === "assignments"
							? __("{0}, their own", [12 + ((i * 7) % 30)])
							: __("One company's")
						: __("All"),
				here: __("All"),
				more: i < k,
			});
	}
	return rows.sort((a, b) => Number(b.more) - Number(a.more));
});

// ---- the writer's page: the query and a few rows at the left (read only here), the panel right
const columns = computed(() =>
	ds.value.columns.map((c) => ({
		key: c.fieldname,
		label: c.fieldname,
		align: ["Int", "Currency"].includes(c.fieldtype) ? "end" : undefined,
		format: (_, row) => cell(c, row),
	}))
);
const sql = computed({ get: () => ds.value.sql, set: () => {} });

// ---- the reader: Meera, a Projects User, explores Open Assignments
const reader_rows = [
	["Meera Iyer", 312],
	["Ravi Menon", 287],
	["Ana Costa", 251],
	["Jon Park", 236],
	["Li Wei", 198],
].map(([g, n]) => ({ name: g, g, n }));
const tab = ref("Data");
</script>

<template>
	<div class="flex flex-col gap-2">
		<div class="max-w-full self-start overflow-x-auto">
			<TabButtons v-model="which" :options="CASES" data-cases />
		</div>

		<!-- the writer -->
		<Page5 v-if="which !== 'reader'" :title="ds.title" :parent="__('Datasets')" :height="560">
			<template #actions>
				<Button variant="solid" icon-left="lucide-save" :label="__('Save')" />
			</template>
			<div class="flex min-h-0 min-w-0 flex-1 flex-col gap-3 overflow-auto p-4">
				<SqlBox
					v-model="sql"
					:rows="6"
					:max_lines="7"
					:said="__('{0} rows · read in {1} s', [total, ds.seconds])"
				/>
				<div
					class="flex min-h-[12rem] flex-1 flex-col overflow-hidden rounded-4 border border-outline-gray-2"
				>
					<ListTable class="min-h-0 flex-1" :columns="columns" :rows="ds.rows" scroll />
				</div>
			</div>
			<aside
				class="flex w-full shrink-0 flex-col overflow-y-auto border-outline-gray-1 px-4 max-md:border-t md:w-[19rem] md:border-l"
				data-panel
			>
				<Section :title="__('Columns')" :can_add="false" :count="ds.columns.length">
					<Item
						v-for="c in ds.columns"
						:key="c.fieldname"
						:icon="field_icon(c)"
						:label="c.fieldname"
						:value="type_words(c)"
						:removable="false"
					/>
				</Section>
				<Section
					:title="__('Readers')"
					:add_label="__('Add readers')"
					:adding="Boolean(open)"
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
						:value="
							idea === 'B'
								? __('{0} people · all rows', [people(r)])
								: __('{0} people', [people(r)])
						"
						@remove="remove_role(r)"
					/>
					<!-- A: said once, beside the roles, whatever is on the list -->
					<p v-if="idea === 'A'" class="text-p-sm text-ink-gray-5" data-told>
						{{
							ds.roles.length
								? ds.key === "assignments"
									? __(
											"Each reader sees all {0} rows. On ToDo most people see only their own ToDos: that limit does not apply here.",
											[total]
									  )
									: __(
											"Each reader sees all {0} rows. User Permissions that limit them on Sales Invoice and Company do not apply here.",
											[total]
									  )
								: __(
										"A reader you add sees every row this query gives, whatever limits them on the DocTypes it reads."
								  )
						}}
					</p>
					<!-- C: who, by name -->
					<div
						v-if="idea === 'C' && ds.roles.length"
						class="flex flex-col gap-1.5"
						data-told
					>
						<p class="text-p-sm text-ink-gray-6">
							{{
								readers_limited
									? __(
											"{0} people read all {1} rows. {2} of them see fewer on {3}.",
											[readers_total, total, readers_limited, limits.doctype]
									  )
									: __("{0} people read all {1} rows.", [readers_total, total])
							}}
						</p>
						<Button
							class="self-start"
							variant="subtle"
							icon-left="lucide-users"
							:label="__('See who')"
							data-who
							@click="who_open = true"
						/>
					</div>
				</Section>
			</aside>
		</Page5>

		<!-- the reader: Meera explores it -->
		<template v-else>
			<div
				v-if="idea === 'C'"
				class="flex items-start gap-2 rounded-4 bg-surface-gray-2 px-3 py-2 text-p-sm text-ink-gray-7"
				data-told
			>
				<span
					class="lucide-eye mt-0.5 size-4 shrink-0 text-ink-gray-5"
					aria-hidden="true"
				/>
				<span>{{
					__(
						"You see every row of Open Assignments, as its writer chose. On ToDo you see only your own: that limit does not apply here."
					)
				}}</span>
			</div>
			<Frame4 v-model:tab="tab" :height="420">
				<template #result>
					<div class="flex h-full min-h-0 flex-col gap-2 p-3">
						<div class="flex items-center gap-2">
							<span class="min-w-0 truncate text-base font-medium text-ink-gray-8">{{
								__("Open Assignments by Assigned To › Full Name")
							}}</span>
							<span class="flex-1" />
							<Popover v-if="idea === 'B'" side="bottom" align="end">
								<template #trigger>
									<Button
										variant="ghost"
										icon="lucide-info"
										:aria-label="__('About this source')"
										data-about
									/>
								</template>
								<template #default>
									<div
										class="flex w-72 flex-col gap-1.5 p-1 text-p-sm"
										data-told
									>
										<span class="text-base-medium text-ink-gray-8">{{
											__("Open Assignments")
										}}</span>
										<span class="text-ink-gray-6">{{
											__(
												"A Dataset its writer opened to Projects User. You see all its rows: what limits you on ToDo does not apply here."
											)
										}}</span>
									</div>
								</template>
							</Popover>
						</div>
						<ListTable
							class="min-h-0 flex-1"
							:columns="[
								{
									key: 'g',
									label: __('Assigned To › Full Name'),
									width: 'minmax(10rem,2fr)',
								},
								{
									key: 'n',
									label: __('Count'),
									width: '7rem',
									align: 'end',
									format: (v) => v.toLocaleString('en-IN'),
								},
							]"
							:rows="reader_rows"
						/>
						<p class="text-sm text-ink-gray-5">{{ __("5 rows") }}</p>
					</div>
				</template>
				<Section :title="__('Source')" :can_add="false" :count="1">
					<Item
						icon="lucide-database"
						:label="__('Open Assignments')"
						:value="__('1,284 rows')"
						:removable="false"
					/>
				</Section>
				<Section :title="__('Group By')" :can_add="false" :count="1">
					<Item
						icon="lucide-type"
						:label="__('Assigned To › Full Name')"
						:removable="false"
					/>
				</Section>
				<Section :title="__('Values')" :can_add="false" :count="1">
					<Item icon="lucide-hash" :label="__('Count')" :removable="false" />
				</Section>
			</Frame4>
			<p class="text-sm text-ink-gray-5">
				{{
					idea === "A"
						? __("A: the reader is told nothing. The rows are what the writer chose.")
						: idea === "B"
						? __("B: the reader is told in the source's About (ⓘ).")
						: __("C: the reader sees a line over the rows.")
				}}
			</p>
		</template>

		<PickerPopover
			v-if="open"
			:anchor="open.anchor"
			:opener="open.opener"
			width="anchor"
			:root="open.root"
			:current="[]"
			@pick="picked"
			@close="open = null"
		>
			<template #editor="{ done }">
				<EditorStep :apply_label="__('Add as readers')" @apply="done(draft)">
					<div class="flex flex-col gap-2" data-told>
						<span class="text-base-medium text-ink-gray-8">{{
							__("{0} people hold {1}", [people(draft), draft])
						}}</span>
						<p class="text-p-sm text-ink-gray-6">{{ said_of(draft) }}</p>
					</div>
				</EditorStep>
			</template>
		</PickerPopover>

		<Dialog v-model:open="who_open" :title="__('Who reads {0}', [ds.title])">
			<div class="flex flex-col gap-3">
				<p class="text-p-base text-ink-gray-6">
					{{
						__("Each person on the readers' roles, what they see on {0}, and here.", [
							limits.doctype,
						])
					}}
				</p>
				<div class="max-h-80 overflow-auto">
					<ListTable
						:columns="[
							{ key: 'person', label: __('Person'), width: 'minmax(8rem,1.4fr)' },
							{
								key: 'role',
								label: __('Role'),
								width: 'minmax(7rem,1fr)',
								phone: false,
							},
							{
								key: 'there',
								label: __('Rows on {0}', [limits.doctype]),
								width: 'minmax(8rem,1.2fr)',
							},
							{ key: 'here', label: __('Rows here'), width: '5.5rem' },
						]"
						:rows="who_rows"
					/>
				</div>
			</div>
		</Dialog>
	</div>
</template>
