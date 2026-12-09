<script setup>
// Choice 50 (ticket 238, left by its part 1): a value of another Dataset in Explore. Today Values'
// "A metric…" lists the saved Metrics of other sources: Net Sales of the ERP sits beside a count
// of support tickets only once someone saved it as a Metric.
//   A  "A metric…" only (today): save the other value as a Metric first
//   B  Values' list ends "Of another Dataset…": a Dataset, then Count or Sum of one of its columns
//   C  a second source in Source: "+" adds a Dataset; each value says which source it reads
// In each, the groups both reach are the Group By's; a group one side has no rows for is a dash.
import { ref } from "vue";
import { translate as __ } from "@framework/ui/utils";

import Page6 from "../round6/page6.vue";
import ResultTable from "../kit/result_table.vue";
import { BOTH } from "./sample9.js";

const props = defineProps({ idea: { type: String, required: true } });

const added = ref(false);
const level = ref(0);
const money = (v) => (v == null ? "—" : "₹ " + Number(v).toLocaleString("en-IN"));
const COLUMNS = [
	{ key: "group", label: __("Customer Group"), fmt: (v) => v ?? __("Not Set") },
	{
		key: "tickets",
		label: __("Tickets"),
		align: "right",
		fmt: (v) => v.toLocaleString("en-IN"),
	},
	{ key: "sales", label: __("Net Sales"), align: "right", fmt: money },
];
const LISTS = {
	A: [
		[
			[__("Count of tickets"), "lucide-hash"],
			[__("Sum of …"), "lucide-sigma"],
			[__("A metric…"), "lucide-circle-check"],
			[__("A formula…"), "lucide-square-function"],
		],
		[
			[__("Net Sales"), "lucide-circle-check", "Sales Invoice (ERP)"],
			[__("Paid Amount"), "lucide-circle-check", "Payment Entry (ERP)"],
		],
	],
	B: [
		[
			[__("Count of tickets"), "lucide-hash"],
			[__("Sum of …"), "lucide-sigma"],
			[__("A metric…"), "lucide-circle-check"],
			[__("Of another Dataset…"), "lucide-database"],
			[__("A formula…"), "lucide-square-function"],
		],
		[
			["Sales Invoice (ERP)", "lucide-database"],
			["Sales Order (ERP)", "lucide-database"],
			["Payment Entry (ERP)", "lucide-database"],
		],
		[
			[__("Count of invoices"), "lucide-hash"],
			[__("Sum of Net Total"), "lucide-sigma"],
			[__("Sum of Grand Total"), "lucide-sigma"],
		],
	],
};
function pick(i) {
	const list = LISTS[props.idea];
	if (
		level.value < list.length - 1 &&
		(props.idea === "A" ? i === 2 : level.value > 0 || i === 3)
	)
		level.value++;
	else if (level.value === list.length - 1) {
		added.value = true;
		level.value = -1;
	}
}
</script>

<template>
	<Page6 :title="__('Explore')" nav="Explore" sources_item :height="520">
		<div class="flex min-w-0 flex-1">
			<div class="flex min-w-0 flex-1 flex-col p-4">
				<ResultTable :columns="added ? COLUMNS : COLUMNS.slice(0, 2)" :rows="BOTH" />
			</div>
			<aside
				class="relative flex w-80 shrink-0 flex-col gap-3 border-l border-outline-gray-1 p-3 text-base"
			>
				<section class="flex flex-col gap-1.5">
					<div class="flex items-center">
						<span class="flex-1 text-sm font-semibold text-ink-gray-8">{{
							__("Source")
						}}</span>
						<button
							v-if="idea === 'C'"
							type="button"
							class="grid size-6 place-items-center rounded-3 hover:bg-surface-gray-3"
							:aria-label="__('Add a source')"
							@click="added = true"
						>
							<span class="lucide-plus size-4 text-ink-gray-7" />
						</button>
					</div>
					<span
						class="flex h-7 items-center gap-2 rounded-4 bg-surface-gray-2 px-2 text-ink-gray-8"
					>
						<span class="lucide-database size-4 text-ink-gray-5" />HD Ticket (Support)
					</span>
					<span
						v-if="idea === 'C' && added"
						class="flex h-7 items-center gap-2 rounded-4 bg-surface-gray-2 px-2 text-ink-gray-8"
					>
						<span class="lucide-database size-4 text-ink-gray-5" />Sales Invoice (ERP)
					</span>
				</section>
				<section class="flex flex-col gap-1.5">
					<span class="text-sm font-semibold text-ink-gray-8">{{ __("Group By") }}</span>
					<span
						class="flex h-7 items-center gap-2 rounded-4 bg-surface-gray-2 px-2 text-ink-gray-8"
					>
						<span class="lucide-link size-4 text-ink-gray-5" />Customer › Customer
						Group
					</span>
				</section>
				<section class="flex flex-col gap-1.5">
					<div class="flex items-center">
						<span class="flex-1 text-sm font-semibold text-ink-gray-8">{{
							__("Values")
						}}</span>
						<button
							v-if="idea !== 'C'"
							type="button"
							class="grid size-6 place-items-center rounded-3 hover:bg-surface-gray-3"
							:aria-label="__('Add a value')"
							data-add
							@click="level = level < 0 || added ? 0 : -1"
						>
							<span class="lucide-plus size-4 text-ink-gray-7" />
						</button>
					</div>
					<span
						class="flex h-7 items-center gap-2 rounded-4 bg-surface-gray-2 px-2 text-ink-gray-8"
					>
						<span class="lucide-hash size-4 text-ink-gray-5" />{{ __("Count") }}
					</span>
					<span
						v-if="added"
						class="flex h-7 items-center gap-2 rounded-4 bg-surface-gray-2 px-2 text-ink-gray-8"
					>
						<span
							:class="idea === 'A' ? 'lucide-circle-check' : 'lucide-sigma'"
							class="size-4 text-ink-gray-5"
						/>
						<span class="flex-1 truncate">{{
							idea === "A" ? "Net Sales" : __("Sum of Net Total")
						}}</span>
						<span class="truncate text-sm text-ink-gray-5">Sales Invoice (ERP)</span>
					</span>
					<!-- the value list, opened under the + as every picker opens -->
					<div
						v-if="idea !== 'C' && level >= 0 && !added"
						class="flex flex-col rounded-5 border border-outline-gray-2 bg-surface-elevation-2 p-1 shadow-lg"
						data-value-list
					>
						<span
							v-if="idea === 'A' && level === 1"
							class="px-2 pb-1 pt-1.5 text-sm text-ink-gray-5"
							>{{ __("Of other sources") }}</span
						>
						<button
							v-for="([label, icon, hint], i) in LISTS[idea][level]"
							:key="label"
							type="button"
							class="flex h-7 items-center gap-2 rounded-3 px-2 text-left text-ink-gray-8 hover:bg-surface-gray-2"
							@click="pick(i)"
						>
							<span :class="icon" class="size-4 text-ink-gray-5" />
							<span class="flex-1 truncate">{{ label }}</span>
							<span v-if="hint" class="truncate text-sm text-ink-gray-5">{{
								hint
							}}</span>
						</button>
					</div>
				</section>
			</aside>
		</div>
	</Page6>
</template>
