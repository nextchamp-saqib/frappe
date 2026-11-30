<script setup>
// One list of the product's records (charts, dashboards, metrics), as frappe-ui's List draws one
// (grammar N2): a search, a count, a column head that sorts, a row that opens, and a row's ⋯. The
// screen that uses it reads the rows and says the words; a cell is the row's value unless the
// screen fills its `cell-<key>` slot.
import { computed, ref } from "vue";
import { Alert, Button, Dropdown, TextInput } from "frappe-ui";
import { List, ListCell, ListHeader, ListHeaderCellSort, ListRow, ListRows } from "frappe-ui/list";
import { translate as __ } from "@framework/ui/utils";

import ResultState from "./builder_shell/result_state.vue";

const props = defineProps({
	// null while the first page is read
	rows: { type: Array, default: null },
	// [{key, label, width, sort?: (row) => value, first?: "asc"|"desc"}]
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
const dir = (by) => (sort.value.by === by ? sort.value.order : null);
function toggle_sort(col) {
	sort.value =
		sort.value.by === col.key
			? { by: col.key, order: sort.value.order === "asc" ? "desc" : "asc" }
			: { by: col.key, order: col.first || "asc" };
}
const widths = computed(() => [
	...props.columns.map((c) => c.width),
	...(props.menu ? ["2.5rem"] : []),
]);
// data-<name>="…": what scripts and tests find
const data = (part) => ({ [`data-${props.name}`]: part });
const anchors = {};
defineExpose({ anchor: (row) => anchors[row.name] || null });
</script>

<template>
	<div class="h-full overflow-y-auto bg-surface-base" v-bind="data('root')">
		<div class="mx-auto flex max-w-5xl flex-col gap-4 px-4 py-6">
			<div class="flex flex-wrap items-center justify-between gap-3">
				<TextInput
					v-model="search"
					class="w-full sm:w-72"
					type="search"
					:placeholder="search_label"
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

			<Alert
				v-if="note"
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
				class="text-p-base text-ink-gray-5"
				v-bind="data('empty')"
			>
				{{ empty_words }}
			</p>
			<div
				v-else-if="rows"
				class="overflow-x-auto rounded border border-outline-gray-1"
				v-bind="data('list')"
			>
				<List class="w-full min-w-[44rem] list-row-px-3" :columns="widths">
					<ListHeader>
						<ListHeaderCellSort
							v-for="col in columns"
							:key="col.key"
							:direction="dir(col.key)"
							@click="toggle_sort(col)"
							>{{ col.label }}</ListHeaderCellSort
						>
						<ListCell v-if="menu"
							><span class="sr-only">{{ __("Actions") }}</span></ListCell
						>
					</ListHeader>
					<ListRows :items="sorted" :item-key="(r) => r.name" v-slot="{ item, value }">
						<ListRow
							:value="value"
							v-bind="{ [`data-${name}-row`]: item.name }"
							@click="emit('open', item)"
						>
							<ListCell
								v-for="(col, i) in columns"
								:key="col.key"
								:class="i ? 'text-ink-gray-6' : 'gap-2'"
							>
								<template v-if="i === 0">
									<span
										v-if="icon"
										:class="icon(item)"
										class="size-4 shrink-0 text-ink-gray-5"
										aria-hidden="true"
									/>
									<a
										:href="href(item)"
										class="truncate text-ink-gray-8"
										:title="item[col.key]"
										@click.prevent.stop="emit('open', item)"
										>{{ item[col.key] }}</a
									>
								</template>
								<slot v-else :name="`cell-${col.key}`" :row="item">
									<span class="truncate" :title="String(item[col.key] ?? '')">{{
										item[col.key] ?? "–"
									}}</span>
								</slot>
							</ListCell>
							<ListCell v-if="menu" class="justify-end" @click.stop>
								<Dropdown
									:options="menu(item)"
									align="end"
									@update:open="(o) => o && emit('menu-open', item)"
								>
									<template #default="{ ...attrs }">
										<Button
											v-bind="attrs"
											variant="ghost"
											icon="lucide-ellipsis"
											:aria-label="
												__('Actions for {0}', [item[columns[0].key]])
											"
											:ref="(b) => b && (anchors[item.name] = b.$el || b)"
										/>
									</template>
								</Dropdown>
							</ListCell>
						</ListRow>
					</ListRows>
				</List>
			</div>
		</div>
		<slot />
	</div>
</template>
