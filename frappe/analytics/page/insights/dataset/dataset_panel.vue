<script setup>
// A Dataset's panel (choice 24 A): Columns, Rows (live or stored, ticket 196), Readers and Description, as a Metric's panel draws its
// sections (grammar S1). A column is an item whose type picker sets its label and its type: where
// its first values are names of one DocType, "Link to <DocType>" is offered first; a Link goes on to
// its DocType or a Dataset with a key column, a Currency to its currency; a Link to a DocType has a
// checkbox under it to ignore User Permissions, as a DocField has. A column's picker also makes it
// the key column, the one a Link of another Dataset matches. Readers are roles, with one line under them, always (choice 26
// A): a reader sees the rows their User Permissions on its Link columns allow. A reader of the
// Dataset meets its columns and description as text, and no Readers.
import { computed, reactive, ref } from "vue";
import { call, Checkbox, Textarea } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import Item from "../builder_shell/item.vue";
import PickerPopover from "../builder_shell/picker_popover.vue";
import Section from "../builder_shell/section.vue";
import LabelStep from "./label_step.vue";
import StoredRows from "./stored_rows.vue";
import { wider_words } from "./inputs.js";
import {
	column_problem,
	currency_level,
	doctype_level,
	limiting_doctypes,
	readers_line,
	role_level,
	type_current,
	type_icon,
	type_level,
	type_tag,
	type_words,
} from "./columns.js";

const props = defineProps({
	// {columns, roles, description}: what the page holds now
	doc: { type: Object, required: true },
	can_write: { type: Boolean, default: false },
	// the columns are those of the query as it stands: else they wait for a run
	columns_ready: { type: Boolean, default: true },
	columns_empty: { type: String, default: "" },
	// the DocTypes its query reads, and how many rows the table counts
	reads: { type: Array, default: () => [] },
	total: { type: Number, default: null },
	readonly_note: { type: String, default: "" },
	// a standard one's Duplicate, beside the note, when the reader may make the copy
	copy_action: { type: Function, default: null },
	// a System Manager's: how its rows are kept, as saved (`stored_state`), and Refresh now
	stored_state: { type: Object, default: null },
	stored_changed: { type: Boolean, default: false },
	refresh_asking: { type: Boolean, default: false },
	// a Query Dataset (ticket 210): always stored; the roles on it that cannot read an input (R232)
	query_kind: { type: Boolean, default: false },
	// a File Dataset: its rows are its file's, read on every view, nothing kept
	file_kind: { type: Boolean, default: false },
	wider: { type: Array, default: () => [] },
	// a Frappe site's DocType it reads (ticket 236): {doctype, parent, source, synced_on, entries}
	site: { type: Object, default: null },
});
const emit = defineEmits(["refresh", "added"]);

// -- a DocType's Dataset: its columns are the sync's; a person leaves one out or adds one back
const shown = computed(() => new Set(props.doc.columns.map((c) => c.fieldname)));
const offered_fields = computed(() =>
	(props.site?.entries || []).filter(
		(e) => e.column && ["hidden", "column"].includes(e.state) && !shown.value.has(e.fieldname)
	)
);
const gone = computed(() =>
	(props.site?.entries || []).filter((e) => e.state === "gone").map((e) => e.label)
);
const far_of = computed(() =>
	Object.fromEntries((props.site?.entries || []).map((e) => [e.fieldname, e]))
);
function site_about(c) {
	const e = far_of.value[c.fieldname];
	// a Link whose DocType has no Dataset yet reads as text
	if (e?.fieldtype === "Link" && c.fieldtype !== "Link" && e.options)
		return __("Links to {0} on the site: make its Dataset to follow it", [e.options]);
	return "";
}
function open_fields({ anchor, opener }) {
	open.value = {
		kind: "field",
		anchor,
		opener,
		root: {
			title: __("Add a column"),
			placeholder: __("Search fields"),
			noun: __("field"),
			hints: "always",
			groups: [
				{
					label: "",
					items: offered_fields.value.map((e) => ({
						key: e.fieldname,
						label: e.label,
						hint: type_tag(e.column, null, __),
						icon: type_icon(e.column.fieldtype),
						field: e,
					})),
				},
			],
		},
		current: [],
		depth: 0,
	};
}

// -- the lists the pickers offer, asked once
const lists = reactive({ doctypes: null, currencies: null, roles: null, targets: null });
function listed(key, ask, make) {
	const level = reactive({ ...make([]), loading: !lists[key] });
	if (lists[key]) Object.assign(level, make(lists[key]));
	else
		ask()
			.then((rows) => {
				lists[key] = rows || [];
				Object.assign(level, make(lists[key]), { loading: false });
			})
			.catch(() =>
				Object.assign(level, { loading: false, error: __("The list could not load.") })
			);
	return level;
}
// what a Link may point at: the Datasets with a key column, then the DocTypes
const doctypes = () =>
	listed(
		"targets",
		() =>
			Promise.all([
				call("frappe.analytics.page.insights.api.get_sources").then(
					(s) => s?.doctypes || []
				),
				call("frappe.client.get_list", {
					doctype: "Dataset",
					filters: { key_column: ["is", "set"] },
					fields: ["name", "key_column"],
					order_by: "name asc",
					limit_page_length: 0,
				}),
			]).then(([d, sets]) => ({ doctypes: d, datasets: sets || [] })),
		(rows) => doctype_level(rows.doctypes || [], __, rows.datasets || [])
	);
const currencies = (c) =>
	listed(
		"currencies",
		() =>
			call("frappe.client.get_list", {
				doctype: "Currency",
				filters: { enabled: 1 },
				fields: ["name", "currency_name"],
				order_by: "name asc",
				limit_page_length: 0,
			}),
		(rows) => currency_level(c, props.doc.columns, rows, __)
	);
const label_editor = (c) => ({
	kind: "editor",
	title: __("Label"),
	full: 150,
	component: LabelStep,
	props: { label: c.label || "", made: made_label(c.fieldname) },
});
const made_label = (name) =>
	String(name)
		.split("_")
		.filter(Boolean)
		.map((w) => w[0].toUpperCase() + w.slice(1))
		.join(" ");

// -- one picker at a time, opened from an item or a section's +
const open = ref(null); // {kind, col?, anchor, opener, root, current, depth}
function open_type(c, el) {
	if (!props.can_write) return;
	open.value = {
		kind: "type",
		col: c,
		// under the item that opened it, never over it (quiet screens, rule 5)
		anchor: el,
		opener: el,
		root: type_level(
			c,
			props.doc.columns,
			{
				doctypes,
				currencies: () => currencies(c),
				label_editor,
				key_column: props.doc.key_column,
				title_column: props.doc.title_column,
			},
			__
		),
		// it opens on its label and types, as every column's does, its type checked; a Link's
		// DocType and a Currency's currency are one step on
		current: type_current(c),
		depth: 0,
	};
}
function open_roles({ anchor, opener }) {
	open.value = {
		kind: "role",
		anchor,
		opener,
		root: listed(
			"roles",
			() => call("frappe.analytics.page.insights.api.get_reader_roles"),
			(rows) => role_level(rows, props.doc.roles, __)
		),
		current: [],
		depth: 0,
	};
}
function pick({ item, value }) {
	const o = open.value;
	if (!o || !item) return;
	if (o.kind === "type" && item.key === "Label" && typeof value === "string")
		o.col.label = value;
	else if (o.kind === "type" && item.key === "Key") props.doc.key_column = item.key_column;
	else if (o.kind === "type" && item.key === "Title") props.doc.title_column = item.title_column;
	else if (o.kind === "type" && item.set) Object.assign(o.col, item.set);
	else if (o.kind === "role" && item.role) props.doc.roles.push(item.role);
	else if (o.kind === "field" && item.field) {
		props.doc.columns.push({ link_to: null, options: null, ...item.field.column });
		emit("added");
	}
}
const people = (r) => {
	const n = lists.roles?.find((x) => x.name === r)?.people;
	if (n === undefined) return "";
	return n === 1 ? __("1 person") : __("{0} people", [n]);
};

const told = computed(() =>
	readers_line(
		{
			roles: props.doc.roles,
			reads: props.reads,
			limits: limiting_doctypes(props.doc.columns),
		},
		__
	)
);
// a reader's people are asked once, so each role on the list says how many hold it
if (props.can_write)
	call("frappe.analytics.page.insights.api.get_reader_roles")
		.then((rows) => (lists.roles = rows || []))
		.catch(() => null);
</script>

<template>
	<div class="flex flex-col" data-dataset-panel>
		<p
			v-if="!can_write && readonly_note"
			class="border-b border-outline-gray-1 py-3 text-p-sm text-ink-gray-5"
			data-readonly-note
		>
			<span
				class="lucide-lock mr-1 inline-block size-3.5 align-[-2px]"
				aria-hidden="true"
			/>{{ readonly_note }}
			<button
				v-if="copy_action"
				type="button"
				class="ml-1 whitespace-nowrap text-ink-gray-7 underline decoration-outline-gray-3 underline-offset-2 hover:decoration-ink-gray-6"
				data-duplicate
				@click="copy_action"
			>
				{{ __("Duplicate") }}
			</button>
		</p>
		<p
			v-if="site"
			class="border-b border-outline-gray-1 py-3 text-p-sm text-ink-gray-6"
			data-dataset="site"
		>
			{{
				site.parent
					? __("{0} of {1}, on {2}", [site.doctype, site.parent, site.source])
					: __("{0}, on {1}", [site.doctype, site.source])
			}}<span v-if="site.synced_on"> · {{ __("synced {0}", [site.synced_on]) }}</span>
		</p>
		<p
			v-if="gone.length"
			class="flex items-start gap-1.5 border-b border-outline-gray-1 py-3 text-p-sm text-ink-gray-7"
			data-dataset="gone"
		>
			<span
				class="lucide-triangle-alert mt-0.5 size-3.5 shrink-0 text-ink-amber-6"
				aria-hidden="true"
			/>
			<span class="min-w-0 break-words">{{
				__("Gone from {0}: {1}", [site.source, gone.join(", ")])
			}}</span>
		</p>
		<Section
			:title="__('Columns')"
			:can_add="Boolean(site) && can_write && offered_fields.length > 0"
			:add_label="__('Add a column')"
			:adding="open?.kind === 'field'"
			:count="columns_ready ? doc.columns.length : 0"
			:empty="columns_empty || __('Run the query to find its columns')"
			:readonly="!can_write"
			data-section="columns"
			@add="open_fields"
		>
			<template v-for="c in columns_ready ? doc.columns : []" :key="c.fieldname">
				<Item
					:icon="type_icon(c.fieldtype)"
					:label="c.label || c.fieldname"
					:value="type_tag(c, doc.key_column, __, doc.title_column)"
					:about="
						site_about(c) ||
						type_words(c, doc.key_column, __, doc.title_column, doc.columns)
					"
					:broken="can_write ? column_problem(c, doc.columns, __) : ''"
					:active="open?.col === c"
					:removable="Boolean(site) && can_write && c.fieldname !== doc.key_column"
					:readonly="!can_write"
					:focus_key="`col:${c.fieldname}`"
					:data-row="`col:${c.fieldname}`"
					@open="(el) => !site && open_type(c, el)"
					@remove="doc.columns.splice(doc.columns.indexOf(c), 1)"
				/>
				<Checkbox
					v-if="
						can_write && c.fieldtype === 'Link' && c.link_to !== 'Dataset' && c.options
					"
					class="mb-1 pl-2"
					size="sm"
					:label="__('Ignore User Permissions')"
					:model-value="Boolean(c.ignore_user_permissions)"
					:data-ignore="c.fieldname"
					@update:model-value="(v) => (c.ignore_user_permissions = v ? 1 : 0)"
				/>
			</template>
		</Section>
		<StoredRows
			v-if="(can_write || stored_state) && !file_kind"
			:doc="doc"
			:can_write="can_write"
			:state="stored_state"
			:changed="stored_changed"
			:asking="refresh_asking"
			:query_kind="query_kind"
			:shown_total="total"
			@refresh="emit('refresh')"
		/>
		<Section
			v-if="can_write"
			:title="__('Readers')"
			:add_label="__('Add readers')"
			:adding="open?.kind === 'role'"
			:count="doc.roles.length"
			:empty="__('System Manager only')"
			data-section="readers"
			@add="open_roles"
		>
			<Item
				v-for="r in doc.roles"
				:key="r"
				icon="lucide-users"
				:label="r"
				:value="people(r)"
				:focus_key="`role:${r}`"
				:data-row="`role:${r}`"
				@open="() => null"
				@remove="doc.roles.splice(doc.roles.indexOf(r), 1)"
			/>
			<p class="text-p-sm text-ink-gray-5" data-dataset="readers-line">{{ told }}</p>
			<p
				v-for="w in wider_words(wider, __)"
				:key="w"
				class="flex items-start gap-1.5 text-p-sm text-ink-gray-7"
				data-dataset="wider-readers"
			>
				<span
					class="lucide-triangle-alert mt-0.5 size-3.5 shrink-0 text-ink-amber-6"
					aria-hidden="true"
				/>
				<span class="min-w-0 break-words">{{ w }}</span>
			</p>
		</Section>
		<Section
			v-if="can_write || doc.description"
			:title="__('Description')"
			:can_add="false"
			:count="1"
			data-section="description"
		>
			<Textarea
				v-if="can_write"
				:model-value="doc.description || ''"
				:rows="3"
				:aria-label="__('Description')"
				data-dataset="description"
				@update:model-value="(v) => (doc.description = v || null)"
			/>
			<p v-else class="whitespace-pre-line text-base text-ink-gray-7">
				{{ doc.description }}
			</p>
		</Section>

		<PickerPopover
			v-if="open"
			:key="open.kind + (open.col?.fieldname || '')"
			:anchor="open.anchor"
			:opener="open.opener"
			:root="open.root"
			:current="open.current"
			:open_depth="open.depth"
			width="anchor"
			@pick="pick"
			@close="open = null"
		/>
	</div>
</template>
