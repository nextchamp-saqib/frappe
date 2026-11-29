<script setup>
// Choice 4: a number over two currencies (SQ03, SQ04), as Administrator over both companies.
// A: one number and one series per currency. B: the company's currency first, split by company.
// C: refuse, and offer the two ways.
import { Button } from "frappe-ui";
import { BarChart, ChartCard, NumberCard } from "frappe-ui/charts";
import { translate as __ } from "@framework/ui/utils";

import { TWO_CURRENCIES, TWO_CURRENCY_TOTALS as T, inr, usd } from "../sample.js";
import Frame from "../parts/frame.vue";
import ItemRow from "../parts/item_row.vue";
import Section from "../parts/section.vue";

defineProps({ idea: { type: String, required: true } });

const fmt_inr = (v) => inr(v);
const fmt_usd = (v) => usd(v);
</script>

<template>
	<Frame :height="500" :result_width="560">
		<template #result>
			<div class="flex h-full flex-col gap-3 p-3">
				<template v-if="idea !== 'C'">
					<div class="grid grid-cols-2 gap-3">
						<NumberCard
							:title="idea === 'A' ? __('Grand Total in ₹') : __('Kaveri Traders')"
							:value="T.inr"
							:format="fmt_inr"
							:delta="4.2"
							delta-suffix="%"
							:delta-caption="__('vs Oct 2026')"
						/>
						<NumberCard
							:title="idea === 'A' ? __('Grand Total in $') : __('Harbor Supply')"
							:value="T.usd"
							:format="fmt_usd"
							:delta="-2.1"
							delta-suffix="%"
							:delta-caption="__('vs Oct 2026')"
						/>
					</div>
					<div class="min-h-0 flex-1">
						<ChartCard class="h-full analytics-mock-chart">
							<BarChart
								class="h-full"
								:title="
									idea === 'A'
										? __('Sum of Grand Total, by month')
										: __('Grand Total (Company Currency), by month')
								"
								:subtitle="
									idea === 'A'
										? __('Each currency on its own axis')
										: __('Each company in its own currency')
								"
								:data="TWO_CURRENCIES"
								x="month"
								y="inr"
								y2="usd"
								:series-config="{
									inr: {
										label:
											idea === 'A' ? __('In ₹') : __('Kaveri Traders (₹)'),
										type: 'bar',
									},
									usd: {
										label: idea === 'A' ? __('In $') : __('Harbor Supply ($)'),
										type: 'line',
									},
								}"
								:y-axis="{ format: fmt_inr }"
								:y2-axis="{ format: fmt_usd }"
							/>
						</ChartCard>
					</div>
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
						<Button :label="__('One number per currency')" />
						<Button variant="solid" :label="__('In each company\'s currency')" />
					</div>
				</div>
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
		<Section :title="__('Filters')">
			<ItemRow
				icon="lucide-calendar"
				:label="__('Posting Date')"
				:value="__('This month')"
			/>
		</Section>
		<Section :title="__('Group By')">
			<ItemRow icon="lucide-calendar" :label="__('Posting Date')" :value="__('Month')" />
		</Section>
		<Section :title="__('Values')">
			<ItemRow
				v-if="idea === 'A'"
				icon="lucide-sigma"
				:label="__('Sum of Grand Total')"
				:value="__('per currency')"
			/>
			<template v-else-if="idea === 'B'">
				<ItemRow
					icon="lucide-sigma"
					:label="__('Sum of Grand Total')"
					:value="__('company currency')"
				/>
				<p class="text-sm text-ink-gray-5">
					{{
						__(
							"Kaveri Traders keeps its books in ₹ and Harbor Supply in $, so each is its own number."
						)
					}}
				</p>
			</template>
			<template v-else>
				<ItemRow
					icon="lucide-sigma"
					:label="__('Sum of Grand Total')"
					:value="__('₹ and $')"
					broken=""
				/>
				<p class="text-sm text-ink-red-7">
					{{ __("Adds two currencies: choose how to show them.") }}
				</p>
			</template>
		</Section>
	</Frame>
</template>
