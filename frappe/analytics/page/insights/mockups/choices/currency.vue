<script setup>
// Choice 4: a number over two currencies (SQ03, SQ04), as Administrator over both companies:
// sales invoices of the last 12 months by month, the cards reading November.
// A: one number and one series per currency. B: the company's currency first, split by company.
// C: refuse, and offer the two ways (each button shows what it leads to).
import { ref } from "vue";
import { Button } from "frappe-ui";
import { BarChart, ChartCard, NumberCard } from "frappe-ui/charts";
import { translate as __ } from "@framework/ui/utils";

import { value_root } from "../levels.js";
import { TWO_CURRENCIES, TWO_CURRENCY_TOTALS as T, inr, usd } from "../sample.js";
import Frame from "../kit/frame.vue";
import ItemRow from "../kit/item_row.vue";
import PickerPopover from "../kit/picker_popover.vue";
import Section from "../kit/section.vue";

const props = defineProps({ idea: { type: String, required: true } });

// what the result shows: A or B; C starts on its refusal
const mode = ref(props.idea === "C" ? null : props.idea);
const anchor = ref(null);
const field = ref(props.idea === "B" ? "base_grand_total" : "grand_total");

const fmt_inr = (v) => inr(v);
const fmt_usd = (v) => usd(v);
const pct = (now, before) => Math.round(((now - before) / before) * 1000) / 10;
</script>

<template>
	<Frame :height="520" :result_width="640">
		<template #result>
			<div class="flex h-full flex-col gap-3 p-3">
				<template v-if="mode">
					<div class="grid grid-cols-2 gap-3">
						<NumberCard
							:title="
								mode === 'A'
									? __('In ₹ · Nov 2026')
									: __('Kaveri Traders · Nov 2026')
							"
							:value="T.inr"
							:format="fmt_inr"
							:delta="pct(T.inr, T.inr_before)"
							delta-suffix="%"
							:delta-caption="__('vs Oct 2026')"
						/>
						<NumberCard
							:title="
								mode === 'A'
									? __('In $ · Nov 2026')
									: __('Harbor Supply · Nov 2026')
							"
							:value="T.usd"
							:format="fmt_usd"
							:delta="pct(T.usd, T.usd_before)"
							delta-suffix="%"
							:delta-caption="__('vs Oct 2026')"
						/>
					</div>
					<ChartCard class="analytics-mock-chart min-h-0 flex-1">
						<BarChart
							:title="
								mode === 'A'
									? __('Sum of Grand Total, by month')
									: __('Sum of Grand Total (company currency), by month')
							"
							:subtitle="
								mode === 'A'
									? __('Last 12 months · each currency on its own axis')
									: __('Last 12 months · each company in its own currency')
							"
							:data="TWO_CURRENCIES"
							x="month"
							y="inr"
							y2="usd"
							:series-config="{
								inr: {
									label: mode === 'A' ? __('In ₹') : __('Kaveri Traders (₹)'),
									type: 'bar',
								},
								usd: {
									label: mode === 'A' ? __('In $') : __('Harbor Supply ($)'),
									type: 'line',
									// a ramp's light stop is faint on a dark card: a colour of its own
									color: 'var(--chart-categorical-7)',
								},
							}"
							:y-axis="{ format: fmt_inr }"
							:y2-axis="{ format: fmt_usd }"
						/>
					</ChartCard>
				</template>
				<div
					v-else
					class="flex h-full flex-col items-center justify-center gap-3 rounded-4 border border-dashed border-outline-gray-2 px-8 text-center"
				>
					<div class="grid size-10 place-items-center rounded-4 bg-surface-gray-2">
						<span class="lucide-coins size-5 text-ink-gray-5" />
					</div>
					<div class="text-base font-medium text-ink-gray-8">
						{{ __("These invoices are in two currencies") }}
					</div>
					<p class="max-w-md text-p-base text-ink-gray-6">
						{{
							__(
								"Some are in ₹ and some in $. A sum of Grand Total would add rupees to dollars. Choose how to show them:"
							)
						}}
					</p>
					<div class="flex gap-2">
						<Button :label="__('One number per currency')" @click="mode = 'A'" />
						<Button
							variant="solid"
							:label="__('In each company\'s currency')"
							@click="(mode = 'B'), (field = 'base_grand_total')"
						/>
					</div>
				</div>
				<Button
					v-if="idea === 'C' && mode"
					class="self-start"
					variant="ghost"
					icon-left="lucide-undo-2"
					:label="__('Back to the refusal')"
					@click="(mode = null), (field = 'grand_total')"
				/>
			</div>
		</template>

		<Section :title="__('Source')" add="none">
			<ItemRow
				icon="lucide-file-text"
				:label="__('Sales Invoice')"
				:value="__('1,688 rows')"
				:removable="false"
			/>
		</Section>
		<Section :title="__('Filters')" :add_label="__('Add a filter')">
			<ItemRow
				icon="lucide-calendar"
				:label="__('Posting Date')"
				:value="__('Last 12 months')"
			/>
		</Section>
		<Section :title="__('Group By')" :add_label="__('Add a grouping')">
			<ItemRow icon="lucide-calendar" :label="__('Posting Date')" :value="__('Month')" />
		</Section>
		<Section :title="__('Values')" :add_label="__('Add a value')">
			<ItemRow
				icon="lucide-sigma"
				:label="__('Sum of Grand Total')"
				:value="
					field === 'base_grand_total'
						? __('company currency')
						: mode === 'A'
						? __('per currency')
						: __('₹ and $')
				"
				:active="!!anchor"
				@open="(el) => (anchor = el)"
			/>
			<p v-if="mode === 'B'" class="text-sm text-ink-gray-5">
				{{
					__(
						"Kaveri Traders keeps its books in ₹ and Harbor Supply in $, so each is its own number."
					)
				}}
			</p>
			<p v-else-if="!mode" class="text-sm text-ink-red-7">
				{{ __("Adds two currencies: choose how to show them.") }}
			</p>
		</Section>
		<PickerPopover
			v-if="anchor"
			:anchor="anchor"
			:root="value_root()"
			:current="['sum', field]"
			:open_depth="1"
			@pick="(e) => e.path[1] && (field = e.path[1].key)"
			@close="anchor = null"
		/>
	</Frame>
</template>
