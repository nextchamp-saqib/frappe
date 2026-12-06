<script setup>
// Choice 31 (ticket 194): a year before, on a chart a person already has: each month beside the
// same month last year, or the change against it. A chart's page with its panel, three samples
// (units shipped from a stock ledger, new members, tickets opened). The ideas differ in where the
// person asks for it:
//   A  on the value: its own list gains "A year before" beside Change, and Change and % change
//      ask "against the month before, or a year before"
//   B  on the period: the date filter's list ends with "Compare with: a year before", as a shop's
//      or a web analytics' date range does
//   C  a chart option: the Chart tab's "Compare with" row
// The chart then reads the same in each: two lines, this year's and a dashed grey one a year
// before; or bars of the change; the table under it has a column for each.
import { computed, ref, watch } from "vue";
import { Button, TabButtons } from "frappe-ui";
import { BarChart, ChartCard, LineChart } from "frappe-ui/charts";
import { translate as __ } from "@framework/ui/utils";

import ChartTypes from "../../builder_shell/chart_types.vue";
import Item from "../../builder_shell/item.vue";
import PanelTabs from "../../builder_shell/panel_tabs.vue";
import PickerPopover from "../../builder_shell/picker_popover.vue";
import Section from "../../builder_shell/section.vue";
import Page6 from "../round6/page6.vue";
import { change_text, year_rows } from "./run7.js";
import { MONTHS, SAMPLES } from "./sample7.js";

const props = defineProps({ idea: { type: String, required: true } });

const SAMPLE_TABS = [
	{ value: "stock", label: __("Units shipped") },
	{ value: "members", label: __("New members") },
	{ value: "tickets", label: __("Tickets opened") },
];
const sample = ref("members");
const s = computed(() => SAMPLES[sample.value]);
const y = computed(() => s.value.yearly);
// none, beside (two lines), change (the % change against a year before)
const compare = ref("none");
const tab = ref("Data");
// the chart's type: the change draws as bars, the rest as a line, unless the person picks
const picked_type = ref(null);
const chart_type = computed(
	() => picked_type.value || (compare.value === "change" ? "Bar" : "Line")
);
watch(sample, () => {
	compare.value = "none";
	picked_type.value = null;
});

const rows = computed(() => year_rows(MONTHS, y.value.now, y.value.before, y.value.better));
const chart_rows = computed(() =>
	rows.value.map((r, i) => ({
		month: MONTHS[i].month === 0 ? String(MONTHS[i].year) : r.month,
		now: r.now,
		before: r.before,
		pct: r.change?.value ?? null,
	}))
);
const fmt = (v) => Number(v).toLocaleString("en-US");
const series = computed(() =>
	compare.value === "change" ? "pct" : compare.value === "beside" ? ["now", "before"] : "now"
);
// last year's line is grey and dashed; as bars, grey
const series_config = computed(() => ({
	pct: { label: CHANGE, format: pct },
	now: { label: __(y.value.name) },
	before: {
		label: BEFORE,
		color: "var(--ink-gray-4, #a3a3a3)",
		dashed: chart_type.value === "Line",
	},
}));
const table_rows = computed(() =>
	(chart_type.value === "Table" ? rows.value : rows.value.slice(-5)).slice().reverse()
);
const pct = (v) => `${v > 0 ? "+" : ""}${Number(v).toLocaleString("en-US")}%`;
const BEFORE = __("A year before");
const CHANGE = __("% change on a year before");
const subtitle = computed(() =>
	compare.value === "beside"
		? __("Last 12 months, beside the same months a year before")
		: compare.value === "change"
		? __("Last 12 months, against the same months a year before")
		: __("Last 12 months")
);

// -- one picker at a time
const open = ref(null);
function open_on(what, el, root, current = [], depth = 0) {
	open.value = {
		what,
		anchor: el?.closest?.("section")?.querySelector("[data-section-head]") || el,
		opener: el,
		root,
		current,
		depth,
	};
}
watch([sample, tab], () => (open.value = null));

const AGAINST = (kind) => ({
	title: kind === "pct" ? __("% change") : __("Change"),
	hints: "always",
	groups: [
		{
			label: __("Against"),
			items: [
				{ key: "month", label: __("The month before"), icon: "lucide-arrow-left" },
				{
					key: "year",
					label: __("A year before"),
					hint: __("same month"),
					icon: "lucide-calendar-sync",
				},
			],
		},
	],
});
// A: the value's own list
const OWN_LIST = () => ({
	title: y.value.name,
	hints: "always",
	groups: [
		{
			label: __("This value"),
			items: [
				{ key: "rename", label: __("Rename…"), icon: "lucide-pencil" },
				{ key: "where", label: __("Only where…"), icon: "lucide-filter" },
			],
		},
		{
			label: __("Add a column beside it"),
			items: [
				{
					key: "pct",
					label: __("% change"),
					icon: "lucide-percent",
					next: () => AGAINST("pct"),
				},
				{
					key: "chg",
					label: __("Change"),
					icon: "lucide-diff",
					next: () => AGAINST("chg"),
				},
				{
					key: "year",
					label: __("A year before"),
					hint: __("same month"),
					icon: "lucide-calendar-sync",
					disabled: compare.value === "beside",
					title: compare.value === "beside" ? __("Already beside it") : "",
				},
				{ key: "share", label: __("% of total"), icon: "lucide-chart-pie" },
				{ key: "run", label: __("Running total"), icon: "lucide-trending-up" },
			],
		},
	],
});
// B: the period's list
const PERIOD_LIST = () => ({
	title: __(s.value.date),
	hints: "always",
	groups: [
		{
			label: __("Period"),
			items: [
				{ key: "last_12", label: __("Last 12 months"), icon: "lucide-calendar" },
				...[__("This year"), __("Last 6 months"), __("Between two dates…")].map(
					(label) => ({
						key: label,
						label,
						icon: "lucide-calendar",
						disabled: true,
						title: __("Only the last 12 months are drawn in this mockup."),
					})
				),
			],
		},
		{
			label: __("Compare with"),
			items: COMPARE_ITEMS(),
		},
	],
});
const COMPARE_ITEMS = () => [
	{ key: "none", label: __("Nothing"), icon: "lucide-minus" },
	{
		key: "beside",
		label: __("A year before, beside it"),
		icon: "lucide-calendar-sync",
	},
	{
		key: "change",
		label: __("The change on a year before"),
		icon: "lucide-percent",
	},
];
// C: the Chart tab's row
const COMPARE_LIST = () => ({
	title: __("Compare with"),
	hints: "always",
	groups: [{ label: "", items: COMPARE_ITEMS() }],
});
function picked({ item, path }) {
	const what = open.value?.what;
	if (what === "own") {
		// "A year before" on the list itself; "a year before" one step into Change or % change
		const into = path?.length > 1 ? path[0].key : null;
		if (!into && item.key === "year") compare.value = "beside";
		else if (into && item.key === "year") compare.value = "change";
	} else if (what === "period" || what === "compare" || what === "compare_b") {
		if (["none", "beside", "change"].includes(item.key)) compare.value = item.key;
	}
}
const period_value = computed(() =>
	props.idea === "B" && compare.value !== "none"
		? { text: __("Last 12 months · vs last year"), short: __("vs last year"), more: 0 }
		: __("Last 12 months")
);
function reset() {
	compare.value = "none";
	picked_type.value = null;
	open.value = null;
}
const compare_value = computed(
	() =>
		({
			none: __("Nothing"),
			beside: __("A year before"),
			change: __("Change on it"),
		}[compare.value])
);
</script>

<template>
	<div class="flex flex-col gap-2">
		<div class="flex flex-wrap items-center gap-x-4 gap-y-2">
			<div class="flex items-center gap-2">
				<span class="text-sm text-ink-gray-5">{{ __("Example") }}</span>
				<TabButtons v-model="sample" :options="SAMPLE_TABS" data-cases />
			</div>
			<Button
				v-if="compare !== 'none'"
				variant="ghost"
				icon-left="lucide-rotate-ccw"
				:label="__('Start again')"
				data-reset
				@click="reset"
			/>
		</div>

		<Page6 :title="__('{0} by Month', [y.name])" nav="Charts" :height="700">
			<template #actions>
				<Button icon-left="lucide-layout-grid" :label="__('Add to Dashboard')" />
				<Button icon="lucide-refresh-cw" :aria-label="__('Refresh')" />
				<Button icon="lucide-ellipsis" :aria-label="__('More')" />
				<Button
					variant="solid"
					icon-left="lucide-save"
					:label="__('Save')"
					:disabled="compare === 'none'"
				/>
			</template>
			<div class="flex min-w-0 flex-1 flex-col gap-3 overflow-auto p-4">
				<p class="text-sm text-ink-gray-6">{{ subtitle }}</p>
				<ChartCard
					v-if="chart_type !== 'Table'"
					class="h-[300px] shrink-0 analytics-mock-chart"
					data-chart
				>
					<BarChart
						v-if="chart_type === 'Bar'"
						:data="chart_rows"
						x="month"
						:y="series"
						:series-config="series_config"
						:y-axis="{ format: compare === 'change' ? pct : fmt }"
					/>
					<LineChart
						v-else
						:data="chart_rows"
						x="month"
						:y="series"
						:series-config="series_config"
						:y-axis="{ format: compare === 'change' ? pct : fmt }"
					/>
				</ChartCard>
				<div class="rounded-4 border border-outline-gray-2 px-3 py-1 text-base" data-table>
					<div
						class="grid h-9 items-center text-sm font-medium text-ink-gray-5"
						:class="
							compare === 'beside'
								? 'grid-cols-[1fr_9rem_11rem_9rem]'
								: compare === 'change'
								? 'grid-cols-[1fr_9rem_14rem]'
								: 'grid-cols-[1fr_9rem]'
						"
					>
						<span>{{ __("Month") }}</span>
						<span class="text-right">{{ __(y.name) }}</span>
						<span v-if="compare === 'beside'" class="text-right">{{ BEFORE }}</span>
						<span v-if="compare === 'beside'" class="text-right">{{
							__("Change")
						}}</span>
						<span v-if="compare === 'change'" class="text-right">{{ CHANGE }}</span>
					</div>
					<div
						v-for="r in table_rows"
						:key="r.label"
						class="grid h-9 items-center border-t border-outline-gray-1 text-ink-gray-8"
						:class="
							compare === 'beside'
								? 'grid-cols-[1fr_9rem_11rem_9rem]'
								: compare === 'change'
								? 'grid-cols-[1fr_9rem_14rem]'
								: 'grid-cols-[1fr_9rem]'
						"
					>
						<span>{{ r.label }}</span>
						<span class="text-right tabular-nums">{{ fmt(r.now) }}</span>
						<span v-if="compare === 'beside'" class="text-right tabular-nums"
							>{{ fmt(r.before) }}
							<span class="text-sm text-ink-gray-5">{{
								__("in {0}", [r.before_label])
							}}</span></span
						>
						<span
							v-if="compare !== 'none'"
							class="text-right tabular-nums"
							:class="
								r.change?.tone === 'good'
									? 'text-ink-green-7'
									: r.change?.tone === 'bad'
									? 'text-ink-red-7'
									: 'text-ink-gray-7'
							"
							>{{ change_text(r.change) }}</span
						>
					</div>
				</div>
			</div>

			<PanelTabs v-model="tab">
				<template #Data>
					<div class="flex flex-col px-4">
						<Section :title="__('Source')" :can_add="false" :count="1">
							<Item :icon="s.source_icon" :label="__(s.source)" :removable="false" />
						</Section>
						<Section
							:title="__('Filters')"
							:count="idea === 'B' && compare !== 'none' ? 2 : 1"
						>
							<Item
								icon="lucide-calendar"
								:label="__(s.date)"
								:value="period_value"
								:active="open?.what === 'period'"
								data-period-item
								@open="
									(el) =>
										idea === 'B' &&
										open_on('period', el, PERIOD_LIST(), [compare], 0)
								"
							/>
							<Item
								v-if="idea === 'B' && compare !== 'none'"
								icon="lucide-calendar-sync"
								:label="__('Compare with')"
								:value="compare_value"
								:active="open?.what === 'compare_b'"
								data-compare-b-item
								@open="(el) => open_on('compare_b', el, COMPARE_LIST(), [compare])"
								@remove="compare = 'none'"
							/>
						</Section>
						<Section :title="__('Group By')" :count="1">
							<Item
								icon="lucide-calendar"
								:label="__(s.date)"
								:value="__('Month')"
							/>
						</Section>
						<Section :title="__('Values')" :count="compare === 'none' ? 1 : 2">
							<Item
								icon="lucide-hash"
								:label="__(y.name)"
								:value="s.key === 'stock' ? __('Sum') : __('Count')"
								:active="open?.what === 'own'"
								data-value-item
								@open="(el) => idea === 'A' && open_on('own', el, OWN_LIST())"
							/>
							<Item
								v-if="idea === 'A' && compare !== 'none'"
								:icon="
									compare === 'beside'
										? 'lucide-calendar-sync'
										: 'lucide-percent'
								"
								:label="compare === 'beside' ? BEFORE : __('% change')"
								:value="compare === 'beside' ? '' : __('vs last year')"
								data-year-item
								@remove="compare = 'none'"
							/>
						</Section>
					</div>
				</template>
				<template #Chart>
					<div class="flex flex-col px-4">
						<Section :title="__('Type')" :can_add="false" :count="1">
							<ChartTypes
								:value="chart_type"
								:types="['Bar', 'Line', 'Table']"
								:why_not="__('Not drawn in this mockup')"
								data-chart-types
								@pick="(t) => (picked_type = t)"
							/>
						</Section>
						<Section
							v-if="idea === 'C'"
							:title="__('Last year')"
							:can_add="false"
							:count="1"
						>
							<Item
								icon="lucide-calendar-sync"
								:label="__('Compare with')"
								:value="compare_value"
								:removable="false"
								:active="open?.what === 'compare'"
								data-compare-item
								@open="(el) => open_on('compare', el, COMPARE_LIST(), [compare])"
							/>
						</Section>
						<Section :title="__('Title')" :can_add="false" :count="1" :divider="false">
							<Item
								icon="lucide-type"
								:label="__('{0} by Month', [y.name])"
								:removable="false"
							/>
						</Section>
					</div>
				</template>
			</PanelTabs>
		</Page6>

		<PickerPopover
			v-if="open"
			:key="open.what + sample"
			:anchor="open.anchor"
			:opener="open.opener"
			width="anchor"
			:root="open.root"
			:current="open.current"
			:open_depth="open.depth"
			@pick="picked"
			@close="open = null"
		/>
	</div>
</template>
