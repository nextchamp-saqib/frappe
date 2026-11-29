<script setup>
// The builder's primitives (ticket 91), each in the states of standard 1 that it can be in, on
// fixed sample data. Only in developer mode (insights.vue). Every cell is `[data-gallery=
// <primitive>-<state>]`, so a pair sheet can be made of it against its reference
// (`/desk/insights/reference`, `[data-ref=…]`). States a person makes with a hand (hover,
// focus, pressed, open, typed, keys) are made by the pair tool on the cell at rest.
import { computed, onMounted, ref } from "vue";

import ChartOptionEditor from "../builder_shell/chart_option_editor.vue";
import ChartTypes from "../builder_shell/chart_types.vue";
import CurrencyRefusal from "../builder_shell/currency_refusal.vue";
import FormulaEditor from "../builder_shell/formula_editor.vue";
import Item from "../builder_shell/item.vue";
import JoinedRows from "../builder_shell/joined_rows.vue";
import NumberCard from "../builder_shell/number_card.vue";
import PanelTabs from "../builder_shell/panel_tabs.vue";
import ResultList from "../builder_shell/result_list.vue";
import ResultState from "../builder_shell/result_state.vue";
import Section from "../builder_shell/section.vue";
import StepPicker from "../builder_shell/step_picker.vue";
import PickerCell from "./picker_cell.vue";
import {
	RESULT_COLUMNS,
	RESULT_ROWS,
	FORMATS,
	account_level,
	disabled_level,
	removable_level,
	empty_level,
	failed_level,
	field_level,
	loading_level,
	long_level,
	source_level,
	values_level,
} from "./sample.js";

const emit = defineEmits(["title", "actions"]);
onMounted(() => {
	emit("title", "Builder primitives");
	emit("actions", []);
});

const SECTIONS = [
	["list", "The list inside a picker"],
	["picker", "The step picker"],
	["item", "The item"],
	["section", "The section"],
	["tabs", "The tabs"],
	["table", "The result table"],
	["state", "The states"],
	["currency", "The refusal of currencies"],
	["number", "The number card"],
	["chart", "The Chart tab"],
];

const filter_status = {
	icon: "lucide-list",
	label: "Status",
	value: { text: "Unpaid, Overdue", more: 0 },
	current: ["status"],
	value_now: ["Unpaid", "Overdue"],
};
const filter_customer = {
	icon: "lucide-link",
	label: "Customer",
	value: { text: "Agra Builders Pvt Ltd, Konark Cables", more: 1 },
	current: ["customer"],
	value_now: ["Agra Builders Pvt Ltd", "Konark Cables", "Sunrise Foods"],
};
const filter_date = {
	icon: "lucide-calendar",
	label: "Posting Date",
	value: { text: "This year", more: 0 },
	current: ["posting_date"],
	value_now: "This year",
};
// a period of one's own (ticket 112): Last 8 weeks, and a Link's "contains"
const filter_last = {
	icon: "lucide-calendar",
	label: "Posting Date",
	value: { text: "Last 8 weeks", more: 0 },
	current: ["posting_date"],
	value_now: { last: 8, unit: "week", to_date: false },
};
const filter_contains = {
	icon: "lucide-link",
	label: "Customer",
	value: { text: "contains Trading", more: 0 },
	current: ["customer"],
	value_now: { op: "like", value: "Trading" },
};
const filter_total = {
	icon: "lucide-hash",
	label: "Grand Total",
	value: { text: "more than 3,00,000", more: 0 },
	current: ["grand_total"],
	value_now: { op: ">", value: 300000 },
};
const group_territory = {
	icon: "lucide-link",
	label: "Territory",
	value: "",
	current: ["territory"],
};
const source_si = {
	icon: "lucide-file-text",
	label: "Sales Invoice",
	value: "1,688 rows",
	current: ["Sales Invoice"],
};

// a formula over two values, the collection rate of UR22 (choice 13, A)
const formula_values = [
	{ id: "billed", label: "Billed", format: "currency" },
	{ id: "owed", label: "Owed", format: "currency" },
];
const formula_rate = {
	kind: "formula",
	label: "Collection rate",
	tokens: [
		{ p: "(" },
		{ v: "billed" },
		{ op: "-" },
		{ v: "owed" },
		{ p: ")" },
		{ op: "/" },
		{ v: "billed" },
		{ op: "*" },
		{ n: "100" },
	],
};
const formula_sample = {
	label: "Nov 2026",
	value_of: (t) => ({ billed: 24980979.3, owed: 3120400 }[t.v]),
};
const formula_done = () => {};

// rows joined by "and" or "or" (choice 11, C): a click turns a join
const joined = [filter_customer, filter_status, filter_total];
const joins = ref(["and", "and", "or"]);
const toggle = (k) => (joins.value[k] = joins.value[k] === "or" ? "and" : "or");

const tab = ref("Data");
const tab_disabled = ref("Data");
const sort = ref({ key: "amount", direction: "desc" });
// the sorted table is sorted: the gallery does what the screen's query would
const sorted_rows = computed(() => {
	const { key, direction } = sort.value;
	const d = direction === "asc" ? 1 : -1;
	return [...RESULT_ROWS].sort((a, b) =>
		typeof a[key] === "number"
			? d * (a[key] - b[key])
			: d * String(a[key]).localeCompare(b[key])
	);
});
const retried = ref(0);
const chart_type = ref("Bar");
const option_done = () => true;
// the Chart tab's editor steps, each in the words the tab gives it
const CHART_EDITORS = [
	["text", { kind: "text", title: "Y axis title", value: "Net sales" }],
	["number", { kind: "number", title: "Y starts at", placeholder: "Follows the data" }],
	["series", { kind: "series", title: "Invoices", value: { type: "line", axis: "y2" } }],
	[
		"series-one-axis",
		{
			kind: "series",
			title: "Net Sales",
			value: { type: "bar", axis: "y" },
			axis_why_not: "One value: a second axis needs a second value",
		},
	],
	[
		"series-colour",
		{ kind: "series", title: "Billed", value: { type: "bar", axis: "y", color: "green" } },
	],
	["line", { kind: "line", title: "Target", value: { value: 25000000, label: "Target" } }],
	[
		"line-not-drawn",
		{
			kind: "line",
			title: "Half",
			value: { value: 50, label: "Half" },
			line_note:
				"To 100% each bar is a share, not an amount: the line is not drawn while the stack is to 100%.",
		},
	],
];
// amounts of two currencies, refused (currency_refusal.vue): the engine's words and ways
const REFUSED = {
	reason: "several_currencies",
	says: "Net Sales adds amounts in ₹ and $.",
	currencies: ["INR", "USD"],
	ways: [
		{
			way: "per_currency",
			label: "One number per currency",
			leads_to: "A number in ₹ and a number in $",
			changes: "Groups the numbers by currency",
		},
		{
			way: "per_company",
			label: "In each company's currency",
			leads_to: "Harbor Supply in $, Kaveri Traders in ₹",
			changes: "Groups the numbers by company",
		},
	],
};
const REFUSED_NO_WAY = {
	reason: "several_currencies",
	says: "Outstanding Amount adds amounts in more than one currency, and you may not read the field that says which.",
	ways: [],
};
const opened = ref("");
const first_pick = ref("");
const moves = ref(["Customer", "Territory", "Posting Date"]);
function move(k, d) {
	const to = k + d;
	if (to < 0 || to >= moves.value.length) return;
	const m = [...moves.value];
	[m[k], m[to]] = [m[to], m[k]];
	moves.value = m;
}
</script>

<template>
	<div class="h-full overflow-y-auto bg-surface-base" data-gallery="root">
		<div class="mx-auto flex max-w-6xl flex-col gap-10 px-6 py-6">
			<nav class="flex flex-wrap gap-x-3 gap-y-1 text-sm text-ink-gray-6">
				<a
					v-for="[id, label] in SECTIONS"
					:key="id"
					:href="`#gallery-${id}`"
					class="hover:text-ink-gray-9 hover:underline"
					>{{ label }}</a
				>
			</nav>

			<!-- the list inside a picker: opened from a section's +, as the panel opens it -->
			<section id="gallery-list" class="flex flex-col gap-4">
				<h2 class="text-lg-semibold text-ink-gray-9">The list inside a picker</h2>
				<div class="grid grid-cols-3 gap-x-6 gap-y-8">
					<figure>
						<figcaption class="mb-2 text-sm text-ink-gray-5">
							groups, a Link's own fields, two Grand Totals
						</figcaption>
						<div data-gallery="list-rest">
							<PickerCell
								title="Group By"
								empty="Not grouped: one row per invoice"
								:root="() => field_level('group')"
							/>
						</div>
					</figure>
					<figure>
						<figcaption class="mb-2 text-sm text-ink-gray-5">
							5,000 accounts in five groups
						</figcaption>
						<div data-gallery="list-many">
							<PickerCell
								title="Account"
								empty="Any account"
								add_label="Pick an account"
								:root="account_level"
							/>
						</div>
					</figure>
					<figure>
						<figcaption class="mb-2 text-sm text-ink-gray-5">
							on a value: Territory, deep in the list
						</figcaption>
						<div data-gallery="list-value">
							<PickerCell
								title="Group By"
								:item="group_territory"
								:root="() => field_level('group')"
							/>
						</div>
					</figure>
					<figure>
						<figcaption class="mb-2 text-sm text-ink-gray-5">
							labels three times the width
						</figcaption>
						<div data-gallery="list-long">
							<PickerCell
								title="Values"
								empty="Count of invoices"
								:root="long_level"
							/>
						</div>
					</figure>
					<figure>
						<figcaption class="mb-2 text-sm text-ink-gray-5">
							a row that cannot be picked
						</figcaption>
						<div data-gallery="list-disabled">
							<PickerCell
								title="Group By"
								empty="Not grouped: one row per invoice"
								:root="disabled_level"
							/>
						</div>
					</figure>
					<figure>
						<figcaption class="mb-2 text-sm text-ink-gray-5">
							rows that can go: a value's conditions
						</figcaption>
						<div data-gallery="list-removable">
							<PickerCell title="Count" :root="removable_level" />
						</div>
					</figure>
					<figure>
						<figcaption class="mb-2 text-sm text-ink-gray-5">
							nothing to pick
						</figcaption>
						<div data-gallery="list-empty">
							<PickerCell
								title="Metrics"
								empty="No metric yet"
								:root="empty_level"
							/>
						</div>
					</figure>
					<figure>
						<figcaption class="mb-2 text-sm text-ink-gray-5">loading</figcaption>
						<div data-gallery="list-loading">
							<PickerCell title="Filters" :root="loading_level" />
						</div>
					</figure>
					<figure>
						<figcaption class="mb-2 text-sm text-ink-gray-5">
							failed, with Retry
						</figcaption>
						<div data-gallery="list-failed">
							<PickerCell
								title="Filters"
								:root="() => failed_level(() => retried++)"
							/>
						</div>
					</figure>
					<figure>
						<figcaption class="mb-2 text-sm text-ink-gray-5">
							the Source: metrics, often explored, by module
						</figcaption>
						<div data-gallery="list-source">
							<PickerCell title="Source" :item="source_si" :root="source_level" />
						</div>
					</figure>
				</div>
			</section>

			<!-- the step picker -->
			<section id="gallery-picker" class="flex flex-col gap-4">
				<h2 class="text-lg-semibold text-ink-gray-9">The step picker</h2>
				<div class="grid grid-cols-3 gap-x-6 gap-y-8">
					<figure>
						<figcaption class="mb-2 text-sm text-ink-gray-5">
							+ → a field → its condition
						</figcaption>
						<div data-gallery="picker-steps">
							<PickerCell :root="() => field_level('filter')" :open_depth="1" />
						</div>
					</figure>
					<figure>
						<figcaption class="mb-2 text-sm text-ink-gray-5">
							a list of values, on a value (is / is not)
						</figcaption>
						<div data-gallery="picker-checklist">
							<PickerCell
								:item="filter_status"
								:root="() => field_level('filter')"
								:open_depth="1"
							/>
						</div>
					</figure>
					<figure>
						<figcaption class="mb-2 text-sm text-ink-gray-5">
							1,200 customers, three chosen
						</figcaption>
						<div data-gallery="picker-checklist-many">
							<PickerCell
								:item="filter_customer"
								:root="() => field_level('filter')"
								:open_depth="1"
							/>
						</div>
					</figure>
					<figure>
						<figcaption class="mb-2 text-sm text-ink-gray-5">
							a period, on This year
						</figcaption>
						<div data-gallery="picker-period">
							<PickerCell
								:item="filter_date"
								:root="() => field_level('filter')"
								:open_depth="1"
							/>
						</div>
					</figure>
					<figure>
						<figcaption class="mb-2 text-sm text-ink-gray-5">
							a period of one's own, on Last 8 weeks
						</figcaption>
						<div data-gallery="picker-period-last">
							<PickerCell
								:item="filter_last"
								:root="() => field_level('filter')"
								:open_depth="1"
							/>
						</div>
					</figure>
					<figure>
						<figcaption class="mb-2 text-sm text-ink-gray-5">
							a Link, on contains Trading
						</figcaption>
						<div data-gallery="picker-contains">
							<PickerCell
								:item="filter_contains"
								:root="() => field_level('filter')"
								:open_depth="1"
							/>
						</div>
					</figure>
					<figure>
						<figcaption class="mb-2 text-sm text-ink-gray-5">
							a number: an operator in words
						</figcaption>
						<div data-gallery="picker-number">
							<PickerCell
								:item="filter_total"
								:root="() => field_level('filter')"
								:open_depth="1"
							/>
						</div>
					</figure>
					<figure>
						<figcaption class="mb-2 text-sm text-ink-gray-5">
							a menu of values: Sum of… → a field; an editor step
						</figcaption>
						<div data-gallery="picker-values">
							<PickerCell
								title="Values"
								empty="Count of invoices"
								:root="values_level"
							/>
						</div>
					</figure>
					<figure>
						<figcaption class="mb-2 text-sm text-ink-gray-5">
							the + cannot add now: says why
						</figcaption>
						<div data-gallery="picker-disabled">
							<PickerCell
								title="Group By"
								empty="Not grouped: one row per invoice"
								add_disabled="A chart has at most two groupings."
								:root="() => field_level('group')"
							/>
						</div>
					</figure>
					<figure v-for="(n, k) in [formula_rate, null]" :key="k">
						<figcaption class="mb-2 text-sm text-ink-gray-5">
							{{ n ? "a formula, opened on it" : "a new formula" }}
						</figcaption>
						<div
							:data-gallery="n ? 'formula-open' : 'formula-new'"
							class="flex w-80 rounded-6 bg-surface-modal shadow-xl ring-1 ring-black/5"
						>
							<FormulaEditor
								:number="n"
								:values="formula_values"
								:part_label="(p) => p?.label || ''"
								:pick_part="async () => null"
								:sample="formula_sample"
								:done="formula_done"
							/>
						</div>
					</figure>
					<figure>
						<figcaption class="mb-2 text-sm text-ink-gray-5">
							inline: Explore's first landing
						</figcaption>
						<div
							data-gallery="picker-inline"
							class="w-[22rem] rounded-4 border border-outline-gray-2"
						>
							<StepPicker
								:root="source_level()"
								inline
								:hints="false"
								@pick="first_pick = $event.item.label"
							/>
						</div>
						<p class="mt-1 text-sm text-ink-gray-5">
							Picked: {{ first_pick || "nothing" }}
						</p>
					</figure>
				</div>
			</section>

			<!-- the item -->
			<section id="gallery-item" class="flex flex-col gap-4">
				<h2 class="text-lg-semibold text-ink-gray-9">The item</h2>
				<div class="grid grid-cols-3 gap-x-6 gap-y-6">
					<figure
						v-for="[id, caption, props] in [
							[
								'item-rest',
								'a filter at rest',
								{
									icon: 'lucide-list',
									label: 'Status',
									value: { text: 'Unpaid, Overdue', more: 0 },
								},
							],
							[
								'item-one',
								'one value',
								{
									icon: 'lucide-link',
									label: 'Territory',
									value: { text: 'South India', more: 0 },
								},
							],
							[
								'item-many',
								'more than two: two and +N',
								{
									icon: 'lucide-link',
									label: 'Customer',
									value: {
										text: 'Agra Builders Pvt Ltd, Konark Cables',
										more: 4,
									},
								},
							],
							[
								'item-long',
								'a label three times the width',
								{
									icon: 'lucide-hash',
									label: 'Outstanding amount in the company\'s currency after every advance and credit note',
									value: { text: 'more than 3,00,000', more: 0 },
								},
							],
							[
								'item-hint',
								'a hint the label gives way to',
								{
									icon: 'lucide-sigma',
									label: 'Sum of Grand Total',
									value: { text: 'company currency', more: 0 },
								},
							],
							[
								'item-both-long',
								'both long: the name to its first word, then the value cut',
								{
									icon: 'lucide-calendar',
									label: 'Posting Date of the Sales Invoice',
									value: { text: '01-01-2025 to 31-10-2026', more: 0 },
								},
							],
							[
								'item-empty',
								'nothing chosen yet',
								{
									icon: 'lucide-file-text',
									label: '',
									placeholder: 'Pick a source',
									value: '',
									removable: false,
								},
							],
							[
								'item-group',
								'a group by its grain',
								{
									icon: 'lucide-calendar',
									label: 'Posting Date',
									value: { text: 'Month', more: 0 },
								},
							],
							[
								'item-broken',
								'cannot be read as it stands (I3)',
								{
									icon: 'lucide-link',
									label: 'Sales Partner',
									broken: 'left the source',
								},
							],
							[
								'item-readonly',
								'read-only (I4)',
								{
									icon: 'lucide-list',
									label: 'Status',
									value: { text: 'not Cancelled', more: 0 },
									readonly: true,
								},
							],
							[
								'item-active',
								'its picker open',
								{
									icon: 'lucide-list',
									label: 'Status',
									value: { text: 'Unpaid', more: 0 },
									active: true,
								},
							],
						]"
						:key="id"
					>
						<figcaption class="mb-2 text-sm text-ink-gray-5">{{ caption }}</figcaption>
						<div :data-gallery="id" class="w-[272px]">
							<Item v-bind="props" @open="opened = id" />
						</div>
					</figure>
					<figure>
						<figcaption class="mb-2 text-sm text-ink-gray-5">
							open, remove, Alt+↑/↓ by keys
						</figcaption>
						<div data-gallery="item-keys" class="w-[272px]">
							<Section
								title="Group By"
								:count="moves.length"
								empty="Not grouped: one row per invoice"
								@add="() => {}"
							>
								<Item
									v-for="(m, k) in moves"
									:key="m"
									:icon="
										m === 'Posting Date' ? 'lucide-calendar' : 'lucide-link'
									"
									:label="m"
									@open="opened = m"
									@remove="moves = moves.filter((x) => x !== m)"
									@move="(d) => move(k, d)"
								/>
							</Section>
						</div>
						<p class="mt-1 text-sm text-ink-gray-5">
							Opened: {{ opened || "nothing" }}
						</p>
					</figure>
				</div>
			</section>

			<!-- the section -->
			<section id="gallery-section" class="flex flex-col gap-4">
				<h2 class="text-lg-semibold text-ink-gray-9">The section</h2>
				<div class="grid grid-cols-3 gap-x-6 gap-y-6">
					<div data-gallery="section-empty" class="w-[272px]">
						<Section
							title="Filters"
							empty="All invoices"
							:divider="false"
							@add="() => {}"
						/>
					</div>
					<div data-gallery="section-one" class="w-[272px]">
						<Section title="Filters" :count="1" :divider="false" @add="() => {}">
							<Item v-bind="filter_status" />
						</Section>
					</div>
					<div data-gallery="section-many" class="w-[272px]">
						<Section title="Filters" :count="4" :divider="false" @add="() => {}">
							<Item v-bind="filter_status" />
							<Item v-bind="filter_customer" />
							<Item v-bind="filter_date" />
							<Item v-bind="filter_total" />
						</Section>
					</div>
					<div data-gallery="section-joined" class="w-[272px]">
						<Section title="Filters" :count="3" :divider="false" @add="() => {}">
							<JoinedRows :rows="joined" :joins="joins" @toggle="toggle">
								<template #row="{ row }"><Item v-bind="row" /></template>
							</JoinedRows>
						</Section>
					</div>
					<div data-gallery="section-joined-readonly" class="w-[272px]">
						<Section title="Filters" :count="3" readonly :divider="false">
							<JoinedRows :rows="joined" :joins="['and', 'or', 'or']" readonly>
								<template #row="{ row }"><Item v-bind="row" readonly /></template>
							</JoinedRows>
						</Section>
					</div>
					<div data-gallery="section-disabled" class="w-[272px]">
						<Section
							title="Group By"
							:count="2"
							add_disabled="A chart has at most two groupings."
							:divider="false"
						>
							<Item
								icon="lucide-calendar"
								label="Posting Date"
								:value="{ text: 'Month', more: 0 }"
							/>
							<Item icon="lucide-link" label="Territory" />
						</Section>
					</div>
					<div data-gallery="section-readonly" class="w-[272px]">
						<Section
							title="Filters"
							:count="2"
							readonly
							readonly_note="You can read this metric; Kaveri Traders' Accounts Manager can change it."
							:divider="false"
						>
							<Item v-bind="filter_status" readonly />
							<Item v-bind="filter_date" readonly />
						</Section>
					</div>
				</div>
			</section>

			<!-- the tabs -->
			<section id="gallery-tabs" class="flex flex-col gap-4">
				<h2 class="text-lg-semibold text-ink-gray-9">The tabs</h2>
				<div class="flex gap-6">
					<div
						data-gallery="tabs-rest"
						class="flex h-[30rem] rounded-4 border border-outline-gray-2"
					>
						<PanelTabs v-model="tab">
							<template #Data>
								<PickerCell
									title="Source"
									:item="source_si"
									:root="source_level"
									divider
								/>
								<PickerCell
									title="Filters"
									:item="filter_status"
									:root="() => field_level('filter')"
									:open_depth="1"
									divider
								/>
								<PickerCell
									title="Group By"
									empty="Not grouped: one row per invoice"
									:root="() => field_level('group')"
									divider
								/>
								<PickerCell
									title="Values"
									empty="Count of invoices"
									:root="values_level"
								/>
							</template>
							<template #Chart>
								<Section title="Type" :can_add="false" :count="1" :divider="false">
									<Item
										icon="lucide-chart-column"
										label="Bar"
										:removable="false"
									/>
								</Section>
							</template>
						</PanelTabs>
					</div>
					<div
						data-gallery="tabs-disabled"
						class="flex h-[30rem] rounded-4 border border-outline-gray-2"
					>
						<PanelTabs
							v-model="tab_disabled"
							:disabled="{ Chart: 'Pick a source first' }"
						>
							<template #Data>
								<PickerCell
									title="Source"
									:root="source_level"
									empty="Pick what to explore"
								/>
								<p class="text-sm text-ink-gray-5">
									Filters, groups and values come once there is a source.
								</p>
							</template>
						</PanelTabs>
					</div>
				</div>
			</section>

			<!-- the result table -->
			<section id="gallery-table" class="flex flex-col gap-4">
				<h2 class="text-lg-semibold text-ink-gray-9">The result table</h2>
				<div class="flex flex-col gap-6">
					<div data-gallery="table-rest" class="rounded border border-outline-gray-1">
						<ResultList
							:columns="RESULT_COLUMNS"
							:rows="RESULT_ROWS"
							locale="en-IN"
							:formats="FORMATS"
						/>
					</div>
					<div data-gallery="table-sorted" class="rounded border border-outline-gray-1">
						<ResultList
							:columns="RESULT_COLUMNS"
							:rows="sorted_rows"
							locale="en-IN"
							:formats="FORMATS"
							sortable
							:sort="sort"
							open_rows
							@sort="sort = $event"
						/>
					</div>
					<div class="grid grid-cols-2 gap-6">
						<div
							data-gallery="table-empty"
							class="rounded border border-outline-gray-1"
						>
							<ResultList
								:columns="RESULT_COLUMNS"
								state="empty"
								message="No invoices are Overdue this month"
								detail="Status is Overdue and Posting Date is This month."
								:actions="[{ key: 'filter', label: 'Change Status' }]"
							/>
						</div>
						<div
							data-gallery="table-loading"
							class="rounded border border-outline-gray-1"
						>
							<ResultList :columns="RESULT_COLUMNS" state="loading" />
						</div>
						<div
							data-gallery="table-failed"
							class="rounded border border-outline-gray-1"
						>
							<ResultList
								:columns="RESULT_COLUMNS"
								state="failed"
								message="Could not load the invoices"
								detail="The site did not answer in time."
							/>
						</div>
						<div
							data-gallery="table-refused"
							class="rounded border border-outline-gray-1"
						>
							<ResultList
								:columns="RESULT_COLUMNS"
								state="refused"
								message="You cannot read Sales Invoice"
								detail="Ask your System Manager for access, or explore another source."
								:actions="[{ key: 'source', label: 'Pick another source' }]"
							/>
						</div>
					</div>
					<div
						data-gallery="table-narrow"
						class="w-[26rem] rounded border border-outline-gray-1"
					>
						<ResultList
							:columns="RESULT_COLUMNS"
							:rows="RESULT_ROWS"
							locale="en-IN"
							:formats="FORMATS"
						/>
					</div>
				</div>
			</section>

			<!-- the states -->
			<section id="gallery-state" class="flex flex-col gap-4">
				<h2 class="text-lg-semibold text-ink-gray-9">The states</h2>
				<div class="grid grid-cols-2 gap-6">
					<div
						data-gallery="state-first-page"
						class="h-[26rem] rounded-4 border border-outline-gray-1"
					>
						<ResultState
							kind="first"
							message="What do you want to explore?"
							detail="Pick a DocType or a saved metric. Its rows show here, and you can filter, group and chart them."
						>
							<div class="rounded-4 border border-outline-gray-2">
								<StepPicker
									:root="source_level()"
									inline
									:hints="false"
									:max_height="180"
								/>
							</div>
						</ResultState>
					</div>
					<div class="grid grid-rows-2 gap-6">
						<div
							data-gallery="state-empty-page"
							class="rounded-4 border border-outline-gray-1"
						>
							<ResultState
								kind="empty"
								message="No invoices are Overdue this month"
								detail="Status is Overdue and Posting Date is This month."
								:actions="[{ key: 'filter', label: 'Change Status' }]"
							/>
						</div>
						<div data-gallery="state-empty-card" class="h-56">
							<ResultState
								kind="empty"
								shape="card"
								title="Overdue invoices by month"
								subtitle="This month · Status is Overdue"
								message="No invoices are Overdue this month"
								:actions="[{ key: 'filter', label: 'Change Status' }]"
							/>
						</div>
					</div>
					<div
						data-gallery="state-loading-page"
						class="h-56 rounded-4 border border-outline-gray-1"
					>
						<ResultState kind="loading" />
					</div>
					<div data-gallery="state-loading-card" class="h-56">
						<ResultState
							kind="loading"
							shape="card"
							title="Net sales by month"
							subtitle="Last 12 months"
						/>
					</div>
					<div
						data-gallery="state-failed-page"
						class="h-56 rounded-4 border border-outline-gray-1"
					>
						<ResultState
							kind="failed"
							message="Could not load the invoices"
							detail="The site did not answer in time. Your filters are kept."
						/>
					</div>
					<div data-gallery="state-failed-card" class="h-56">
						<ResultState
							kind="failed"
							shape="card"
							title="Net sales by month"
							subtitle="Last 12 months"
							message="Could not load this chart"
							detail="The site did not answer in time."
						/>
					</div>
					<div
						data-gallery="state-refused-page"
						class="h-56 rounded-4 border border-outline-gray-1"
					>
						<ResultState
							kind="refused"
							message="You cannot read Sales Invoice"
							detail="Ask your System Manager for access, or explore another source."
							:actions="[
								{ key: 'home', label: 'Home' },
								{ key: 'source', label: 'Pick another source', variant: 'solid' },
							]"
						/>
					</div>
					<div data-gallery="state-refused-card" class="h-56">
						<ResultState
							kind="refused"
							shape="card"
							title="Purchase orders by month"
							subtitle="Last 12 months"
							message="You cannot read Purchase Order"
							detail="The rest of this dashboard is yours to read."
							:actions="[]"
						/>
					</div>
				</div>
			</section>

			<!-- amounts of several currencies, refused -->
			<section id="gallery-currency" class="flex flex-col gap-4">
				<h2 class="text-lg-semibold text-ink-gray-9">The refusal of currencies</h2>
				<div class="grid gap-4 sm:grid-cols-2">
					<div
						data-gallery="currency-refusal-page"
						class="min-h-72 rounded-4 border border-outline-gray-1"
					>
						<CurrencyRefusal :refused="REFUSED" />
					</div>
					<div
						data-gallery="currency-refusal-no-way"
						class="min-h-72 rounded-4 border border-outline-gray-1"
					>
						<CurrencyRefusal :refused="REFUSED_NO_WAY" />
					</div>
					<div data-gallery="currency-refusal-card">
						<NumberCard title="Net Sales" :figures="[]">
							<template #body>
								<CurrencyRefusal :refused="REFUSED" shape="card" taking="" />
							</template>
						</NumberCard>
					</div>
					<div class="flex flex-col gap-4">
						<div
							data-gallery="currency-taken-reader"
							class="rounded-4 border border-outline-gray-1 p-3"
						>
							<CurrencyRefusal
								:refused="REFUSED"
								taken="per_company"
								taken_detail="For this visit"
							/>
						</div>
						<div
							data-gallery="currency-taken-kept"
							class="rounded-4 border border-outline-gray-1 p-3"
						>
							<CurrencyRefusal
								:refused="REFUSED"
								taken="per_company"
								taken_detail="Kept for you on this metric"
								back_label="Change"
							/>
						</div>
						<div
							data-gallery="currency-taken-editor"
							class="rounded-4 border border-outline-gray-1 p-3"
						>
							<CurrencyRefusal
								:refused="REFUSED"
								taken="per_currency"
								can_keep
								keep_detail="Changes Net Sales on 2 dashboards"
							/>
						</div>
					</div>
				</div>
			</section>

			<!-- the number card -->
			<section id="gallery-number" class="flex flex-col gap-4">
				<h2 class="text-lg-semibold text-ink-gray-9">The number card</h2>
				<div class="grid grid-cols-3 gap-4">
					<div data-gallery="number-one">
						<NumberCard
							title="Net sales"
							subtitle="This year"
							:figures="[{ value: 2924214.6, currency: 'INR' }]"
							locale="en-IN"
							:formats="FORMATS"
						/>
					</div>
					<div data-gallery="number-two">
						<NumberCard
							title="Outstanding payables"
							subtitle="Any time · both companies"
							:figures="[
								{ value: 13693670, currency: 'INR' },
								{ value: 88015761.94, currency: 'USD' },
							]"
							locale="en-IN"
							:formats="FORMATS"
						/>
					</div>
					<div data-gallery="number-twelve">
						<NumberCard
							title="A number with twelve digits"
							subtitle="Any time"
							:figures="[{ value: 999999999999.99, currency: 'INR' }]"
							locale="en-IN"
							:formats="FORMATS"
						/>
					</div>
					<!-- a figure keeps its size while it fits; a size down, then shortened, only when not -->
					<div data-gallery="number-quarter" class="w-[17rem]">
						<NumberCard
							title="Sum of Grand Total (Company Currency)"
							subtitle="Any time"
							:figures="[{ value: 366818737.4, currency: 'INR' }]"
							locale="en-IN"
							:formats="FORMATS"
						/>
					</div>
					<div data-gallery="number-narrow" class="w-40">
						<NumberCard
							title="Sum of Grand Total"
							subtitle="Any time"
							:figures="[{ value: 366818737.4, currency: 'INR' }]"
							locale="en-IN"
							:formats="FORMATS"
						/>
					</div>
					<div data-gallery="number-long">
						<NumberCard
							title="Outstanding amount in the company's currency after every advance and credit note is allocated"
							subtitle="This year"
							:figures="[{ value: 42 }]"
						/>
					</div>
					<div data-gallery="number-null">
						<NumberCard
							title="No value"
							subtitle="This month"
							:figures="[{ value: null }]"
						/>
					</div>
					<!-- several values: figures side by side, each named; one with nothing is a dash -->
					<div data-gallery="number-several">
						<NumberCard
							title="Highest and lowest invoice"
							subtitle="This year"
							:figures="[
								{
									value: 1039904,
									currency: 'INR',
									label: 'Maximum of Grand Total',
								},
								{ value: 77432, currency: 'INR', label: 'Minimum of Grand Total' },
								{ value: null, type: 'number', label: 'Average of Discount' },
							]"
							locale="en-IN"
							:formats="FORMATS"
						/>
					</div>
					<!-- a change from nothing is said in the value's unit, never a percent -->
					<div data-gallery="number-from-zero">
						<NumberCard
							title="Net sales"
							subtitle="Nov 2026"
							:figures="[{ value: 245000, currency: 'INR' }]"
							:delta="{
								value: 245000,
								unit: '',
								tone: 'good',
								caption: 'vs Oct 2026',
								figure: { currency: 'INR', type: 'currency' },
							}"
							locale="en-IN"
							:formats="FORMATS"
						/>
					</div>
					<div data-gallery="number-loading">
						<NumberCard title="Loading" subtitle="This year" loading />
					</div>
					<div data-gallery="number-failed">
						<NumberCard
							title="Failed"
							subtitle="This year"
							error="Grand Total is no longer a field of Sales Invoice."
							:retry="false"
							:formats="FORMATS"
						/>
					</div>
					<div data-gallery="number-refused">
						<NumberCard
							title="Purchases"
							subtitle="This year"
							refused="You cannot read Purchase Invoice"
						/>
					</div>
					<div data-gallery="number-retry">
						<NumberCard
							title="Net sales"
							subtitle="This year"
							error="The site did not answer in time."
							@retry="retried++"
						/>
					</div>
				</div>
			</section>

			<!-- the Chart tab's own parts: the type row, and an option's editor step -->
			<section id="gallery-chart" class="flex flex-col gap-4">
				<h2 class="text-lg-semibold text-ink-gray-9">The Chart tab</h2>
				<div class="grid grid-cols-3 gap-4">
					<figure>
						<figcaption class="mb-2 text-sm text-ink-gray-5">
							types: every one drawn
						</figcaption>
						<div data-gallery="chart-types" class="w-[272px]">
							<ChartTypes :value="chart_type" @pick="chart_type = $event" />
						</div>
					</figure>
					<figure>
						<figcaption class="mb-2 text-sm text-ink-gray-5">
							types: a single number (hover a disabled one)
						</figcaption>
						<div data-gallery="chart-types-few" class="w-[272px]">
							<ChartTypes
								value="Number"
								:types="['Number', 'Table']"
								why_not="A single number draws as a Number or a Table"
							/>
						</div>
					</figure>
					<div />
					<figure v-for="[key, cell] in CHART_EDITORS" :key="key">
						<figcaption class="mb-2 text-sm text-ink-gray-5">
							editor: {{ key }}
						</figcaption>
						<div
							:data-gallery="`chart-option-${key}`"
							class="flex w-80 rounded-6 bg-surface-modal shadow-xl ring-1 ring-black/5"
						>
							<ChartOptionEditor v-bind="cell" :done="option_done" />
						</div>
					</figure>
				</div>
			</section>
		</div>
	</div>
</template>
