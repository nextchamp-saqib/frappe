<script setup>
// Choice 6: numbers of several DocTypes on one chart (SQ02). The same chart; the panel differs.
// A: each value names its source. B: sources in layers. C: through saved metrics.
import { BarChart, ChartCard } from "frappe-ui/charts";
import { translate as __ } from "@framework/ui/utils";

import { THREE_SOURCES } from "../sample.js";
import Frame from "../kit/frame.vue";
import ItemRow from "../kit/item_row.vue";
import Section from "../kit/section.vue";

const props = defineProps({ idea: { type: String, required: true } });

// the legend uses the names the panel uses: the metrics' in C, the DocTypes' otherwise
const SERIES =
	props.idea === "C"
		? {
				quotations: { label: __("Quotations Sent") },
				orders: { label: __("Orders Booked") },
				invoices: { label: __("Invoices") },
		  }
		: {
				quotations: { label: __("Quotations") },
				orders: { label: __("Sales Orders") },
				invoices: { label: __("Sales Invoices") },
		  };
const LAYERS = [
	{ name: "Quotation", date: "Transaction Date" },
	{ name: "Sales Order", date: "Transaction Date" },
	{ name: "Sales Invoice", date: "Posting Date" },
];
</script>

<template>
	<Frame :height="600" :result_width="420">
		<template #result>
			<div class="h-full p-3">
				<ChartCard class="h-full analytics-mock-chart">
					<BarChart
						class="h-full"
						:title="__('Quotations, orders and invoices')"
						:subtitle="__('Submitted, each month of the last 12')"
						:data="THREE_SOURCES"
						x="month"
						:y="['quotations', 'orders', 'invoices']"
						:series-config="SERIES"
					/>
				</ChartCard>
			</div>
		</template>

		<!-- A -->
		<template v-if="idea === 'A'">
			<Section :title="__('Source')" add="none">
				<ItemRow
					icon="lucide-files"
					:label="__('Each value\'s own')"
					:value="__('3 DocTypes')"
					:removable="false"
				/>
			</Section>
			<Section :title="__('Filters')">
				<ItemRow
					icon="lucide-calendar"
					:label="__('Date')"
					:value="__('Last 12 months')"
				/>
				<ItemRow
					icon="lucide-square-check"
					:label="__('Submitted')"
					:value="__('all three')"
				/>
			</Section>
			<Section :title="__('Group By')">
				<ItemRow icon="lucide-calendar" :label="__('Date')" :value="__('Month')" />
				<p class="text-sm text-ink-gray-5">
					{{ __("Each value by its own date field.") }}
				</p>
			</Section>
			<Section :title="__('Values')">
				<ItemRow
					icon="lucide-sigma"
					:label="__('Quotations')"
					:value="__('count, by Transaction Date')"
				/>
				<ItemRow
					icon="lucide-sigma"
					:label="__('Sales Orders')"
					:value="__('count, by Transaction Date')"
				/>
				<ItemRow
					icon="lucide-sigma"
					:label="__('Sales Invoices')"
					:value="__('count, by Posting Date')"
				/>
			</Section>
		</template>

		<!-- B -->
		<template v-else-if="idea === 'B'">
			<Section :title="__('Sources')">
				<div
					v-for="l in LAYERS"
					:key="l.name"
					class="flex flex-col gap-1.5 rounded-4 border border-outline-gray-2 p-2"
				>
					<ItemRow icon="lucide-file-text" :label="l.name" :value="__('Count')" />
					<ItemRow
						icon="lucide-calendar"
						:label="l.date"
						:value="__('Last 12 months')"
						:removable="false"
					/>
					<ItemRow
						icon="lucide-square-check"
						:label="__('Submitted')"
						:value="__('Yes')"
					/>
				</div>
			</Section>
			<Section :title="__('Group By')">
				<ItemRow icon="lucide-calendar" :label="__('Date')" :value="__('Month')" />
			</Section>
		</template>

		<!-- C -->
		<template v-else>
			<Section :title="__('Source')" add="none">
				<ItemRow
					icon="lucide-gauge"
					:label="__('Saved metrics')"
					:value="__('3')"
					:removable="false"
				/>
			</Section>
			<Section :title="__('Filters')">
				<ItemRow
					icon="lucide-calendar"
					:label="__('Date')"
					:value="__('Last 12 months')"
				/>
			</Section>
			<Section :title="__('Group By')">
				<ItemRow icon="lucide-calendar" :label="__('Date')" :value="__('Month')" />
			</Section>
			<Section :title="__('Values')">
				<ItemRow
					icon="lucide-badge-check"
					:label="__('Quotations Sent')"
					:value="__('Quotation')"
				/>
				<ItemRow
					icon="lucide-badge-check"
					:label="__('Orders Booked')"
					:value="__('Sales Order')"
				/>
				<ItemRow
					icon="lucide-badge-check"
					:label="__('Invoices')"
					:value="__('Sales Invoice')"
				/>
				<p class="text-sm text-ink-gray-5">
					{{
						__(
							"Each metric counts by its own date and keeps its own filters; open one to read them."
						)
					}}
				</p>
			</Section>
		</template>
	</Frame>
</template>
