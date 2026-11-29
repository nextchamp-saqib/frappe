<script setup>
// Choice 12: a saved list of records (spec part 8), on RV08 (the orders to deliver, the person's
// columns, oldest delivery first) and RP-A3 (an order's date by its month). The panel, then the
// card the saved list makes on a dashboard.
//   A  not grouped is a list: Columns take the place of Values; Save says "Save as list"
//   B  List is a chart type: picking it in the Chart tab swaps the Data tab's sections
//   C  the list stays Report View's; the dashboard gets a number card that opens it
import { computed, reactive, ref } from "vue";
import { Badge, Button, Dropdown } from "frappe-ui";
import { BarChart, LineChart, NumberCard } from "frappe-ui/charts";
import { translate as __ } from "@framework/ui/utils";

import { grain_level } from "../levels.js";
import { SALES_ORDER_FIELDS, TO_DELIVER } from "../sample_next.js";
import { inr } from "../sample.js";
import Frame from "../kit/frame.vue";
import ItemRow from "../kit/item_row.vue";
import PickerPopover from "../kit/picker_popover.vue";
import ResultTable from "../kit/result_table.vue";
import Section from "../kit/section.vue";

const props = defineProps({ idea: { type: String, required: true } });

const F = Object.fromEntries(SALES_ORDER_FIELDS.map((x) => [x.fieldname, x]));
F.name = { fieldname: "name", label: __("ID"), fieldtype: "Data", icon: "lucide-hash" };
const state = reactive({
	columns: [
		{ path: "name" },
		{ path: "customer" },
		{ path: "transaction_date", grain: "Month" },
		{ path: "delivery_date" },
		{ path: "base_grand_total" },
	],
	type: props.idea === "B" ? "List" : null,
});
const tab = ref(props.idea === "B" ? "Chart" : "Data");

// ---- the rows as the list shows them
const MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const nice = (d) => `${Number(d.slice(8))} ${MON[Number(d.slice(5, 7)) - 1]} ${d.slice(0, 4)}`;
function cell(c, r) {
	const v = r[c.path];
	if (F[c.path]?.fieldtype === "Date") {
		if (c.grain === "Month") return `${MON[Number(v.slice(5, 7)) - 1]} ${v.slice(0, 4)}`;
		if (c.grain === "Quarter")
			return `Q${Math.floor((Number(v.slice(5, 7)) - 1) / 3) + 1} ${v.slice(0, 4)}`;
		if (c.grain === "Year") return v.slice(0, 4);
		return nice(v);
	}
	if (c.path === "base_grand_total") return inr(v, false);
	return v;
}
const label = (c) =>
	c.path === "base_grand_total"
		? __("Grand Total")
		: c.grain && c.grain !== "Day"
		? __("{0} ({1})", [F[c.path].label, c.grain])
		: F[c.path].label;
const table_cols = computed(() =>
	state.columns.map((c, k) => ({
		key: "c" + k,
		label: label(c),
		align: c.path === "base_grand_total" ? "right" : undefined,
	}))
);
const table_rows = computed(() =>
	TO_DELIVER.map((r) => Object.fromEntries(state.columns.map((c, k) => ["c" + k, cell(c, r)])))
);

// ---- the open picker
const open = ref(null);
const col_root = () => ({
	title: __("Columns"),
	placeholder: __("Add a column…"),
	groups: [
		{
			label: __("Fields of Sales Order"),
			items: SALES_ORDER_FIELDS.filter(
				(x) => !state.columns.some((c) => c.path === x.fieldname)
			).map((x) => ({
				key: x.fieldname,
				label: x.label,
				icon: x.icon,
				field: x,
			})),
		},
	],
});
function show_add(anchor) {
	if (open.value?.anchor === anchor) return (open.value = null);
	open.value = { anchor, root: col_root(), current: [], item: null };
}
// a date column opens on how it is shown: its day, or its month (RP-A3)
function show_col(c, anchor) {
	if (open.value?.anchor === anchor) return (open.value = null);
	if (F[c.path].fieldtype !== "Date") return (open.value = null);
	const lvl = grain_level(F[c.path]);
	lvl.title = __("Show {0} by", [F[c.path].label]);
	lvl.placeholder = __("Show {0} by…", [F[c.path].label]);
	lvl.groups[0].items = ["Day", "Week", "Month", "Quarter", "Year"].map((g) => ({
		key: g,
		label: __(g),
		icon: "lucide-calendar",
	}));
	open.value = { anchor, root: lvl, current: [c.grain || "Day"], item: c };
}
function on_pick({ path }) {
	const o = open.value;
	const last = path[path.length - 1];
	if (o.item) o.item.grain = last.key === "Day" ? null : last.key;
	else state.columns.push({ path: last.key });
}
function move(c, by) {
	const k = state.columns.indexOf(c);
	const j = k + by;
	if (j < 0 || j >= state.columns.length) return;
	state.columns.splice(k, 1);
	state.columns.splice(j, 0, c);
}
const TYPES = [
	{ value: "Bar", icon: "lucide-chart-column", label: __("Bar") },
	{ value: "Line", icon: "lucide-chart-line", label: __("Line") },
	{ value: "Table", icon: "lucide-table-2", label: __("Table") },
	{ value: "List", icon: "lucide-list", label: __("List") },
];

// the dashboard card: 6 rows a page
const page = ref(0);
const PER = 6;
const card_rows = computed(() => table_rows.value.slice(page.value * PER, page.value * PER + PER));
const saved = ref(false);
const grouped = computed(() => state.type !== "List" && props.idea === "B");
// B, grouped: the orders by customer, as the Data tab now says
const by_customer = computed(() => {
	const n = {};
	for (const r of TO_DELIVER) n[r.customer] = (n[r.customer] || 0) + 1;
	return Object.entries(n)
		.sort((a, b) => b[1] - a[1])
		.map(([customer, count]) => ({ customer, count }));
});
const GROUP_COLS = [
	{ key: "customer", label: __("Customer") },
	{ key: "count", label: __("Count"), align: "right" },
];
</script>

<template>
	<div class="flex flex-col gap-4">
		<Frame v-model:tab="tab" :height="480" :result_width="520">
			<template #result>
				<div class="flex h-full flex-col">
					<div
						class="flex h-11 shrink-0 items-center gap-2 border-b border-outline-gray-1 px-3"
					>
						<span class="text-base font-medium text-ink-gray-8">{{
							__("Sales Orders to deliver")
						}}</span>
						<Badge
							variant="subtle"
							theme="gray"
							size="sm"
							:label="grouped ? __('{0} rows', [by_customer.length]) : __('42 rows')"
						/>
						<span class="flex-1" />
						<Button
							v-if="idea === 'A' || (idea === 'B' && state.type === 'List')"
							variant="solid"
							size="sm"
							icon-left="lucide-save"
							:label="saved ? __('Saved') : __('Save as list')"
							@click="saved = true"
						/>
						<Button
							v-else-if="idea === 'B'"
							variant="solid"
							size="sm"
							icon-left="lucide-save"
							:label="saved ? __('Saved') : __('Save chart')"
							@click="saved = true"
						/>
						<Dropdown
							v-else
							:options="[
								{
									label: __('Save as chart'),
									icon: 'lucide-chart-column',
									disabled: true,
								},
								{
									label: __('Open in Report View and save there'),
									icon: 'lucide-external-link',
									onClick: () => (saved = true),
								},
							]"
						>
							<Button
								variant="solid"
								size="sm"
								icon-right="lucide-chevron-down"
								:label="__('Save')"
							/>
						</Dropdown>
					</div>
					<p v-if="idea === 'C'" class="px-3 pt-2 text-sm text-ink-gray-5">
						{{
							__(
								"A list of rows is not a chart: save it as a Report View report, and put its count on a dashboard."
							)
						}}
					</p>
					<div v-if="grouped && state.type !== 'Table'" class="min-h-0 flex-1 p-3">
						<component
							:is="state.type === 'Line' ? LineChart : BarChart"
							class="h-full"
							:data="by_customer"
							x="customer"
							y="count"
							:series-config="{ count: { label: __('Count') } }"
						/>
					</div>
					<ResultTable
						v-else
						class="min-h-0 flex-1"
						:columns="grouped ? GROUP_COLS : table_cols"
						:rows="grouped ? by_customer : table_rows"
						links
					/>
				</div>
			</template>

			<!-- the Data tab -->
			<Section :title="__('Source')" add="none">
				<ItemRow
					icon="lucide-file-text"
					:label="__('Sales Order')"
					:value="__('1,495 rows')"
					:removable="false"
				/>
			</Section>
			<Section :title="__('Filters')">
				<ItemRow
					icon="lucide-list"
					:label="__('Status')"
					:value="__('To Deliver and Bill')"
				/>
			</Section>
			<template v-if="!grouped">
				<Section :title="__('Group By')">
					<p class="text-sm text-ink-gray-5">
						{{ __("Not grouped: one row per order") }}
					</p>
				</Section>
				<Section
					:title="__('Columns')"
					:add_label="__('Add a column')"
					:adding="open && !open.item"
					@add="show_add"
				>
					<ItemRow
						v-for="c in state.columns"
						:key="c.path"
						:icon="F[c.path].icon"
						:label="F[c.path].label"
						:value="c.grain || (F[c.path].fieldtype === 'Date' ? __('Day') : '')"
						:active="open?.item === c"
						@open="(el) => show_col(c, el)"
						@remove="state.columns.splice(state.columns.indexOf(c), 1)"
						@move="(by) => move(c, by)"
					/>
					<p class="text-sm text-ink-gray-5">
						{{
							__(
								"Alt+↑ ↓ moves a column. A click on a date shows it by its month or year."
							)
						}}
					</p>
				</Section>
				<Section :title="__('Order')" add="none">
					<ItemRow
						icon="lucide-arrow-down-narrow-wide"
						:label="__('Delivery Date')"
						:value="__('oldest first')"
						:removable="false"
					/>
				</Section>
			</template>
			<template v-else>
				<Section :title="__('Group By')">
					<ItemRow icon="lucide-list" :label="__('Customer')" />
				</Section>
				<Section :title="__('Values')">
					<ItemRow icon="lucide-hash" :label="__('Count')" />
				</Section>
			</template>

			<template #chart_tab>
				<Section :title="__('Type')" add="none">
					<div class="grid grid-cols-4 gap-1.5" data-types>
						<button
							v-for="t in TYPES"
							:key="t.value"
							type="button"
							class="flex h-14 flex-col items-center justify-center gap-1 rounded-4 text-sm outline-none focus-visible:ring-2 focus-visible:ring-outline-gray-3"
							:class="
								state.type === t.value || (!state.type && t.value === 'Table')
									? 'bg-surface-gray-3 text-ink-gray-9'
									: 'bg-surface-gray-1 text-ink-gray-6 hover:bg-surface-gray-2'
							"
							:aria-pressed="state.type === t.value"
							@click="idea === 'B' ? (state.type = t.value) : null"
						>
							<span :class="t.icon" class="size-4" />{{ t.label }}
						</button>
					</div>
					<p v-if="idea === 'B'" class="text-sm text-ink-gray-5">
						{{
							state.type === "List"
								? __(
										"A list shows each order: its columns are in the Data tab, in place of Group By and Values."
								  )
								: __("Bar, Line and Table group the orders; List shows each one.")
						}}
					</p>
					<p v-else class="text-sm text-ink-gray-5">
						{{
							idea === "A"
								? __("Not grouped, the result is a list: it has no chart type.")
								: __("Not grouped: no chart to draw.")
						}}
					</p>
				</Section>
			</template>

			<PickerPopover
				v-if="open"
				:key="open.anchor && (open.item?.path || 'new')"
				:anchor="open.anchor"
				:root="open.root"
				:current="open.current"
				@pick="on_pick"
				@close="open = null"
			/>
		</Frame>

		<!-- the saved list on a dashboard -->
		<div
			class="flex flex-col gap-2 rounded-5 border border-outline-gray-2 bg-surface-gray-1 p-4"
			data-dashboard
		>
			<div class="flex items-center gap-2">
				<span class="text-sm font-medium text-ink-gray-7">{{
					__("On the Sales dashboard")
				}}</span>
				<span class="text-sm text-ink-gray-5">{{ saved ? __("· just saved") : "" }}</span>
			</div>
			<div v-if="idea !== 'C'" class="grid grid-cols-[3fr_1fr] items-start gap-3">
				<div
					class="flex flex-col rounded-4 border border-outline-gray-1 bg-surface-elevation-2"
					data-list-card
				>
					<div class="flex items-start gap-2 px-4 pt-3">
						<div class="flex min-w-0 flex-1 flex-col">
							<span class="truncate text-base font-medium text-ink-gray-8">{{
								__("Sales Orders to deliver")
							}}</span>
							<span class="text-sm text-ink-gray-5">{{
								__("Any time · Status is To Deliver and Bill")
							}}</span>
						</div>
						<Button
							size="sm"
							variant="ghost"
							icon="lucide-external-link"
							:tooltip="__('Open in Explore')"
							:aria-label="__('Open in Explore')"
						/>
					</div>
					<ResultTable class="mt-1" :columns="table_cols" :rows="card_rows" links />
					<div class="flex h-10 items-center gap-2 px-3 text-sm text-ink-gray-5">
						<span class="flex-1">{{
							__("{0}–{1} of {2} orders", [
								page * PER + 1,
								Math.min(42, page * PER + PER),
								42,
							])
						}}</span>
						<Button
							size="sm"
							variant="ghost"
							icon="lucide-chevron-left"
							:aria-label="__('Previous rows')"
							:disabled="page === 0"
							@click="page--"
						/>
						<Button
							size="sm"
							variant="ghost"
							icon="lucide-chevron-right"
							:aria-label="__('Next rows')"
							:disabled="(page + 1) * PER >= 42"
							@click="page++"
						/>
					</div>
				</div>
				<NumberCard
					:title="__('Orders to deliver')"
					:value="42"
					:format="(v) => String(v)"
					:delta="-6"
					delta-suffix=""
					:delta-caption="__('vs last month')"
				/>
			</div>
			<div v-else class="grid grid-cols-[1fr_2fr] gap-3">
				<div class="flex flex-col gap-1">
					<NumberCard
						:title="__('Orders to deliver')"
						:value="42"
						:format="(v) => String(v)"
						:delta="-6"
						delta-suffix=""
						:delta-caption="__('vs last month')"
					/>
					<Button
						class="self-start"
						size="sm"
						variant="ghost"
						icon-left="lucide-external-link"
						:label="__('Open the list in Report View')"
					/>
				</div>
				<div
					class="flex items-center justify-center rounded-4 border border-dashed border-outline-gray-2 p-4 text-center text-sm text-ink-gray-5"
				>
					{{
						__(
							"The rows themselves are not on the dashboard: they open in Report View, in a new tab."
						)
					}}
				</div>
			</div>
		</div>
	</div>
</template>
