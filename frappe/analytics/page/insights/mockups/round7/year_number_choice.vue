<script setup>
// Choice 32 (ticket 194): a Number card's change against the same days a year before, in place of
// the period before. A club's dashboard of four cards (new members, members, tickets opened, open
// tickets), this month so far, 1 to 6 Dec 2026. The ideas differ in where a person switches it:
//   A  per card, on the chart's Chart tab: "Compare with", opened from the card's More menu
//   B  once for the dashboard, on its period: every card follows, and the bar says it once
//   C  per card, from the card's own More menu on the dashboard: "Compare with" and its two
//      choices, no page to open
// In each, the card keeps its lines: the signed change only, the days compared in its tooltip
// (S4). A card that compares with a year before says so at the end of its period line (A, C); in B
// the bar says it for every card.
import { computed, reactive, ref, watch } from "vue";
import { Button, Dropdown, TabButtons } from "frappe-ui";
import { BarChart, ChartCard } from "frappe-ui/charts";
import { translate as __ } from "@framework/ui/utils";

import ChartTypes from "../../builder_shell/chart_types.vue";
import Item from "../../builder_shell/item.vue";
import NumberCard from "../../builder_shell/number_card.vue";
import PanelTabs from "../../builder_shell/panel_tabs.vue";
import PickerPopover from "../../builder_shell/picker_popover.vue";
import Section from "../../builder_shell/section.vue";
import BarButton from "../../dashboard/bar_button.vue";
import Page6 from "../round6/page6.vue";
import { change, month_label } from "./run7.js";
import { MONTHS, SAMPLES } from "./sample7.js";

const props = defineProps({ idea: { type: String, required: true } });

// three sites' dashboards: this month so far (or today, for a level), the same days of the month
// before, and of the same month a year before
const SITES = {
	club: {
		title: "Club",
		source: ["Memberships", "lucide-id-card"],
		filter: "Plan: Any",
		chart: ["New members by Month", "New members", SAMPLES.members.moves],
		cards: [
			{ key: "new", title: "New members", value: 19, month: 17, year: 14, better: "Higher" },
			{
				key: "members",
				title: "Members",
				value: 2463,
				month: 2455,
				year: 2180,
				better: "Higher",
				level: true,
			},
			{
				key: "left",
				title: "Members who left",
				value: 6,
				month: 9,
				year: 5,
				better: "Lower",
			},
		],
	},
	desk: {
		title: "Help Desk",
		source: ["Tickets", "lucide-ticket"],
		filter: "Team: Any",
		chart: ["Tickets opened by Month", "Tickets opened", SAMPLES.tickets.moves],
		cards: [
			{ key: "opened", title: "Tickets opened", value: 52, month: 49, year: 47, better: "" },
			{
				key: "open",
				title: "Open tickets",
				value: 39,
				month: 44,
				year: 31,
				better: "Lower",
				level: true,
			},
			{
				key: "closed",
				title: "Tickets closed",
				value: 55,
				month: 50,
				year: 49,
				better: "Higher",
			},
		],
	},
	stock: {
		title: "Warehouse",
		source: ["Stock Moves", "lucide-arrow-left-right"],
		filter: "Item: Any",
		chart: ["Units shipped by Month", "Units shipped", SAMPLES.stock.yearly.now],
		cards: [
			{
				key: "shipped",
				title: "Units shipped",
				value: 96,
				month: 88,
				year: 81,
				better: "Higher",
			},
			{
				key: "on_hand",
				title: "Stock on hand",
				value: 1080,
				month: 1040,
				year: 920,
				better: "",
				level: true,
			},
			{
				key: "received",
				title: "Units received",
				value: 120,
				month: 140,
				year: 100,
				better: "",
			},
		],
	},
};
const SITE_TABS = [
	{ value: "club", label: __("A club") },
	{ value: "desk", label: __("A help desk") },
	{ value: "stock", label: __("A warehouse") },
];
const site = ref("club");
const S = computed(() => SITES[site.value]);
const CARDS = Object.values(SITES).flatMap((x) => x.cards);
const MONTH_DAYS = __("1–6 Nov 2026");
const YEAR_DAYS = __("1–6 Dec 2025");

// per card (A, C), or the dashboard's one (B)
const against = reactive(Object.fromEntries(CARDS.map((c) => [c.key, "month"])));
const all = ref("month");
const of = (c) => (props.idea === "B" ? all.value : against[c.key]);
function delta(c) {
	const year = of(c) === "year";
	const ch = change(c.value, year ? c.year : c.month, c.better);
	// a level is compared at the day's end: "vs 6 Nov 2026"
	const days = c.level
		? year
			? __("6 Dec 2025")
			: __("6 Nov 2026")
		: year
		? YEAR_DAYS
		: MONTH_DAYS;
	return { ...ch, caption: __("vs {0}", [days]) };
}
const subtitle = (c) => {
	const base = c.level ? __("Today") : __("This month");
	return props.idea !== "B" && of(c) === "year" ? __("{0} · vs a year before", [base]) : base;
};
const fmt = (v) => Number(v).toLocaleString("en-US");

// -- C: the card's own menu
const card_menu = (c) => [
	{
		group: __("Card"),
		options: [
			{ label: __("Open"), icon: "lucide-external-link" },
			{ label: __("Explore"), icon: "lucide-compass" },
			...(props.idea === "A"
				? [{ label: __("Edit chart"), icon: "lucide-pencil", onClick: () => edit(c) }]
				: []),
		],
	},
	// C: what its change is against, the current one ticked
	...(props.idea === "C"
		? [
				{
					group: __("Change against"),
					options: [
						["month", __("The period before")],
						["year", __("The same days a year before")],
					].map(([key, label]) => ({
						label,
						icon: against[c.key] === key ? "lucide-circle-dot" : "lucide-circle",
						onClick: () => (against[c.key] = key),
					})),
				},
		  ]
		: []),
	{
		group: "",
		options: [{ label: __("Remove from dashboard"), icon: "lucide-trash-2", theme: "red" }],
	},
];

// -- A: the chart's page, its Chart tab
const editing = ref(null);
const tab = ref("Chart");
function edit(c) {
	editing.value = c;
	tab.value = "Chart";
}
const open = ref(null);
const COMPARE_ITEMS = () => [
	{ key: "month", label: __("The period before"), icon: "lucide-arrow-left" },
	{ key: "year", label: __("The same days a year before"), icon: "lucide-calendar-sync" },
];
function open_compare(el) {
	open.value = {
		anchor: el?.closest?.("section")?.querySelector("[data-section-head]") || el,
		opener: el,
		root: { title: __("Compare with"), groups: [{ label: "", items: COMPARE_ITEMS() }] },
		current: [against[editing.value.key]],
	};
}
function picked({ item }) {
	if (editing.value) against[editing.value.key] = item.key;
}

// -- B: the dashboard's period, and what it compares with
const PERIOD_ROOT = () => ({
	title: __("Period"),
	groups: [
		{
			label: __("Period"),
			items: [
				{ key: "this_month", label: __("This month"), icon: "lucide-calendar" },
				...[__("Each card's period"), __("This year"), __("Last 12 months")].map(
					(label) => ({
						key: label,
						label,
						icon: "lucide-calendar",
						disabled: true,
						title: __("Only this month is drawn in this mockup."),
					})
				),
			],
		},
		{
			label: __("Each card's change is against"),
			items: COMPARE_ITEMS(),
		},
	],
});
function bar_pick({ item }) {
	if (item.key === "month" || item.key === "year") all.value = item.key;
}
const bar_label = computed(() =>
	all.value === "year" ? __("This month · vs a year before") : __("This month")
);
function reset() {
	CARDS.forEach((c) => (against[c.key] = "month"));
	all.value = "month";
	editing.value = null;
	open.value = null;
}
const chart_rows = computed(() =>
	MONTHS.map((m, i) => ({
		month: m.month ? month_label(m, { short: true }) : String(m.year),
		value: S.value.chart[2][i],
	}))
);
const page_title = computed(() => (editing.value ? __(editing.value.title) : __(S.value.title)));
watch(site, () => (editing.value = null));
</script>

<template>
	<div class="flex flex-col gap-2">
		<div class="flex flex-wrap items-center gap-x-4 gap-y-2">
			<div class="flex items-center gap-2">
				<span class="text-sm text-ink-gray-5">{{ __("Example") }}</span>
				<TabButtons v-model="site" :options="SITE_TABS" data-cases />
			</div>
			<span class="text-sm text-ink-gray-5">{{
				__("6 Dec 2026. Hover a change to see the days it is against.")
			}}</span>
			<Button
				variant="ghost"
				icon-left="lucide-rotate-ccw"
				:label="__('Start again')"
				data-reset
				@click="reset"
			/>
		</div>

		<Page6
			:title="page_title"
			:parent="editing ? __(S.title) : ''"
			:nav="editing ? 'Charts' : 'Dashboards'"
			:height="560"
			@back="editing = null"
		>
			<template #actions>
				<template v-if="!editing">
					<Button icon="lucide-refresh-cw" :aria-label="__('Refresh')" />
					<Button icon="lucide-ellipsis" :aria-label="__('More')" />
					<Button variant="solid" icon-left="lucide-pencil" :label="__('Edit')" />
				</template>
				<template v-else>
					<Button icon-left="lucide-layout-grid" :label="__('Add to Dashboard')" />
					<Button icon="lucide-ellipsis" :aria-label="__('More')" />
					<Button
						variant="solid"
						icon-left="lucide-save"
						:label="__('Save')"
						data-save
						@click="editing = null"
					/>
				</template>
			</template>

			<!-- ======================= the dashboard ======================= -->
			<div v-if="!editing" class="flex min-w-0 flex-1 flex-col gap-3 overflow-auto p-4">
				<div class="flex items-center gap-2">
					<BarButton
						v-if="idea === 'B'"
						:root="PERIOD_ROOT"
						:current="[all]"
						icon="lucide-calendar"
						:label="bar_label"
						:name="__('Period: {0}', [bar_label])"
						data-period
						@pick="bar_pick"
					/>
					<Button v-else icon-left="lucide-calendar" :label="__('This month')" />
					<Button
						icon-left="lucide-filter"
						icon-right="lucide-chevron-down"
						:label="__(S.filter)"
					/>
				</div>
				<div class="grid grid-cols-3 gap-3">
					<div
						v-for="c in S.cards"
						:key="c.key"
						class="relative h-[136px]"
						:data-card="c.key"
					>
						<NumberCard
							:title="__(c.title)"
							:subtitle="subtitle(c)"
							:figures="[{ value: c.value, type: 'number' }]"
							:delta="delta(c)"
						/>
						<div class="absolute right-2 top-2">
							<Dropdown :options="card_menu(c)" align="end">
								<Button
									variant="ghost"
									icon="lucide-ellipsis"
									:aria-label="__('More')"
									data-card-menu
								/>
							</Dropdown>
						</div>
					</div>
				</div>
				<ChartCard class="h-[250px] analytics-mock-chart">
					<BarChart
						:title="__(S.chart[0])"
						:subtitle="__('Last 12 months')"
						:data="chart_rows"
						x="month"
						y="value"
						:series-config="{ value: { label: __(S.chart[1]) } }"
						:y-axis="{ format: fmt }"
					/>
				</ChartCard>
			</div>

			<!-- ======================= A: the chart's page ======================= -->
			<template v-else>
				<div class="flex min-w-0 flex-1 flex-col gap-3 overflow-auto p-4">
					<p class="text-sm text-ink-gray-6">{{ __("This month") }}</p>
					<div class="h-[136px] w-80">
						<NumberCard
							:title="__(editing.title)"
							:subtitle="subtitle(editing)"
							:figures="[{ value: editing.value, type: 'number' }]"
							:delta="delta(editing)"
						/>
					</div>
				</div>
				<PanelTabs v-model="tab">
					<template #Data>
						<div class="flex flex-col px-4">
							<Section :title="__('Source')" :can_add="false" :count="1">
								<Item
									:icon="S.source[1]"
									:label="__(S.source[0])"
									:removable="false"
								/>
							</Section>
							<Section :title="__('Values')" :count="1">
								<Item icon="lucide-hash" :label="__(editing.title)" />
							</Section>
						</div>
					</template>
					<template #Chart>
						<div class="flex flex-col px-4">
							<Section :title="__('Type')" :can_add="false" :count="1">
								<ChartTypes
									value="Number"
									:types="['Bar', 'Row', 'Line', 'Area', 'Number', 'Table']"
								/>
							</Section>
							<Section :title="__('Change')" :can_add="false" :count="1">
								<Item
									icon="lucide-calendar-sync"
									:label="__('Compare with')"
									:value="
										against[editing.key] === 'year'
											? __('A year before')
											: __('The period before')
									"
									:removable="false"
									:active="Boolean(open)"
									data-compare-item
									@open="open_compare"
								/>
							</Section>
							<Section
								:title="__('Title')"
								:can_add="false"
								:count="1"
								:divider="false"
							>
								<Item
									icon="lucide-type"
									:label="__(editing.title)"
									:removable="false"
								/>
							</Section>
						</div>
					</template>
				</PanelTabs>
			</template>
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
