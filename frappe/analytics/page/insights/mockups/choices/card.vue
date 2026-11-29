<script setup>
// Choice 8: a card's period and filters, said on the card. A dashboard on "This year" for
// Kaveri Traders; one card keeps its own period (Last 12 months), one its own filter.
// A: a line under every title. B: a badge only where a card differs. C: a summary at the foot.
import { Badge, Button } from "frappe-ui";
import { BarChart, ChartCard, LineChart, NumberCard } from "frappe-ui/charts";
import { translate as __ } from "@framework/ui/utils";

import { TOP_CUSTOMERS, TWO_CURRENCIES, inr } from "../sample.js";

defineProps({ idea: { type: String, required: true } });

const fmt = (v) => inr(v);
const CARDS = {
	number: { a: __("This year"), b: null, c: __("This year · Company") },
	line: { a: __("Last 12 months"), b: __("Last 12 months"), c: __("Last 12 months · Company") },
	bar: {
		a: __("This year · Territory is South India"),
		b: __("Territory is South India"),
		c: __("This year · 2 filters"),
	},
};
</script>

<template>
	<div
		class="flex flex-col gap-3 rounded-5 border border-outline-gray-2 bg-surface-base p-4"
		data-frame
	>
		<!-- the dashboard's own filter bar -->
		<div class="flex items-center gap-2">
			<Button icon-left="lucide-calendar" :label="__('This year')" />
			<Button icon-left="lucide-building-2" :label="__('Kaveri Traders')" />
			<Button icon-left="lucide-map-pin" :label="__('Any Territory')" />
		</div>
		<div class="grid grid-cols-[1fr_2fr] gap-3">
			<div class="flex flex-col gap-1">
				<NumberCard
					:title="__('Net Sales')"
					:value="292219214.6"
					:format="fmt"
					:delta="12.4"
					delta-suffix="%"
					:delta-caption="__('vs last year')"
				>
					<template v-if="idea === 'A'" #title-suffix>
						<span class="text-ink-gray-5">· {{ CARDS.number.a }}</span>
					</template>
				</NumberCard>
				<div
					v-if="idea === 'C'"
					class="flex items-center gap-1 px-1 text-sm text-ink-gray-5"
				>
					<span class="lucide-info size-3.5" />{{ CARDS.number.c }}
				</div>
			</div>
			<div class="flex h-[260px] flex-col gap-1">
				<ChartCard class="min-h-0 flex-1 analytics-mock-chart">
					<LineChart
						class="min-h-0 flex-1"
						:title="__('Net Sales by Month')"
						:subtitle="idea === 'A' ? CARDS.line.a : undefined"
						:data="TWO_CURRENCIES"
						x="month"
						y="inr"
						:series-config="{ inr: { label: __('Net Sales') } }"
						:y-axis="{ format: fmt }"
					>
						<template v-if="idea === 'B'" #title-suffix>
							<Badge
								theme="orange"
								variant="subtle"
								size="sm"
								:label="CARDS.line.b"
							/>
						</template>
					</LineChart>
				</ChartCard>
				<div
					v-if="idea === 'C'"
					class="flex items-center gap-1 px-1 text-sm text-ink-gray-5"
				>
					<span class="lucide-info size-3.5" />{{ CARDS.line.c }}
				</div>
			</div>
		</div>
		<div class="flex h-[260px] flex-col gap-1">
			<ChartCard class="min-h-0 flex-1 analytics-mock-chart">
				<BarChart
					class="min-h-0 flex-1"
					:title="__('Top 10 Customers')"
					:subtitle="idea === 'A' ? CARDS.bar.a : undefined"
					:data="TOP_CUSTOMERS"
					x="customer"
					y="net_sales"
					horizontal
					:series-config="{ net_sales: { label: __('Net Sales') } }"
					:y-axis="{ format: fmt }"
				>
					<template v-if="idea === 'B'" #title-suffix>
						<Badge theme="orange" variant="subtle" size="sm" :label="CARDS.bar.b" />
					</template>
				</BarChart>
			</ChartCard>
			<div v-if="idea === 'C'" class="flex items-center gap-1 px-1 text-sm text-ink-gray-5">
				<button type="button" class="flex items-center gap-1 hover:text-ink-gray-8">
					<span class="lucide-info size-3.5" />{{ CARDS.bar.c }}
				</button>
			</div>
		</div>
	</div>
</template>
