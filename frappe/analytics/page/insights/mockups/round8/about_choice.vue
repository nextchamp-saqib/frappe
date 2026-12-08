<script setup>
// Choice 39 (ticket 229): where a chart's description lives. Today a caption above every chart
// and table says its range and dates, its currency and rate, and the period filter repeats it.
// The description waits behind a click; it shows the range and its dates, the Metric's own
// filters, the currency and its rate, and when the numbers were read. Shown unasked only when
// something is wrong now: a line in amber over the chart, a mark on a card.
//   A  an info button: by the page's title, and by a card's title on a dashboard
//   B  the period's name under the title is the click ("Last 12 months ⌄")
//   C  an About tab beside Data and Chart in the panel; on a dashboard, About in the card's menu
import { computed, ref } from "vue";
import { Button, Dialog, Dropdown, Popover, TabButtons, Tooltip } from "frappe-ui";
import { BarChart, ChartCard } from "frappe-ui/charts";
import { translate as __ } from "@framework/ui/utils";

import Item from "../../builder_shell/item.vue";
import Section from "../../builder_shell/section.vue";
import Page6 from "../round6/page6.vue";

const props = defineProps({ idea: { type: String, required: true } });

const PLACES = [
	{ value: "chart", label: __("Chart page") },
	{ value: "explore", label: __("Explore") },
	{ value: "card", label: __("Dashboard card") },
];
const place = ref("chart");
const wrong = ref(false);
const WRONG = [
	{ value: false, label: __("All well") },
	{ value: true, label: __("Something wrong") },
];

const M = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const SALES = [977, 1310, 1103, 986, 1180, 1244, 1092, 1301, 1210, 1388, 1296, 1420];
const TICKETS = [380, 402, 395, 410, 388, 420, 431, 405, 398, 415, 388, 412];
const rows = (vals) => M.map((month, i) => ({ month, value: vals[i] }));

// what the description says, line by line: a label and its words
const ABOUT = {
	sales: {
		title: __("Net sales by month"),
		lines: [
			[__("Period"), __("Last 12 months: 1 Dec 2025 – 30 Nov 2026")],
			[__("Metric"), __("Net Sales: paid and unpaid invoices, returns taken off")],
			[__("Currency"), __("In USD, at each day's rate")],
			[__("Read"), __("2 minutes ago")],
		],
		wrong: __("3 days have no USD rate: their sales are left out."),
		wrong_short: __("3 days left out"),
	},
	tickets: {
		title: __("Tickets opened by month"),
		lines: [
			[__("Period"), __("Last 12 months: 1 Dec 2025 – 30 Nov 2026")],
			[__("Metric"), __("Tickets Opened: not spam")],
			[__("Read"), __("2 minutes ago")],
		],
		wrong: __("Tickets could not be read just now: these are from 9:40."),
		wrong_short: __("From 9:40"),
	},
};
const A = ABOUT.sales;

// C: the panel's tabs
const tab = ref("Data");
const TABS = computed(() => ["Data", "Chart", ...(props.idea === "C" ? ["About"] : [])]);
// C on a card: About in its menu opens a dialog
const dialog = ref(null);
const card_menu = (about) => [
	{
		group: "",
		options: [
			{ label: __("Open"), icon: "lucide-external-link" },
			{ label: __("Explore"), icon: "lucide-compass" },
			...(props.idea === "C"
				? [
						{
							label: __("About"),
							icon: "lucide-info",
							onClick: () => (dialog.value = about),
						},
				  ]
				: []),
		],
	},
];
const fmt = (v) => Number(v).toLocaleString("en-US");
const title = computed(() => (place.value === "explore" ? __("Sales Invoice") : A.title));
</script>

<template>
	<div class="flex flex-col gap-2">
		<div class="flex flex-wrap items-center gap-x-4 gap-y-2">
			<div class="flex items-center gap-2">
				<span class="text-sm text-ink-gray-5">{{ __("Where") }}</span>
				<TabButtons v-model="place" :options="PLACES" data-cases />
			</div>
			<TabButtons v-model="wrong" :options="WRONG" data-wrong />
		</div>

		<!-- ============ the chart page, and Explore ============ -->
		<Page6
			v-if="place !== 'card'"
			:title="title"
			:parent="place === 'chart' ? __('Charts') : ''"
			:nav="place === 'chart' ? 'Charts' : 'Explore'"
			:height="540"
		>
			<template #badge>
				<!-- A: the info button by the title -->
				<Popover v-if="idea === 'A'" side="bottom" align="start">
					<template #trigger>
						<Button
							variant="ghost"
							icon="lucide-info"
							class="ml-1"
							:class="wrong ? '!text-ink-amber-6' : ''"
							:aria-label="__('About this chart')"
							data-about
						/>
					</template>
					<template #default>
						<dl
							class="grid w-[22rem] grid-cols-[5rem_1fr] gap-x-3 gap-y-2 p-1.5 text-p-sm"
							data-about-body
						>
							<template v-for="l in A.lines" :key="l[0]">
								<dt class="text-ink-gray-5">{{ l[0] }}</dt>
								<dd class="text-ink-gray-8">{{ l[1] }}</dd>
							</template>
							<template v-if="wrong">
								<dt class="text-ink-amber-6">{{ __("Left out") }}</dt>
								<dd class="text-ink-gray-8">{{ A.wrong }}</dd>
							</template>
						</dl>
					</template>
				</Popover>
			</template>
			<template #actions>
				<Button icon-left="lucide-layout-grid" :label="__('Add to Dashboard')" />
				<Button icon="lucide-ellipsis" :aria-label="__('More')" />
				<Button variant="solid" icon-left="lucide-save" :label="__('Save')" />
			</template>
			<div class="flex min-w-0 flex-1 flex-col gap-3 overflow-auto p-4">
				<!-- B: the period's name is the click -->
				<Popover v-if="idea === 'B'" side="bottom" align="start">
					<template #trigger>
						<button
							type="button"
							class="flex items-center gap-1 self-start rounded-3 text-sm text-ink-gray-5 hover:text-ink-gray-8"
							data-about
						>
							{{ __("Last 12 months") }}
							<span class="lucide-chevron-down size-3.5" aria-hidden="true" />
						</button>
					</template>
					<template #default>
						<dl
							class="grid w-[22rem] grid-cols-[5rem_1fr] gap-x-3 gap-y-2 p-1.5 text-p-sm"
							data-about-body
						>
							<template v-for="l in A.lines" :key="l[0]">
								<dt class="text-ink-gray-5">{{ l[0] }}</dt>
								<dd class="text-ink-gray-8">{{ l[1] }}</dd>
							</template>
							<template v-if="wrong">
								<dt class="text-ink-amber-6">{{ __("Left out") }}</dt>
								<dd class="text-ink-gray-8">{{ A.wrong }}</dd>
							</template>
						</dl>
					</template>
				</Popover>
				<!-- what is wrong now, unasked, in every idea -->
				<div
					v-if="wrong"
					class="flex items-center gap-2 rounded-4 bg-surface-amber-1 px-3 py-2 text-p-sm text-ink-amber-7"
					role="status"
					data-wrong-line
				>
					<span class="lucide-triangle-alert size-4 shrink-0" aria-hidden="true" />
					{{ A.wrong }}
				</div>
				<ChartCard class="h-[300px] analytics-mock-chart">
					<BarChart
						:data="rows(SALES)"
						x="month"
						y="value"
						:series-config="{ value: { label: __('Net Sales') } }"
						:y-axis="{ format: (v) => '$ ' + fmt(v) + ' K' }"
					/>
				</ChartCard>
				<div class="flex flex-col rounded-4 border border-outline-gray-1 text-base">
					<div
						class="flex h-9 items-center justify-between border-b border-outline-gray-1 px-3 text-sm text-ink-gray-5"
					>
						<span>{{ __("Month") }}</span
						><span>{{ __("Net Sales") }}</span>
					</div>
					<div
						v-for="(v, i) in SALES.slice(0, 3)"
						:key="i"
						class="flex h-9 items-center justify-between border-b border-outline-gray-1 px-3 text-ink-gray-8 last:border-b-0"
					>
						<span>{{ M[i] }} 2026</span
						><span class="tabular-nums">$ {{ fmt(v * 1000) }}</span>
					</div>
				</div>
			</div>
			<aside
				class="flex w-[19rem] shrink-0 flex-col border-l border-outline-gray-1"
				data-panel
			>
				<div
					class="flex h-10 shrink-0 items-end gap-4 border-b border-outline-gray-1 px-4"
					role="tablist"
				>
					<button
						v-for="t in TABS"
						:key="t"
						type="button"
						role="tab"
						:aria-selected="tab === t"
						class="flex items-center gap-1 pb-2 text-base"
						:class="
							tab === t
								? 'border-b-2 border-ink-gray-9 font-medium text-ink-gray-9'
								: 'text-ink-gray-5 hover:text-ink-gray-8'
						"
						:data-tab="t"
						@click="tab = t"
					>
						{{ __(t) }}
						<span
							v-if="t === 'About' && wrong"
							class="size-1.5 rounded-full bg-surface-amber-3"
							aria-hidden="true"
						/>
					</button>
				</div>
				<div class="flex min-h-0 flex-1 flex-col overflow-y-auto px-4">
					<template v-if="tab === 'About'">
						<dl class="flex flex-col gap-3 py-3 text-p-sm" data-about-body>
							<div v-for="l in A.lines" :key="l[0]" class="flex flex-col gap-0.5">
								<dt class="text-sm font-semibold text-ink-gray-8">{{ l[0] }}</dt>
								<dd class="text-ink-gray-7">{{ l[1] }}</dd>
							</div>
							<div v-if="wrong" class="flex flex-col gap-0.5">
								<dt class="text-sm font-semibold text-ink-amber-6">
									{{ __("Left out") }}
								</dt>
								<dd class="text-ink-gray-7">{{ A.wrong }}</dd>
							</div>
						</dl>
					</template>
					<template v-else>
						<Section :title="__('Source')" :can_add="false" :count="1">
							<Item
								icon="lucide-file-text"
								:label="__('Sales Invoice')"
								:removable="false"
							/>
						</Section>
						<Section :title="__('Filters')" :count="1">
							<Item
								icon="lucide-calendar"
								:label="__('Posting Date')"
								:value="__('Last 12 months')"
							/>
						</Section>
						<Section :title="__('Group By')" :count="1">
							<Item
								icon="lucide-calendar"
								:label="__('Posting Date')"
								:value="__('Month')"
							/>
						</Section>
						<Section :title="__('Values')" :count="1" :divider="false">
							<Item icon="lucide-circle-check" :label="__('Net Sales')" />
						</Section>
					</template>
				</div>
			</aside>
		</Page6>

		<!-- ============ a dashboard's cards ============ -->
		<Page6
			v-else
			:title="__('Selling at a Glance')"
			:parent="__('Dashboards')"
			nav="Dashboards"
			:height="460"
		>
			<template #actions>
				<Button icon="lucide-refresh-cw" :aria-label="__('Refresh')" />
				<Button variant="solid" icon-left="lucide-pencil" :label="__('Edit')" />
			</template>
			<div class="grid min-w-0 flex-1 grid-cols-2 gap-3 overflow-auto p-4">
				<div
					v-for="(card, k) in [
						{ about: ABOUT.sales, vals: SALES, label: __('Net Sales') },
						{ about: ABOUT.tickets, vals: TICKETS, label: __('Tickets Opened') },
					]"
					:key="k"
					class="flex h-[360px] flex-col rounded-4 border border-outline-gray-1 p-3"
					:data-card="k"
				>
					<div class="flex items-center gap-1.5">
						<span class="truncate text-base font-medium text-ink-gray-8">{{
							card.about.title
						}}</span>
						<!-- A: the info button by the card's title -->
						<Popover v-if="idea === 'A'" side="bottom" align="start">
							<template #trigger>
								<Button
									variant="ghost"
									size="sm"
									icon="lucide-info"
									:class="wrong && k === 0 ? '!text-ink-amber-6' : ''"
									:aria-label="__('About this chart')"
									data-about
								/>
							</template>
							<template #default>
								<dl
									class="grid w-[22rem] grid-cols-[5rem_1fr] gap-x-3 gap-y-2 p-1.5 text-p-sm"
									data-about-body
								>
									<template v-for="l in card.about.lines" :key="l[0]">
										<dt class="text-ink-gray-5">{{ l[0] }}</dt>
										<dd class="text-ink-gray-8">{{ l[1] }}</dd>
									</template>
									<template v-if="wrong && k === 0">
										<dt class="text-ink-amber-6">{{ __("Left out") }}</dt>
										<dd class="text-ink-gray-8">{{ card.about.wrong }}</dd>
									</template>
								</dl>
							</template>
						</Popover>
						<!-- what is wrong, unasked: a short amber mark, its whole sentence on hover -->
						<Tooltip v-if="wrong && k === 0 && idea !== 'A'" :text="card.about.wrong">
							<span
								class="flex items-center gap-1 text-sm text-ink-amber-6"
								data-wrong-mark
							>
								<span
									class="lucide-triangle-alert size-3.5"
									aria-hidden="true"
								/>{{ card.about.wrong_short }}
							</span>
						</Tooltip>
						<span class="flex-1" />
						<Dropdown :options="card_menu(card.about)" align="end">
							<Button
								variant="ghost"
								size="sm"
								icon="lucide-ellipsis"
								:aria-label="__('More')"
								data-card-menu
							/>
						</Dropdown>
					</div>
					<!-- B: the period's name is the click -->
					<Popover v-if="idea === 'B'" side="bottom" align="start">
						<template #trigger>
							<button
								type="button"
								class="flex items-center gap-1 self-start text-sm text-ink-gray-5 hover:text-ink-gray-8"
								data-about
							>
								{{ __("Last 12 months") }}
								<span class="lucide-chevron-down size-3.5" aria-hidden="true" />
							</button>
						</template>
						<template #default>
							<dl
								class="grid w-[22rem] grid-cols-[5rem_1fr] gap-x-3 gap-y-2 p-1.5 text-p-sm"
								data-about-body
							>
								<template v-for="l in card.about.lines" :key="l[0]">
									<dt class="text-ink-gray-5">{{ l[0] }}</dt>
									<dd class="text-ink-gray-8">{{ l[1] }}</dd>
								</template>
							</dl>
						</template>
					</Popover>
					<span
						v-if="wrong && k === 0 && idea === 'A'"
						class="flex items-center gap-1 text-sm text-ink-amber-6"
						data-wrong-mark
					>
						<span class="lucide-triangle-alert size-3.5" aria-hidden="true" />{{
							card.about.wrong_short
						}}
					</span>
					<div class="min-h-0 flex-1 analytics-mock-chart">
						<BarChart
							:data="rows(card.vals)"
							x="month"
							y="value"
							:series-config="{ value: { label: card.label } }"
							:y-axis="{ format: fmt }"
						/>
					</div>
				</div>
			</div>
		</Page6>

		<Dialog
			:open="Boolean(dialog)"
			size="md"
			:title="dialog?.title || ''"
			@update:open="(v) => v || (dialog = null)"
		>
			<dl
				v-if="dialog"
				class="grid grid-cols-[5rem_1fr] gap-x-3 gap-y-2 text-p-sm"
				data-about-body
			>
				<template v-for="l in dialog.lines" :key="l[0]">
					<dt class="text-ink-gray-5">{{ l[0] }}</dt>
					<dd class="text-ink-gray-8">{{ l[1] }}</dd>
				</template>
				<template v-if="wrong && dialog.title === ABOUT.sales.title">
					<dt class="text-ink-amber-6">{{ __("Left out") }}</dt>
					<dd class="text-ink-gray-8">{{ dialog.wrong }}</dd>
				</template>
			</dl>
		</Dialog>
	</div>
</template>
