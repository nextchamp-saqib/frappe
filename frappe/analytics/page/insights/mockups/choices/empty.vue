<script setup>
// Choice 3: Explore with nothing chosen. A: the source picker open on the page. B: places to
// start, as Home. C: questions to start from.
import { ref } from "vue";
import { Button, TextInput } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import { source_root } from "../levels.js";
import { ROW_COUNTS, SOURCES } from "../sample.js";
import Frame from "../kit/frame.vue";
import ItemRow from "../kit/item_row.vue";
import PickerPopover from "../kit/picker_popover.vue";
import Section from "../kit/section.vue";
import StepPicker from "../kit/step_picker.vue";

defineProps({ idea: { type: String, required: true } });

const picked = ref(null);
const question = ref(null);
const anchor = ref(null);
const root = source_root();

const QUESTIONS = [
	{ icon: "lucide-chart-column", text: "Invoices by month, this year", source: "Sales Invoice" },
	{
		icon: "lucide-chart-bar",
		text: "Top 10 customers by net sales, this quarter",
		source: "Sales Invoice",
	},
	{ icon: "lucide-chart-pie", text: "Sales orders by status", source: "Sales Order" },
	{ icon: "lucide-chart-line", text: "Quotations sent each week", source: "Quotation" },
	{ icon: "lucide-hash", text: "Outstanding amount today", source: "Sales Invoice" },
	{
		icon: "lucide-chart-column",
		text: "Payments received by mode of payment",
		source: "Payment Entry",
	},
];
</script>

<template>
	<Frame :height="600" :result_width="800">
		<template #result>
			<!-- A: the picker on the page -->
			<div v-if="idea === 'A'" class="flex h-full justify-center overflow-hidden px-6 pt-10">
				<div class="flex w-full max-w-[480px] flex-col gap-3">
					<div>
						<h3 class="text-lg font-semibold text-ink-gray-9">
							{{ __("What do you want to explore?") }}
						</h3>
						<p class="mt-1 text-p-base text-ink-gray-6">
							{{
								__(
									"Pick a DocType to count, sum and group its records, or a saved metric to break it down."
								)
							}}
						</p>
					</div>
					<div class="rounded-5 border border-outline-gray-2 bg-surface-base shadow-sm">
						<StepPicker
							:root="root"
							:max_height="330"
							:hints="false"
							@pick="(e) => (picked = e.item.label)"
						/>
					</div>
				</div>
			</div>

			<!-- B: places to start -->
			<div
				v-else-if="idea === 'B'"
				class="flex h-full flex-col gap-6 overflow-y-auto px-6 py-6"
			>
				<div>
					<h3 class="text-lg font-semibold text-ink-gray-9">
						{{ __("Start exploring") }}
					</h3>
					<p class="mt-1 text-p-base text-ink-gray-6">
						{{
							__(
								"Pick a DocType or a metric. You can change it at any time in the panel."
							)
						}}
					</p>
				</div>
				<div class="flex flex-col gap-2">
					<div class="text-sm font-medium text-ink-gray-5">
						{{ __("Often explored") }}
					</div>
					<div class="grid grid-cols-3 gap-2">
						<button
							v-for="d in SOURCES.often"
							:key="d"
							type="button"
							class="flex items-center gap-2.5 rounded-4 border border-outline-gray-2 px-3 py-2.5 text-left hover:bg-surface-gray-1 focus-visible:ring-2 focus-visible:ring-outline-gray-3"
						>
							<span class="lucide-file-text size-4 text-ink-gray-5" />
							<span class="min-w-0 flex-1">
								<span
									class="block truncate text-base font-medium text-ink-gray-8"
									>{{ d }}</span
								>
								<span class="block text-sm text-ink-gray-5">{{
									__("{0} records", [
										(ROW_COUNTS[d] || 86).toLocaleString("en-IN"),
									])
								}}</span>
							</span>
						</button>
						<button
							type="button"
							class="flex items-center gap-2.5 rounded-4 border border-dashed border-outline-gray-2 px-3 py-2.5 text-left text-base text-ink-gray-6 hover:bg-surface-gray-1"
							@click="anchor = $event.currentTarget"
						>
							<span class="lucide-search size-4" />{{ __("Another DocType…") }}
						</button>
					</div>
				</div>
				<div class="flex flex-col gap-2">
					<div class="text-sm font-medium text-ink-gray-5">
						{{ __("Numbers your team tracks") }}
					</div>
					<div class="grid grid-cols-3 gap-2">
						<button
							v-for="m in SOURCES.metrics.slice(0, 6)"
							:key="m.label"
							type="button"
							class="flex items-center gap-2 rounded-4 border border-outline-gray-2 px-3 py-2 text-left hover:bg-surface-gray-1"
						>
							<span
								:class="m.certified ? 'lucide-badge-check' : 'lucide-gauge'"
								class="size-4 text-ink-gray-5"
							/>
							<span class="truncate text-base text-ink-gray-8">{{ m.label }}</span>
						</button>
					</div>
				</div>
				<PickerPopover
					v-if="anchor"
					:anchor="anchor"
					:root="root"
					:width="300"
					@close="anchor = null"
				/>
			</div>

			<!-- C: questions -->
			<div v-else class="flex h-full justify-center overflow-y-auto px-6 pt-10">
				<div class="flex w-full max-w-[520px] flex-col gap-4">
					<div>
						<h3 class="text-lg font-semibold text-ink-gray-9">
							{{ __("Start from a question") }}
						</h3>
						<p class="mt-1 text-p-base text-ink-gray-6">
							{{ __("Each one fills the panel; change any part of it after.") }}
						</p>
					</div>
					<div class="flex flex-col">
						<button
							v-for="q in QUESTIONS"
							:key="q.text"
							type="button"
							:class="question === q ? 'bg-surface-gray-2' : ''"
							@click="(question = q), (picked = q.source)"
							class="flex items-center gap-3 rounded-4 px-2 py-2 text-left hover:bg-surface-gray-2 focus-visible:ring-2 focus-visible:ring-outline-gray-3"
						>
							<span :class="q.icon" class="size-4 text-ink-gray-5" />
							<span class="flex-1 text-base text-ink-gray-8">{{ q.text }}</span>
							<span class="text-sm text-ink-gray-5">{{ q.source }}</span>
						</button>
					</div>
					<div class="flex items-center gap-2 border-t border-outline-gray-1 pt-4">
						<TextInput
							class="flex-1"
							:placeholder="__('Or search a DocType or a metric')"
						>
							<template #prefix
								><span class="lucide-search size-4 text-ink-gray-5"
							/></template>
						</TextInput>
					</div>
				</div>
			</div>
		</template>

		<Section :title="__('Source')" add="none">
			<ItemRow
				icon="lucide-file-text"
				:label="picked || ''"
				:placeholder="__('Pick a DocType or a metric')"
				:removable="false"
				:active="!picked"
			/>
			<p v-if="!question" class="text-sm text-ink-gray-5">
				{{ __("Filters, groups and values come next, once there is a source.") }}
			</p>
		</Section>
		<template v-if="question">
			<Section :title="__('Filters')" :add_label="__('Add a filter')">
				<ItemRow
					v-if="question.filter"
					icon="lucide-calendar"
					:label="question.filter[0]"
					:value="question.filter[1]"
				/>
				<p v-else class="text-sm text-ink-gray-5">{{ __("All records") }}</p>
			</Section>
			<Section :title="__('Group By')" :add_label="__('Add a grouping')">
				<ItemRow
					v-if="question.group"
					icon="lucide-list"
					:label="question.group[0]"
					:value="question.group[1]"
				/>
				<p v-else class="text-sm text-ink-gray-5">{{ __("Not grouped") }}</p>
			</Section>
			<Section :title="__('Values')" :add_label="__('Add a value')">
				<ItemRow icon="lucide-sigma" :label="question.value" />
			</Section>
		</template>
		<template #chart_tab>
			<p class="py-3 text-sm text-ink-gray-5">
				{{ __("The chart's settings show once there is a source.") }}
			</p>
		</template>
	</Frame>
</template>
