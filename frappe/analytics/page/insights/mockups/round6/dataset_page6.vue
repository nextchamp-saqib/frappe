<script setup>
// The Dataset page as it is built (choice 24 A, ticket 180), drawn for a Dataset that reads a Data
// Source (ticket 185): what it reads over the query or the table, the rows, and the panel with
// Columns (a type picker on each, the Link hint first where its first values are a DocType's
// names), Readers and Description. A reader sees the source's name and the rows, never its host,
// its table or its SQL.
import { computed, ref } from "vue";
import { Button } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import Item from "../../builder_shell/item.vue";
import PickerPopover from "../../builder_shell/picker_popover.vue";
import ResultState from "../../builder_shell/result_state.vue";
import Section from "../../builder_shell/section.vue";
import { field_icon } from "../../builder_shell/use_field_picker.js";
import ListTable from "../../list_table.vue";
import Page6 from "./page6.vue";
import SqlBox from "./sql_box6.vue";
import { type_current, type_level } from "../round5/levels5.js";
import { type_words } from "../round5/run5.js";

const props = defineProps({
	title: { type: String, required: true },
	height: { type: Number, default: 600 },
	nav: { type: String, default: "Datasets" },
	// what it reads: a line over the rows ("Reads table tickets of Data Source Helpdesk")
	reads_line: { type: String, default: "" },
	// the SQL box, with its line under it; none: a Table Dataset
	sql_box: { type: Boolean, default: false },
	hint: { type: String, default: "" },
	placeholder: { type: String, default: "" },
	running: { type: Boolean, default: false },
	said: { type: String, default: "" },
	// [{fieldname, fieldtype, options, names_of}], changed in place by the type picker
	columns: { type: Array, default: () => [] },
	// rows as arrays in the columns' order; null: nothing read yet
	rows: { type: Array, default: null },
	// {message, detail, actions}: a refusal or a failure where the rows would be
	refusal: { type: Object, default: null },
	// before anything is read: what to do first
	waiting: { type: Object, default: null },
	reader: { type: Boolean, default: false },
	roles: { type: Array, default: () => [] },
	description: { type: String, default: "" },
	save_disabled: { type: String, default: "" },
});
const sql = defineModel("sql", { type: String, default: "" });
const emit = defineEmits(["run", "action", "save"]);

const label_of = (f) => f.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
const table_columns = computed(() =>
	props.columns.map((c, i) => ({
		key: String(i),
		label: label_of(c.fieldname),
		align: ["Int", "Float", "Currency"].includes(c.fieldtype) ? "end" : undefined,
		figure:
			["Int", "Float", "Currency", "Date", "Datetime"].includes(c.fieldtype) || undefined,
		blank: __("empty"),
		format: (v) =>
			v === null || v === undefined
				? ""
				: c.fieldtype === "Float"
				? Number(v).toLocaleString("en-US", {
						minimumFractionDigits: 2,
						maximumFractionDigits: 2,
				  })
				: String(v),
	}))
);
const table_rows = computed(() =>
	(props.rows || []).map((r, n) =>
		Object.fromEntries([["name", n], ...r.map((v, i) => [String(i), v])])
	)
);

// the type picker of a column
const open = ref(null);
function open_type(c, el) {
	open.value = {
		col: c,
		anchor: el?.closest?.("section")?.querySelector("[data-section-head]") || el,
		opener: el,
		root: type_level(c, props.columns),
		current: type_current(c),
		depth: ["Link", "Currency"].includes(c.fieldtype) ? 1 : 0,
	};
}
function picked({ item }) {
	if (open.value && item?.set) Object.assign(open.value.col, item.set);
}
</script>

<template>
	<Page6 :title="title" :nav="nav" :height="height">
		<template #actions>
			<slot name="actions">
				<template v-if="!reader">
					<Button icon="lucide-panel-right-close" :aria-label="__('Hide panel')" />
					<Button
						variant="solid"
						icon-left="lucide-save"
						:label="__('Save')"
						:disabled="Boolean(save_disabled)"
						:title="save_disabled || undefined"
						data-save
						@click="emit('save')"
					/>
				</template>
				<Button v-else icon-left="lucide-compass" :label="__('Explore')" />
			</slot>
		</template>
		<div class="flex min-h-0 min-w-0 flex-1 flex-col gap-3 overflow-auto p-4">
			<slot name="top" />
			<p v-if="reads_line" class="text-sm text-ink-gray-6" data-reads-line>
				{{ reads_line }}
			</p>
			<SqlBox
				v-if="sql_box && !reader"
				v-model="sql"
				:rows="6"
				:hint="hint"
				:placeholder="placeholder"
				:running="running"
				:said="said"
				@run="emit('run')"
			/>
			<div
				class="flex min-h-[16rem] flex-1 flex-col overflow-hidden rounded-4 border border-outline-gray-2"
				:class="running ? 'opacity-40 transition-opacity delay-150 duration-200' : ''"
			>
				<ResultState
					v-if="refusal"
					:kind="refusal.kind || 'refused'"
					:icon="refusal.icon"
					:message="refusal.message"
					:detail="refusal.detail"
					:actions="refusal.actions || []"
					data-refusal
					@action="(k) => emit('action', k)"
				/>
				<ResultState
					v-else-if="!rows"
					kind="empty"
					:icon="waiting?.icon || 'lucide-play'"
					:message="waiting?.message || __('Run the query to see its rows')"
					:detail="waiting?.detail || ''"
					:actions="[]"
				/>
				<ListTable
					v-else
					class="min-h-0 flex-1"
					:columns="table_columns"
					:rows="table_rows"
					scroll
				/>
			</div>
			<p
				v-if="said && !sql_box && rows"
				class="-mt-1 text-right text-sm tabular-nums text-ink-gray-5"
			>
				{{ said }}
			</p>
		</div>
		<aside
			class="flex w-[19rem] shrink-0 flex-col overflow-y-auto border-l border-outline-gray-1 px-4"
			data-panel
		>
			<Section
				:title="__('Columns')"
				:can_add="false"
				:count="rows ? columns.length : 0"
				:readonly="reader"
				:empty="
					refusal
						? __('Its columns show when it is read')
						: sql_box
						? __('Run the query to find its columns')
						: __('Pick a table to find its columns')
				"
			>
				<Item
					v-for="c in rows ? columns : []"
					:key="c.fieldname"
					:icon="field_icon(c)"
					:label="label_of(c.fieldname)"
					:value="type_words(c)"
					:removable="false"
					:readonly="reader"
					:active="open?.col === c"
					:data-row="'col-' + c.fieldname"
					@open="(el) => open_type(c, el)"
				/>
			</Section>
			<Section
				v-if="!reader"
				:title="__('Readers')"
				:add_label="__('Add readers')"
				:count="roles.length"
				:empty="__('System Manager only')"
			>
				<Item
					v-for="r in roles"
					:key="r"
					icon="lucide-users"
					:label="r"
					:value="__('8 people')"
				/>
			</Section>
			<Section
				:title="__('Description')"
				:can_add="false"
				:count="description ? 1 : 0"
				:empty="__('None')"
			>
				<p class="text-p-sm text-ink-gray-7">{{ description }}</p>
			</Section>
		</aside>
		<PickerPopover
			v-if="open"
			:key="open.col.fieldname"
			:anchor="open.anchor"
			:opener="open.opener"
			width="anchor"
			:root="open.root"
			:current="open.current"
			:open_depth="open.depth"
			@pick="picked"
			@close="open = null"
		/>
	</Page6>
</template>
