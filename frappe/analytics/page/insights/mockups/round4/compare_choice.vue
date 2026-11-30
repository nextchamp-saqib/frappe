<script setup>
// Choice 21 (ticket 138): a Number card of several values, each against the period before (RP-D3,
// RP-D5). A card of one value says its change under its figure today (number_card.vue's `delta`,
// chart_config.js number_config); a card of several says none. The same four values in each idea:
//   A  each figure with its own change under it, as one value's card
//   B  a row each: the label, the figure, its change at the right
//   C  a small table: this week, the week before, the change
// Built on frappe-ui's ChartCard and number_card.vue's own type, tones and arrows.
import { computed, ref } from "vue";
import { Switch } from "frappe-ui";
import { ChartCard } from "frappe-ui/charts";
import { translate as __ } from "@framework/ui/utils";

import Item from "../../builder_shell/item.vue";
import Section from "../../builder_shell/section.vue";
import Frame4 from "./frame4.vue";

defineProps({ idea: { type: String, required: true } });

// RP-D3: last week (23 to 29 Nov) against the week before (16 to 22 Nov)
const VALUES = [
	{ key: "count", label: __("Invoices"), value: 3, before: 3, unit: "number", good: "" },
	{ key: "paid", label: __("Paid"), value: 3, before: 1, unit: "number", good: "Higher" },
	{
		key: "share",
		label: __("Paid share"),
		value: 100,
		before: 33.3,
		unit: "percent",
		good: "Higher",
	},
	{ key: "days", label: __("Days to pay"), value: 20, before: 25, unit: "days", good: "Lower" },
];
const PANEL = {
	count: [__("Invoices"), __("Count")],
	paid: [__("Paid"), __("Count · where Status is Paid")],
	share: [__("Paid share"), __("Paid ÷ Invoices")],
	days: [__("Days to pay"), __("Average of Days between")],
};
const CAPTION = __("vs 16–22 Nov");
// a fifth value, to see how each idea grows
const more = ref(false);
const FIFTH = {
	key: "overdue",
	label: __("Overdue"),
	value: 2,
	before: 4,
	unit: "number",
	good: "Lower",
};
const shown = computed(() => (more.value ? [...VALUES, FIFTH] : VALUES));

function figure(v, x = v.value) {
	if (v.unit === "percent") return `${x.toLocaleString("en-IN", { maximumFractionDigits: 1 })}%`;
	if (v.unit === "days") return __("{0} days", [x.toLocaleString("en-IN")]);
	return x.toLocaleString("en-IN");
}
// the change as one value's card writes it: points for a percent, else a percent; one decimal
function change(v) {
	const d = v.unit === "percent" ? v.value - v.before : ((v.value - v.before) / v.before) * 100;
	const r = Math.round(d * 10) / 10;
	const tone = !r
		? "neutral"
		: !v.good
		? "neutral"
		: r > 0 === (v.good === "Higher")
		? "good"
		: "bad";
	return {
		r,
		text: `${r > 0 ? "+" : r < 0 ? "−" : ""}${Math.abs(r).toLocaleString("en-IN")}${
			v.unit === "percent" ? " pts" : "%"
		}`,
		tone,
	};
}
const TONE = { good: "text-ink-green-7", bad: "text-ink-red-7", neutral: "text-ink-gray-6" };
const arrow = (c) => (c.r > 0 ? "lucide-arrow-up-right" : "lucide-arrow-down-right");
const tab = ref("Data");
</script>

<template>
	<Frame4 v-model:tab="tab" :height="420">
		<template #result>
			<div class="flex h-full flex-col gap-3 overflow-auto bg-surface-gray-1 p-4">
				<ChartCard class="w-full max-w-2xl" data-number-card data-state="ready">
					<div class="flex min-w-0 flex-col gap-1.5">
						<div class="min-w-0">
							<div class="truncate text-sm text-ink-gray-5">
								{{ __("Invoices last week") }}
							</div>
							<div class="text-p-xs text-ink-gray-5">
								{{ __("Last week, 23–29 Nov") }}
							</div>
						</div>

						<!-- A: each figure with its own change under it -->
						<div
							v-if="idea === 'A'"
							class="grid grid-cols-2 gap-x-6 gap-y-3 sm:grid-cols-[repeat(auto-fit,minmax(7.5rem,1fr))]"
							data-compare="figures"
						>
							<div v-for="v in shown" :key="v.key" class="flex min-w-0 flex-col">
								<span class="truncate text-sm text-ink-gray-5">{{ v.label }}</span>
								<span
									class="truncate text-2xl-semibold tabular-nums text-ink-gray-9"
									>{{ figure(v) }}</span
								>
								<span class="flex items-center gap-1 text-sm">
									<span
										v-if="change(v).r"
										class="size-4 shrink-0"
										:class="[TONE[change(v).tone], arrow(change(v))]"
										aria-hidden="true"
									/>
									<span
										class="text-sm-medium tabular-nums"
										:class="TONE[change(v).tone]"
										>{{ change(v).text }}</span
									>
								</span>
							</div>
							<span class="col-span-full text-sm text-ink-gray-5">{{
								CAPTION
							}}</span>
						</div>

						<!-- B: a row each -->
						<div v-else-if="idea === 'B'" class="flex flex-col" data-compare="rows">
							<div
								v-for="v in shown"
								:key="v.key"
								class="flex h-9 min-w-0 items-center gap-3 border-b border-outline-gray-1 last:border-b-0"
							>
								<span class="min-w-0 flex-1 truncate text-base text-ink-gray-7">{{
									v.label
								}}</span>
								<span class="text-xl-semibold tabular-nums text-ink-gray-9">{{
									figure(v)
								}}</span>
								<span class="flex w-24 shrink-0 items-center justify-end gap-1">
									<span
										v-if="change(v).r"
										class="size-4 shrink-0"
										:class="[TONE[change(v).tone], arrow(change(v))]"
										aria-hidden="true"
									/>
									<span
										class="text-sm-medium tabular-nums"
										:class="TONE[change(v).tone]"
										>{{ change(v).text }}</span
									>
								</span>
							</div>
							<span class="pt-1 text-right text-sm text-ink-gray-5">{{
								CAPTION
							}}</span>
						</div>

						<!-- C: both weeks, and the change -->
						<table v-else class="w-full text-base" data-compare="table">
							<thead>
								<tr
									class="h-8 border-b border-outline-gray-1 text-sm text-ink-gray-5"
								>
									<th class="text-left font-normal" />
									<th class="text-right font-normal">{{ __("23–29 Nov") }}</th>
									<th class="text-right font-normal">{{ __("16–22 Nov") }}</th>
									<th class="text-right font-normal">{{ __("Change") }}</th>
								</tr>
							</thead>
							<tbody>
								<tr
									v-for="v in shown"
									:key="v.key"
									class="h-9 border-b border-outline-gray-1 last:border-b-0"
								>
									<td class="whitespace-nowrap pr-3 text-ink-gray-7">
										{{ v.label }}
									</td>
									<td
										class="text-right text-base-medium tabular-nums text-ink-gray-9"
									>
										{{ figure(v) }}
									</td>
									<td class="text-right tabular-nums text-ink-gray-6">
										{{ figure(v, v.before) }}
									</td>
									<td
										class="text-right text-sm-medium tabular-nums"
										:class="TONE[change(v).tone]"
									>
										{{ change(v).text }}
									</td>
								</tr>
							</tbody>
						</table>
					</div>
				</ChartCard>
				<div
					class="flex max-w-2xl flex-wrap items-center justify-between gap-2 text-sm text-ink-gray-6"
				>
					<span>{{
						__(
							"Green or red only where a value says which way is good; Invoices says none."
						)
					}}</span>
					<Switch v-model="more" size="sm" :label="__('A fifth value')" data-fifth />
				</div>
			</div>
		</template>

		<Section :title="__('Source')" :can_add="false" :count="1">
			<Item
				icon="lucide-file-text"
				:label="__('Sales Invoice')"
				:value="__('1,688 rows')"
				:removable="false"
			/>
		</Section>
		<Section :title="__('Filters')" :can_add="false" :count="1">
			<Item
				icon="lucide-calendar"
				:label="__('Posting Date')"
				:value="__('Last week, by week')"
				:removable="false"
			/>
		</Section>
		<Section
			:title="__('Group By')"
			:can_add="false"
			:empty="__('Not grouped: one number each')"
		/>
		<Section :title="__('Values')" :can_add="false" :count="shown.length">
			<Item
				v-for="v in shown"
				:key="v.key"
				icon="lucide-sigma"
				:label="(PANEL[v.key] || [v.label])[0]"
				:value="(PANEL[v.key] || [, __('Count · where Due Date is past')])[1]"
				:removable="false"
			/>
		</Section>
		<template #chart_tab>
			<Section :title="__('Type')" :can_add="false" :count="1">
				<Item icon="lucide-hash" :label="__('Number')" readonly />
			</Section>
			<Section :title="__('Compare')" :can_add="false" :count="1">
				<Item
					icon="lucide-arrow-left-right"
					:label="__('Against')"
					:value="__('The week before')"
					readonly
				/>
				<p class="text-sm text-ink-gray-5">
					{{
						__(
							"Each value against the period before, as a card of one value is. Which way is good is each value's own."
						)
					}}
				</p>
			</Section>
		</template>
	</Frame4>
</template>
