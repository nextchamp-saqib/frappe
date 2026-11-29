<script setup>
// Choice 7: the second step (customers in ranges of their invoice count), told from the first.
// A: "Then" under the first step. B: steps as tabs. C: a line of steps.
import { ref } from "vue";
import { Button, Popover, TabButtons, TextInput } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import { RANGES } from "../sample.js";
import Frame from "../kit/frame.vue";
import ItemRow from "../kit/item_row.vue";
import Section from "../kit/section.vue";

defineProps({ idea: { type: String, required: true } });

const step = ref("2");
const STEPS = [
	{ label: __("1 · Invoices"), value: "1" },
	{ label: __("2 · Ranges"), value: "2" },
];
const anchor = ref(null);
// the range edges: 1 to 5, 6 to 20, more than 20
const edges = ref([5, 20]);
</script>

<template>
	<Frame :height="640" :result_width="300">
		<template #result>
			<div class="p-3">
				<table class="w-full text-base text-ink-gray-8">
					<thead>
						<tr
							class="h-8 border-b border-outline-gray-1 text-left text-sm text-ink-gray-5"
						>
							<th class="font-normal">{{ __("Invoices this year") }}</th>
							<th class="text-right font-normal">{{ __("Customers") }}</th>
						</tr>
					</thead>
					<tbody>
						<tr
							v-for="r in RANGES"
							:key="r.range"
							class="h-8 border-b border-outline-gray-1 last:border-b-0"
						>
							<td>{{ r.range }}</td>
							<td class="text-right tabular-nums">{{ r.customers }}</td>
						</tr>
					</tbody>
				</table>
			</div>
		</template>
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
					:active="!!anchor"
					@open="(el) => (anchor = anchor ? null : el)"
				/>
			</Section>
			<Section :title="__('Values')">
				<ItemRow icon="lucide-sigma" :label="__('Count of customers')" />
			</Section>
		</div>

		<!-- the anchored add row: two steps is the most the MVP has (ticket 77) -->
		<div class="my-3">
			<Button
				class="w-full !justify-start"
				variant="ghost"
				icon-left="lucide-plus"
				disabled
				:label="idea === 'B' ? __('Add a step') : __('Group the result again')"
				:tooltip="__('A chart has at most two steps.')"
			/>
			<p class="px-2 pt-1 text-xs text-ink-gray-5">
				{{ __("A chart has at most two steps.") }}
			</p>
		</div>

		<Popover
			v-if="anchor"
			:open="true"
			trigger="manual"
			:reference="anchor"
			side="bottom"
			align="start"
			@update:open="(v) => !v && (anchor = null)"
		>
			<template #trigger><span class="hidden" /></template>
			<div class="flex w-[272px] flex-col gap-2 p-3" data-ranges-editor>
				<span class="text-xs text-ink-gray-5">{{ __("Ranges of Count") }}</span>
				<div class="flex items-center gap-2 text-base text-ink-gray-8">
					<span class="w-20">{{ __("1 to") }}</span>
					<TextInput v-model="edges[0]" size="sm" type="number" class="w-20" />
				</div>
				<div class="flex items-center gap-2 text-base text-ink-gray-8">
					<span class="w-20">{{ __("{0} to", [Number(edges[0]) + 1]) }}</span>
					<TextInput v-model="edges[1]" size="sm" type="number" class="w-20" />
				</div>
				<div class="flex items-center gap-2 text-base text-ink-gray-8">
					<span>{{ __("More than {0}", [edges[1]]) }}</span>
				</div>
				<Button
					variant="ghost"
					icon-left="lucide-plus"
					class="self-start"
					:label="__('Add a range')"
				/>
			</div>
		</Popover>
	</Frame>
</template>
