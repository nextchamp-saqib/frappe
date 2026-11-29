<script setup>
// Choice 7: the second step (customers in ranges of their invoice count), told from the first.
// A: "Then" under the first step. B: steps as tabs. C: a line of steps.
import { ref } from "vue";
import { TabButtons } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import Frame from "../parts/frame.vue";
import ItemRow from "../parts/item_row.vue";
import Section from "../parts/section.vue";

defineProps({ idea: { type: String, required: true } });

const step = ref("2");
const STEPS = [
	{ label: __("1 · Invoices by customer"), value: "1" },
	{ label: __("2 · Customers in ranges"), value: "2" },
];
</script>

<template>
	<Frame :height="640" :result_width="110">
		<!-- B: one step at a time -->
		<div v-if="idea === 'B'" class="pt-3">
			<TabButtons v-model="step" :options="STEPS" fluid />
		</div>

		<!-- the first step -->
		<div
			v-if="idea !== 'B' || step === '1'"
			:class="idea === 'C' ? 'relative ml-3 border-l border-outline-gray-2 pl-4' : ''"
		>
			<span
				v-if="idea === 'C'"
				class="absolute -left-3 top-3 grid size-6 place-items-center rounded-full border border-outline-gray-2 bg-surface-base text-xs font-semibold text-ink-gray-7"
				>1</span
			>
			<Section :title="__('Source')" add="none">
				<ItemRow
					icon="lucide-file-text"
					:label="__('Sales Invoice')"
					:value="__('1,688 rows')"
					:removable="false"
				/>
			</Section>
			<Section :title="__('Filters')">
				<ItemRow
					icon="lucide-calendar"
					:label="__('Posting Date')"
					:value="__('This year')"
				/>
			</Section>
			<Section :title="__('Group By')">
				<ItemRow icon="lucide-link" :label="__('Customer')" />
			</Section>
			<Section :title="__('Values')" :divider="idea !== 'A'">
				<ItemRow icon="lucide-sigma" :label="__('Count')" />
			</Section>
		</div>

		<!-- A: the divider that names the step -->
		<div v-if="idea === 'A'" class="flex items-center gap-2 pb-1 pt-4">
			<span class="flex-1 border-t border-outline-gray-3" />
			<span class="text-sm font-medium text-ink-gray-7">{{
				__("Then, of these 66 customers")
			}}</span>
			<span class="flex-1 border-t border-outline-gray-3" />
		</div>

		<!-- the second step -->
		<div
			v-if="idea !== 'B' || step === '2'"
			:class="idea === 'C' ? 'relative ml-3 border-l border-outline-gray-2 pl-4' : ''"
		>
			<span
				v-if="idea === 'C'"
				class="absolute -left-3 top-3 grid size-6 place-items-center rounded-full border border-outline-gray-2 bg-surface-base text-xs font-semibold text-ink-gray-7"
				>2</span
			>
			<Section
				v-if="idea !== 'A'"
				:title="__('Of')"
				add="none"
				:note="
					idea === 'B'
						? __('The result of step 1: one row per customer, with its Count.')
						: ''
				"
			>
				<ItemRow
					icon="lucide-corner-down-right"
					:label="__('Customers')"
					:value="__('66 rows, from step 1')"
					:removable="false"
				/>
			</Section>
			<Section :title="__('Filters')">
				<p class="text-sm text-ink-gray-5">{{ __("All customers") }}</p>
			</Section>
			<Section :title="__('Group By')">
				<ItemRow
					icon="lucide-ruler"
					:label="__('Count, in ranges')"
					:value="__('3 ranges')"
				/>
			</Section>
			<Section :title="__('Values')">
				<ItemRow icon="lucide-sigma" :label="__('Count of customers')" />
			</Section>
		</div>

		<!-- the anchored add row -->
		<button
			type="button"
			class="my-3 flex h-7 w-full items-center gap-1.5 rounded-4 px-2 text-base text-ink-gray-5 hover:bg-surface-gray-2 hover:text-ink-gray-8"
		>
			<span class="lucide-plus size-4" />
			{{ idea === "B" ? __("Add a step") : __("Group the result again") }}
		</button>
	</Frame>
</template>
