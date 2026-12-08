<script setup>
// Choice 40 (ticket 229): a builder section with nothing in it (Columns, Filters, Group By,
// Values, Order). Today each says a grey sentence ("No columns of this chart's own: Group By and
// Values pick what shows"). A new chart on a source, every section empty; + adds a sample item,
// × takes it away.
//   A  a dash under the heading, muted, as any absent value
//   B  nothing: the heading and its + only; the section is one line
//   C  a quiet row that is itself the way to add ("+ Filter"), in place of the heading's +
import { computed, reactive, ref, watch } from "vue";
import { Button, TabButtons } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import Item from "../../builder_shell/item.vue";
import Section from "../../builder_shell/section.vue";
import Builder8 from "./builder8.vue";
import Table8 from "./table8.vue";
import { GROUPED, GROUPED_TABS } from "./sample8.js";

const props = defineProps({ idea: { type: String, required: true } });

const site = ref("desk");
const G = computed(() => GROUPED[site.value]);
// a section's name, the word on C's row, and the item + adds in each example
const SECTIONS = [
	{
		key: "Columns",
		add: __("Column"),
		item: { desk: ["Subject", "lucide-type"], shop: ["Customer", "lucide-type"] },
	},
	{
		key: "Filters",
		add: __("Filter"),
		item: {
			desk: ["Status", "lucide-circle-dot", "Open"],
			shop: ["Status", "lucide-circle-dot", "Paid"],
		},
	},
	{
		key: "Group By",
		add: __("Group"),
		item: { desk: ["Team", "lucide-type"], shop: ["Region", "lucide-type"] },
	},
	{
		key: "Values",
		add: __("Value"),
		item: { desk: ["Count", "lucide-sigma"], shop: ["Sum of Revenue", "lucide-sigma"] },
	},
	{
		key: "Order",
		add: __("Order"),
		item: {
			desk: ["Count", "lucide-arrow-down-wide-narrow", "High to low"],
			shop: ["Revenue", "lucide-arrow-down-wide-narrow", "High to low"],
		},
	},
];
const has = reactive({});
const start = () => SECTIONS.forEach((s) => (has[s.key] = false));
start();
watch(site, start);
const item = (s) => s.item[site.value];
// a new chart shows the source's own rows; the sample filter (Status) keeps its rows
const RAW = {
	desk: {
		columns: [
			{ key: "id", label: "Ticket", kind: "text" },
			{ key: "subject", label: "Subject", kind: "text" },
			{ key: "status", label: "Status", kind: "text" },
			{ key: "team", label: "Team", kind: "text" },
		],
		keep: "Open",
		rows: [
			["#4120", "Invoice shows the wrong tax", "Open", "Billing"],
			["#4119", "Cannot add a second user", "Closed", "Onboarding"],
			["#4118", "Export to CSV is empty", "Open", "Product"],
			["#4117", "Card was charged twice", "Closed", "Billing"],
			["#4116", "Reset link expired", "Closed", "Onboarding"],
			["#4115", "Report loads slowly", "Open", "Product"],
			["#4114", "Change plan to yearly", "Closed", "Billing"],
			["#4113", "Import stops at row 500", "Open", "Product"],
			["#4112", "Wrong time zone on emails", "Closed", "Product"],
			["#4111", "Add a team member", "Open", "Onboarding"],
		].map(([id, subject, status, team]) => ({ id, subject, status, team })),
	},
	shop: {
		columns: [
			{ key: "id", label: "Invoice", kind: "text" },
			{ key: "customer", label: "Customer", kind: "text" },
			{ key: "status", label: "Status", kind: "text" },
			{ key: "amount", label: "Amount", kind: "number", money: "₹" },
		],
		keep: "Paid",
		rows: [
			["SINV-0931", "Asha Textiles", "Paid", 48200],
			["SINV-0930", "Bluebell Foods", "Unpaid", 12900],
			["SINV-0929", "Coastline Traders", "Paid", 36100],
			["SINV-0928", "Deccan Hardware", "Overdue", 8800],
			["SINV-0927", "Evergreen Stores", "Paid", 25400],
			["SINV-0926", "Fernhill Cafe", "Unpaid", 4300],
			["SINV-0925", "Granite & Co", "Paid", 17600],
			["SINV-0924", "Harbor Mills", "Paid", 15500],
			["SINV-0923", "Indigo Prints", "Overdue", 12100],
			["SINV-0922", "Juniper Labs", "Paid", 9800],
		].map(([id, customer, status, amount]) => ({ id, customer, status, amount })),
	},
};
const R = computed(() => RAW[site.value]);
const raw_rows = computed(() =>
	has.Filters ? R.value.rows.filter((r) => r.status === R.value.keep) : R.value.rows
);
</script>

<template>
	<div class="flex flex-col gap-2">
		<div class="flex flex-wrap items-center gap-x-4 gap-y-2">
			<div class="flex items-center gap-2">
				<span class="text-sm text-ink-gray-5">{{ __("Example") }}</span>
				<TabButtons v-model="site" :options="GROUPED_TABS" data-cases />
			</div>
			<Button
				variant="ghost"
				icon-left="lucide-rotate-ccw"
				:label="__('Start again')"
				data-reset
				@click="start"
			/>
		</div>
		<Builder8 :title="__('New chart')" :height="660">
			<template #result>
				<Table8 :columns="R.columns" :rows="raw_rows" />
			</template>
			<Section :title="__('Source')" :can_add="false" :count="1">
				<Item :icon="G.source[1]" :label="G.source[0]" :removable="false" />
			</Section>
			<template v-for="(s, k) in SECTIONS" :key="s.key">
				<!-- A and B: the section as it is, with a dash or nothing -->
				<Section
					v-if="idea !== 'C'"
					:title="__(s.key)"
					:count="has[s.key] ? 1 : 0"
					:empty="idea === 'A' ? '—' : ''"
					:divider="k < SECTIONS.length - 1"
					@add="has[s.key] = true"
				>
					<Item
						:icon="item(s)[1]"
						:label="item(s)[0]"
						:value="item(s)[2] || ''"
						@remove="has[s.key] = false"
					/>
				</Section>
				<!-- C: an empty section is its heading and a quiet row that adds -->
				<Section
					v-else
					:title="__(s.key)"
					:can_add="has[s.key]"
					:count="1"
					:divider="k < SECTIONS.length - 1"
					@add="() => {}"
				>
					<Item
						v-if="has[s.key]"
						:icon="item(s)[1]"
						:label="item(s)[0]"
						:value="item(s)[2] || ''"
						@remove="has[s.key] = false"
					/>
					<button
						v-else
						type="button"
						class="flex h-7 items-center gap-2 rounded-4 px-2 text-left text-base text-ink-gray-5 hover:bg-surface-gray-2 hover:text-ink-gray-7"
						:data-add-row="s.key"
						@click="has[s.key] = true"
					>
						<span class="lucide-plus size-4" aria-hidden="true" />{{ s.add }}
					</button>
				</Section>
			</template>
		</Builder8>
	</div>
</template>
