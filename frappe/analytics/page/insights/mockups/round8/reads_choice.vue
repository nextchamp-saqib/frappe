<script setup>
// Choice 36 (ticket 229): the Metric page's words for how a number reads over time. Today its
// rows say "Count or add up the rows of…", "Read it over time by…" and "Each month shows". The
// same four things in three wordings and layouts: the source, what is counted or summed, the
// date, and how a month reads (adds up, a balance, the latest level):
//   A  a form of one-word rows: Source, Value, Date, Each month; the last a list of three
//   B  three rows (Source, Value, Date); how a month reads is three buttons over the chart, which
//      redraws as one is pressed
//   C  three rows; how a month reads sits in the Date row's own list and is said after its date
// Three examples: tickets opened (a count that adds up), stock on hand (a sum that is a balance),
// recurring revenue (each bill states the month's level).
import { computed, ref, watch } from "vue";
import { Button, TabButtons, Tooltip } from "frappe-ui";
import { ChartCard, LineChart } from "frappe-ui/charts";
import { translate as __ } from "@framework/ui/utils";

import Item from "../../builder_shell/item.vue";
import PickerPopover from "../../builder_shell/picker_popover.vue";
import Section from "../../builder_shell/section.vue";
import Page6 from "../round6/page6.vue";
import { running } from "../round7/run7.js";

const props = defineProps({ idea: { type: String, required: true } });

const M = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const EXAMPLES = {
	tickets: {
		label: __("Tickets opened"),
		source: ["Tickets", "lucide-ticket"],
		value: __("Count"),
		date: __("Opened On"),
		dates: [__("Opened On"), __("Closed On"), __("Created On")],
		values: [__("Count"), __("Sum of Replies")],
		natural: "total",
		count: true,
		moves: [380, 402, 395, 410, 388, 420, 431, 405, 398, 415, 388, 412],
	},
	stock: {
		label: __("Stock on hand"),
		source: ["Stock Moves", "lucide-arrow-left-right"],
		value: __("Sum of Quantity"),
		date: __("Posting Date"),
		dates: [__("Posting Date"), __("Created On")],
		values: [__("Count"), __("Sum of Quantity"), __("Sum of Value")],
		natural: "balance",
		opening: 800,
		moves: [120, -40, 60, -80, 140, -30, -20, 90, -60, 40, -10, 30],
		latest: [30, -15, 20, -25, 40, -10, -5, 25, -20, 15, -5, 10],
	},
	revenue: {
		label: __("Recurring revenue"),
		source: ["Monthly Bills", "lucide-receipt"],
		value: __("Sum of Amount"),
		date: __("Bill Month"),
		dates: [__("Bill Month"), __("Paid On")],
		values: [__("Count"), __("Sum of Amount")],
		natural: "latest",
		// each bill states a month's level; a month with an upgrade has two bills for one member
		moves: [38.4, 41.2, 39.9, 44.8, 41.6, 42.3, 46.9, 43.4, 47.8, 44.6, 49.1, 45.9],
		latest: [36.0, 36.8, 37.5, 38.1, 38.9, 39.3, 39.8, 40.4, 40.9, 41.3, 41.9, 42.4],
	},
};
const EXAMPLE_TABS = Object.entries(EXAMPLES).map(([value, e]) => ({ value, label: e.label }));
const ex = ref("tickets");
const E = computed(() => EXAMPLES[ex.value]);
const reads = ref("total");
watch(ex, () => (reads.value = E.value.natural), { immediate: true });

// the three ways a month reads, in each idea's words; a count has no latest level
const WORDS = {
	A: {
		total: __("Month's total"),
		balance: __("Balance at month end"),
		latest: __("Latest in month"),
	},
	B: { total: __("Total"), balance: __("Balance"), latest: __("Latest") },
	C: { total: __("Adds up"), balance: __("Carries over"), latest: __("As of month end") },
};
const EXAMPLE_OF = {
	total: __("Like sales, or tickets opened: each month on its own"),
	balance: __("Like stock, or a bank account: each month carries on from the last"),
	latest: __("Like monthly revenue: each row already says the month's level"),
};
const ICONS = {
	total: "lucide-calendar-range",
	balance: "lucide-layers",
	latest: "lucide-calendar-check",
};
const KEYS = ["total", "balance", "latest"];
const words = computed(() => WORDS[props.idea]);
const why_not = (k) =>
	k === "latest" && E.value.count ? __("A count has no level of its own") : "";

const series = computed(() => {
	const e = E.value;
	if (reads.value === "balance") return running(e.moves, e.opening || 0);
	if (reads.value === "latest") return e.latest || e.moves;
	return e.moves;
});
const rows = computed(() => M.map((month, i) => ({ month, value: series.value[i] })));
const unit = computed(() => (ex.value === "revenue" ? "$ " : ""));
const fmt = (v) =>
	unit.value +
	(ex.value === "revenue" ? `${Number(v).toFixed(1)} K` : Number(v).toLocaleString("en-US"));
const last = computed(() => fmt(series.value[11]));

// -- the lists: source, value, date, and how a month reads
const open = ref(null);
function open_list(what, el, title, items, current) {
	open.value = {
		what,
		anchor:
			el?.closest?.("[data-item],[data-order-item]") ||
			el?.closest?.("[data-section-head]") ||
			el,
		opener: el,
		root: { title, placeholder: __("Search"), groups: items },
		current,
	};
}
const reads_items = () => ({
	label: props.idea === "C" ? __("Month") : "",
	items: KEYS.map((k) => ({
		key: `reads:${k}`,
		label: words.value[k],
		icon: ICONS[k],
		disabled: Boolean(why_not(k)),
		title: why_not(k) || EXAMPLE_OF[k],
	})),
});
const open_source = (el) =>
	open_list(
		"source",
		el,
		__("Source"),
		[
			{
				label: "",
				items: [
					E.value.source,
					["Customers", "lucide-users"],
					["Payments", "lucide-wallet"],
				].map(([l, i]) => ({ key: l, label: __(l), icon: i })),
			},
		],
		[E.value.source[0]]
	);
const open_value = (el) =>
	open_list(
		"value",
		el,
		__("Value"),
		[
			{
				label: "",
				items: E.value.values.map((v) => ({ key: v, label: v, icon: "lucide-sigma" })),
			},
		],
		[E.value.value]
	);
const open_date = (el) =>
	open_list(
		"date",
		el,
		__("Date"),
		[
			{
				label: "",
				items: E.value.dates.map((d) => ({ key: d, label: d, icon: "lucide-calendar" })),
			},
			...(props.idea === "C" ? [reads_items()] : []),
		],
		[E.value.date, `reads:${reads.value}`]
	);
const open_reads = (el) =>
	open_list("reads", el, __("Each month"), [reads_items()], [`reads:${reads.value}`]);
function picked({ item }) {
	if (item.key?.startsWith("reads:")) reads.value = item.key.slice(6);
}
const segs = computed(() =>
	KEYS.map((k) => ({ value: k, label: words.value[k], disabled: Boolean(why_not(k)) }))
);
</script>

<template>
	<div class="flex flex-col gap-2">
		<div class="flex flex-wrap items-center gap-x-4 gap-y-2">
			<div class="flex items-center gap-2">
				<span class="text-sm text-ink-gray-5">{{ __("Example") }}</span>
				<TabButtons v-model="ex" :options="EXAMPLE_TABS" data-cases />
			</div>
			<Button
				variant="ghost"
				icon-left="lucide-rotate-ccw"
				:label="__('Start again')"
				data-reset
				@click="reads = E.natural"
			/>
		</div>
		<Page6 :title="E.label" :parent="__('Metrics')" nav="Metrics" :height="560">
			<template #actions>
				<Button icon-left="lucide-compass" :label="__('Explore')" />
				<Button icon="lucide-ellipsis" :aria-label="__('More')" />
				<Button variant="solid" icon-left="lucide-save" :label="__('Save')" />
			</template>
			<div class="flex min-w-0 flex-1 flex-col gap-3 overflow-auto p-4">
				<div class="flex items-end justify-between gap-3">
					<div class="flex flex-col gap-0.5">
						<span class="text-sm text-ink-gray-6">{{ __("Dec 2026") }}</span>
						<span
							class="text-2xl font-semibold tabular-nums text-ink-gray-9"
							data-figure
							>{{ last }}</span
						>
					</div>
					<!-- B: how a month reads, over the chart it redraws -->
					<div v-if="idea === 'B'" class="flex items-center gap-1" data-reads-buttons>
						<Tooltip
							v-for="s in segs"
							:key="s.value"
							:text="why_not(s.value) || EXAMPLE_OF[s.value]"
						>
							<Button
								size="sm"
								:variant="reads === s.value ? 'subtle' : 'ghost'"
								:class="
									reads === s.value ? '!bg-surface-gray-3 !text-ink-gray-9' : ''
								"
								:label="s.label"
								:disabled="s.disabled"
								:data-reads="s.value"
								@click="reads = s.value"
							/>
						</Tooltip>
					</div>
				</div>
				<ChartCard class="h-[300px] analytics-mock-chart">
					<LineChart
						:data="rows"
						x="month"
						y="value"
						:series-config="{ value: { label: E.label } }"
						:y-axis="{ format: fmt }"
					/>
				</ChartCard>
			</div>
			<aside
				class="flex w-[19rem] shrink-0 flex-col overflow-y-auto border-l border-outline-gray-1 px-4"
				data-panel
			>
				<Section :title="__('Source')" :can_add="false" :count="1">
					<Item
						:icon="E.source[1]"
						:label="E.source[0]"
						:removable="false"
						:active="open?.what === 'source'"
						data-source-item
						@open="open_source"
					/>
				</Section>
				<Section :title="__('Value')" :can_add="false" :count="1">
					<Item
						icon="lucide-sigma"
						:label="E.value"
						:removable="false"
						:active="open?.what === 'value'"
						data-value-item
						@open="open_value"
					/>
				</Section>
				<Section :title="__('Date')" :can_add="false" :count="1" :divider="idea === 'A'">
					<Item
						icon="lucide-calendar"
						:label="E.date"
						:value="idea === 'C' ? words[reads] : ''"
						:removable="false"
						:active="open?.what === 'date'"
						data-date-item
						@open="open_date"
					/>
				</Section>
				<Section
					v-if="idea === 'A'"
					:title="__('Each month')"
					:can_add="false"
					:count="1"
					:divider="false"
				>
					<Item
						:icon="ICONS[reads]"
						:label="words[reads]"
						:removable="false"
						:active="open?.what === 'reads'"
						data-reads-item
						@open="open_reads"
					/>
				</Section>
			</aside>
		</Page6>
		<PickerPopover
			v-if="open"
			:anchor="open.anchor"
			:opener="open.opener"
			width="anchor"
			:root="open.root"
			:current="open.current"
			@pick="picked"
			@close="open = null"
		/>
	</div>
</template>
