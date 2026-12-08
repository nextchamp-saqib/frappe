<script setup>
// One list of the product's records (charts, dashboards, metrics) on the island's table
// (list_table.vue, grammar N2), in a Desk list view's look (quiet screens, rule 5): a search, a
// count, a head on a grey band that sorts, a row that opens, and a row's ⋯. Its heads sort, not
// @framework/ui's SortBy: the columns are worked out ("Reads", "Used by"), not the DocType's fields
// SortBy offers. The screen that uses it reads the rows and says the words; a cell is the row's value
// unless the screen fills its `cell-<key>` slot. On a phone the title and its ⋯ stay.
import { computed, ref } from "vue";
import { Alert, TextInput } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import ResultState from "./builder_shell/result_state.vue";
import ListTable from "./list_table.vue";

const props = defineProps({
	// null while the first page is read
	rows: { type: Array, default: null },
	// [{key, label, width?, measure?, figure?, sort?: (row) => value, first?: "asc"|"desc"}]:
	// with no width a column is fitted to its values (list_table.vue)
	columns: { type: Array, required: true },
	initial_sort: { type: Object, default: () => ({ by: "modified", order: "desc" }) },
	href: { type: Function, required: true },
	// (row) => frappe-ui Dropdown options; none: no ⋯
	menu: { type: Function, default: null },
	count_words: { type: String, default: "" },
	empty_words: { type: String, default: "" },
	failed_words: { type: String, default: "" },
	error: { type: String, default: "" },
	search_label: { type: String, default: "" },
	// {text, action: {label, onClick}}: what just happened, with a way there
	note: { type: Object, default: null },
	icon: { type: Function, default: null },
	name: { type: String, required: true }, // the data-<name> attributes' name
});
const search = defineModel("search", { type: String, default: "" });
const emit = defineEmits(["open", "retry", "menu-open", "dismiss-note"]);

const sort = ref({ ...props.initial_sort });
const sorted = computed(() => {
	const rows = [...(props.rows || [])];
	const col = props.columns.find((c) => c.key === sort.value.by);
	const value = col?.sort || ((r) => r[sort.value.by]);
	const sign = sort.value.order === "asc" ? 1 : -1;
	return rows.sort((a, b) => {
		const x = value(a);
		const y = value(b);
		return (x < y ? -1 : x > y ? 1 : 0) * sign;
	});
});
// the first column's icon and its gap are part of its width
const shown = computed(() =>
	props.columns.map((c, i) =>
		i === 0 ? { ...c, extra: props.icon ? 24 : 0 } : { ...c, phone: false }
	)
);
// the screen's own cells, passed on to the table's
const first_slot = computed(() => `cell-${props.columns[0].key}`);
const others = computed(() =>
	props.columns.slice(1).map((c) => ({ ...c, slot: `cell-${c.key}` }))
);
// data-<name>="…": what scripts and tests find
const data = (part) => ({ [`data-${props.name}`]: part });
const table = ref(null);
defineExpose({ anchor: (row) => table.value?.anchor(row) || null });
</script>

<template>
	<div class="h-full overflow-y-auto bg-surface-base" v-bind="data('root')">
		<!-- home's column: every list screen starts at the page title, as home does (critic 6 #36) -->
		<div class="mx-auto flex max-w-6xl flex-col gap-4 px-4 pb-12 pt-4">
			<div class="flex flex-wrap items-center justify-between gap-3">
				<!-- as a Desk list view's standard filter: the box says Search, what it searches is the
				     page's (quiet screens, rule 1) -->
				<TextInput
					v-model="search"
					class="w-full sm:w-60"
					type="text"
					:placeholder="__('Search')"
					:aria-label="search_label"
					v-bind="data('search')"
				>
					<template #prefix>
						<span class="lucide-search size-4 text-ink-gray-5" aria-hidden="true" />
					</template>
				</TextInput>
				<span v-if="rows" class="text-sm text-ink-gray-5" v-bind="data('count')">
					{{ count_words }}
				</span>
			</div>

			<!-- a note is a sentence: frappe-ui's one-line Alert wraps it rather than cut it (B-10) -->
			<Alert
				v-if="note"
				class="!h-auto [&_[data-slot=title]]:whitespace-normal"
				theme="green"
				:title="note.text"
				:primary-action="note.action"
				dismissible
				v-bind="data('note')"
				@dismiss="emit('dismiss-note')"
			/>
			<ResultState
				v-if="error"
				kind="failed"
				:message="failed_words"
				:detail="error"
				:actions="[{ key: 'retry', label: __('Retry'), icon: 'lucide-rotate-cw' }]"
				@action="emit('retry')"
			/>
			<p
				v-else-if="rows && !rows.length"
				class="text-p-sm text-ink-gray-4"
				v-bind="data('empty')"
			>
				{{ empty_words }}
			</p>
			<ListTable
				v-else
				ref="table"
				scroll
				:columns="shown"
				:rows="sorted"
				:loading="!rows"
				:sort="{ key: sort.by, direction: sort.order }"
				sortable
				band
				:href="href"
				:menu="menu"
				:row_attrs="(r) => ({ [`data-${name}-row`]: r.name })"
				v-bind="data('list')"
				@sort="(s) => (sort = { by: s.key, order: s.direction })"
				@open="(row) => emit('open', row)"
				@menu-open="(row) => emit('menu-open', row)"
			>
				<template #[first_slot]="{ row, cut }">
					<span
						v-if="icon"
						:class="icon(row)"
						class="size-4 shrink-0 text-ink-gray-5"
						aria-hidden="true"
					/>
					<span class="truncate" :title="row[columns[0].key]">{{
						cut(row[columns[0].key])
					}}</span>
				</template>
				<template v-for="c in others" :key="c.key" #[c.slot]="{ row, cut }">
					<slot :name="c.slot" :row="row" :cut="cut">
						<span
							v-if="row[c.key] == null || row[c.key] === ''"
							class="text-ink-gray-4"
							>—</span
						>
						<span v-else class="truncate" :title="String(row[c.key])">{{
							cut(String(row[c.key]))
						}}</span>
					</slot>
				</template>
			</ListTable>
		</div>
		<slot />
	</div>
</template>
