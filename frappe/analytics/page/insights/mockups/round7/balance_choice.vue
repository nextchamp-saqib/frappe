<script setup>
// Choice 30 (ticket 194): saying once, on the Metric, that a number is a level (stock on hand,
// members, open tickets): each month shows everything up to its end, not what happened in it.
// Three samples: a stock ledger (one date), memberships and tickets (a start and an end date: "open
// at month end", which is opened so far less closed so far). The ideas differ in where the Metric
// page says it:
//   A  a row of its own under Date, "Each month shows"; open at month end is a formula of two
//      "so far" parts, which the person writes
//   B  the kind of number first, three cards with everyday examples; "open at a date" asks a
//      start and an end date, and the formula is never seen
//   C  inside the Date row's own list; "open between two dates" is one more way there
// Where it is picked, on a chart, and what it refuses are the same in each idea.
import { computed, ref, watch } from "vue";
import { Button, TabButtons } from "frappe-ui";
import { BarChart, ChartCard, LineChart } from "frappe-ui/charts";
import { translate as __ } from "@framework/ui/utils";

import Item from "../../builder_shell/item.vue";
import PickerPopover from "../../builder_shell/picker_popover.vue";
import Section from "../../builder_shell/section.vue";
import Page6 from "../round6/page6.vue";
import { month_label, running } from "./run7.js";
import { MONTHS, SAMPLE_TABS, SAMPLES } from "./sample7.js";

const props = defineProps({ idea: { type: String, required: true } });

const CASES = [
	{ value: "define", label: __("On the Metric page") },
	{ value: "pick", label: __("Picking it") },
	{ value: "chart", label: __("On a chart") },
	{ value: "cannot", label: __("What it cannot do") },
];
const place = ref("define");
const sample = ref("stock");
const s = computed(() => SAMPLES[sample.value]);
const two_dates = computed(() => Boolean(s.value.end_date));

// the Metric as its maker set it: what happened in each month, a level, or what is open (a
// start and an end date)
const reads = ref("level");
const start_reads = () => (SAMPLES[sample.value].end_date ? "open" : "level");
watch(sample, () => (reads.value = start_reads()));
const level = computed(() => reads.value !== "flow");
const span = computed(() => reads.value === "open");

const fmt = (v) => Number(v).toLocaleString("en-US");
const rows = computed(() =>
	MONTHS.map((m, i) => ({
		month: m.month ? month_label(m, { short: true }) : String(m.year),
		value: !level.value
			? s.value.moves[i]
			: two_dates.value && !span.value
			? started_so_far.value[i]
			: s.value.balance[i],
	}))
);
const last = computed(() => rows.value.at(-1).value);
const AT_END = __("at month end");
const subtitle = computed(() =>
	level.value
		? __("At the end of {0}", [month_label(MONTHS.at(-1))])
		: month_label(MONTHS.at(-1))
);
const started_so_far = computed(() => running(s.value.moves));
const name = computed(() =>
	!level.value
		? s.value.flow
		: two_dates.value && !span.value
		? __("{0} so far", [s.value.started])
		: s.value.metric
);

// -- one picker at a time
const open = ref(null);
function open_on(what, el, root, current = [], width = "anchor") {
	open.value = {
		what,
		anchor: el?.closest?.("section")?.querySelector("[data-section-head]") || el,
		opener: el,
		root,
		current,
		width,
	};
}
watch([place, sample], () => (open.value = null));

const READS = () => ({
	title: __("Each month shows"),
	hints: "always",
	groups: [
		{
			label: "",
			items: [
				{
					key: "flow",
					label: __("In the month"),
					hint: __("like sales"),
					icon: "lucide-calendar-range",
				},
				{
					key: "level",
					label: __("At month end"),
					hint: __("like stock"),
					icon: "lucide-layers",
				},
			],
		},
	],
});
// C: the Date row's list: the dates, how each month reads, and open between two dates
const DATE_LIST = () => ({
	title: __("Date"),
	hints: "always",
	groups: [
		{
			label: __("Date"),
			items: [
				{ key: "date", label: __(s.value.date), icon: "lucide-calendar" },
				{ key: "created", label: __("Created On"), icon: "lucide-calendar" },
			],
		},
		{
			label: __("Each month shows"),
			items: [
				{
					key: "flow",
					label: __("In the month"),
					hint: __("like sales"),
					icon: "lucide-calendar-range",
				},
				{
					key: "level",
					label: __("At month end"),
					hint: __("like stock"),
					icon: "lucide-layers",
				},
				{
					key: "open",
					label: __("Open at month end"),
					hint: two_dates.value ? __("two dates") : __("needs two dates"),
					icon: "lucide-calendar-clock",
					disabled: !two_dates.value,
					title: two_dates.value
						? ""
						: __("{0} has one date: nothing in it starts and ends.", [s.value.source]),
					next: two_dates.value ? () => SPAN_LIST() : undefined,
				},
			],
		},
	],
});
// C: open at its end asks when each thing starts and when it ends
const SPAN_LIST = () => ({
	title: __("Open at month end"),
	hints: "always",
	groups: [
		{
			label: __("Starts on, ends on"),
			items: [
				{
					key: "open",
					label: __("{0} to {1}", [s.value.date, s.value.end_date]),
					icon: "lucide-calendar-clock",
				},
				{
					key: "open2",
					label: __("Created On to {0}", [s.value.end_date]),
					icon: "lucide-calendar-clock",
				},
			],
		},
	],
});
function picked({ item }) {
	const what = open.value?.what;
	if (what === "reads" || what === "date") {
		if (["flow", "level", "open"].includes(item.key)) reads.value = item.key;
		if (item.key === "open2") reads.value = "open";
	}
	if (what === "value" && item.metric) {
		chosen.value = item.metric;
		chosen_flow.value = Boolean(item.flow);
	}
}

// -- B: the kind of number, picked by its examples
const KINDS = computed(() => [
	{
		key: "flow",
		title: __("What happens in a month"),
		example: __("Sales, sign-ups"),
		icon: "lucide-calendar-range",
	},
	{
		key: "level",
		title: __("A level at each month's end"),
		example: __("Stock on hand, a balance"),
		icon: "lucide-layers",
	},
	{
		key: "open",
		title: __("What is open at each month's end"),
		example: __("Members, open tickets"),
		icon: "lucide-calendar-clock",
	},
]);
function set_kind(k) {
	// a stock ledger has one date: what is open needs a start and an end, so the members' example
	if (k === "open" && !two_dates.value) sample.value = "members";
	else reads.value = k;
}

// -- Explore: the value as it is picked, and what a level refuses
const chosen = ref("stock");
// the flow beside it ("Stock moved") was picked: read in each month
const chosen_flow = ref(false);
watch(place, () => {
	chosen.value = sample.value;
	chosen_flow.value = false;
});
const VALUES_LIST = () => ({
	title: __("Values"),
	placeholder: __("Search the values…"),
	hints: "always",
	groups: [
		{
			label: __("Metrics"),
			items: [picked_s.value].flatMap((x) => [
				{
					key: x.key,
					metric: x.key,
					label: __(x.metric),
					hint: AT_END,
					icon: "lucide-circle-check",
				},
				{
					key: x.key + ":flow",
					metric: x.key,
					flow: true,
					label: __(x.flow),
					hint: __("in each month"),
					icon: "lucide-circle-check",
				},
			]),
		},
	],
});
const picked_s = computed(() => SAMPLES[chosen.value]);
const OWN_LIST = () => ({
	title: picked_s.value.metric,
	hints: "always",
	groups: [
		{
			label: __("This value"),
			items: [
				{ key: "change", label: __("Change the value…"), icon: "lucide-replace" },
				{ key: "rename", label: __("Rename…"), icon: "lucide-pencil" },
			],
		},
		{
			label: __("Add a column beside it"),
			items: [
				{ key: "pct", label: __("% change"), icon: "lucide-percent" },
				{ key: "chg", label: __("Change"), icon: "lucide-diff" },
				{ key: "share", label: __("% of total"), icon: "lucide-chart-pie" },
				{
					key: "run",
					label: __("Running total"),
					icon: "lucide-trending-up",
					disabled: !chosen_flow.value,
					hint: chosen_flow.value ? "" : __("already runs"),
					title: chosen_flow.value
						? ""
						: __("{0} is read at month end: it already counts everything before.", [
								picked_s.value.metric,
						  ]),
				},
			],
		},
	],
});
const FILTER_LIST = () => ({
	title: __("Filters"),
	placeholder: __("Filter by…"),
	hints: "always",
	groups: [
		{
			label: __(picked_s.value.source),
			items: [
				{
					key: "date",
					label: __(picked_s.value.date),
					icon: "lucide-calendar",
					disabled: !chosen_flow.value,
					hint: chosen_flow.value ? "" : __("use the period"),
					title: chosen_flow.value
						? ""
						: __(
								"{0} counts every row up to each month's end, so its date is not filtered: pick the period above the chart instead.",
								[picked_s.value.metric]
						  ),
				},
				...(picked_s.value.end_date
					? [
							{
								key: "end",
								label: __(picked_s.value.end_date),
								icon: "lucide-calendar",
								disabled: !chosen_flow.value,
								hint: chosen_flow.value ? "" : __("use the period"),
								title: chosen_flow.value
									? ""
									: __(
											"{0} counts every row up to each month's end, so its date is not filtered: pick the period above the chart instead.",
											[picked_s.value.metric]
									  ),
							},
					  ]
					: []),
				{ key: "f1", label: __(picked_s.value.rows[0][1]), icon: "lucide-type" },
				{ key: "f2", label: __(picked_s.value.rows[0][2]), icon: "lucide-type" },
			],
		},
	],
});
const picked_rows = computed(() =>
	MONTHS.map((m, i) => ({
		month: m.month ? month_label(m, { short: true }) : String(m.year),
		value: chosen_flow.value ? picked_s.value.moves[i] : picked_s.value.balance[i],
	}))
);
const picked_name = computed(() =>
	chosen_flow.value ? picked_s.value.flow : picked_s.value.metric
);
</script>

<template>
	<div class="flex flex-col gap-2">
		<div class="flex flex-wrap items-center gap-x-4 gap-y-2">
			<div class="max-w-full self-start overflow-x-auto">
				<TabButtons v-model="place" :options="CASES" data-cases />
			</div>
			<div v-if="place === 'define'" class="flex items-center gap-2">
				<span class="text-sm text-ink-gray-5">{{ __("Example") }}</span>
				<TabButtons v-model="sample" :options="SAMPLE_TABS" data-samples />
			</div>
		</div>

		<!-- ======================= the Metric page ======================= -->
		<Page6 v-if="place === 'define'" :title="__(name)" nav="Metrics" :height="740">
			<template #actions>
				<Button icon-left="lucide-compass" :label="__('Explore')" />
				<Button icon-left="lucide-layout-grid" :label="__('Add to Dashboard')" />
				<Button icon="lucide-ellipsis" :aria-label="__('More')" />
				<Button variant="solid" icon-left="lucide-save" :label="__('Save')" />
			</template>
			<div class="flex min-w-0 flex-1 flex-col gap-3 overflow-auto p-4">
				<div
					class="flex w-80 flex-col gap-0.5 rounded-4 border border-outline-gray-2 px-4 py-3"
					data-metric-figure
				>
					<span class="text-sm text-ink-gray-6">{{ __(name) }}</span>
					<span class="text-sm text-ink-gray-5">{{ subtitle }}</span>
					<span class="mt-1 text-2xl font-semibold text-ink-gray-9 tabular-nums">{{
						fmt(last)
					}}</span>
				</div>
				<ChartCard class="h-[280px] analytics-mock-chart">
					<LineChart
						v-if="level"
						:title="__('By month')"
						:subtitle="__('At each month\'s end: everything up to that day')"
						:data="rows"
						x="month"
						y="value"
						:series-config="{ value: { label: __(name) } }"
						:y-axis="{ format: fmt }"
					/>
					<BarChart
						v-else
						:title="__('By month')"
						:subtitle="__('In each month: what happened in it')"
						:data="rows"
						x="month"
						y="value"
						:series-config="{ value: { label: __(name) } }"
						:y-axis="{ format: fmt }"
					/>
				</ChartCard>
				<div class="rounded-4 border border-outline-gray-2 px-3 py-1 text-base">
					<div
						v-for="(r, k) in s.rows"
						:key="k"
						class="grid h-9 grid-cols-[9rem_1fr_9rem] items-center border-outline-gray-1"
						:class="
							k === 0
								? 'text-sm font-medium text-ink-gray-5'
								: 'border-t text-ink-gray-8'
						"
					>
						<span>{{ r[0] }}</span
						><span>{{ r[1] }}</span
						><span class="text-right tabular-nums">{{ r[2] }}</span>
					</div>
				</div>
			</div>

			<aside
				class="flex w-[19rem] shrink-0 flex-col overflow-y-auto border-l border-outline-gray-1 px-4"
				data-panel
			>
				<!-- B: the kind of number, first -->
				<Section
					v-if="idea === 'B'"
					:title="__('What it counts')"
					:can_add="false"
					:count="1"
				>
					<div class="flex flex-col gap-1.5" role="radiogroup" data-kinds>
						<button
							v-for="k in KINDS"
							:key="k.key"
							type="button"
							role="radio"
							:aria-checked="reads === k.key"
							class="flex items-start gap-2 rounded-4 border px-2.5 py-2 text-left outline-none focus-visible:ring-2 focus-visible:ring-outline-gray-3"
							:class="
								reads === k.key
									? 'border-outline-gray-5 bg-surface-gray-1'
									: 'border-outline-gray-2 hover:bg-surface-gray-1'
							"
							:data-kind="k.key"
							@click="set_kind(k.key)"
						>
							<span
								:class="k.icon"
								class="mt-0.5 size-4 shrink-0 text-ink-gray-6"
								aria-hidden="true"
							/>
							<span class="flex min-w-0 flex-col">
								<span class="text-base text-ink-gray-8">{{ k.title }}</span>
								<span class="text-sm text-ink-gray-5">{{ k.example }}</span>
							</span>
						</button>
					</div>
				</Section>

				<!-- A on two dates: a formula of two "so far" parts -->
				<template v-if="idea === 'A' && span">
					<Section :title="__('Formula')" :can_add="false" :count="1">
						<Item
							icon="lucide-square-function"
							:label="__('{0} so far − {1} so far', [s.started, s.ended])"
							:removable="false"
						/>
					</Section>
					<Section :title="__('Parts')" :count="2">
						<Item
							icon="lucide-circle-check"
							:label="__('{0} so far', [s.started])"
							:value="__(s.date)"
							:removable="false"
						/>
						<Item
							icon="lucide-circle-check"
							:label="__('{0} so far', [s.ended])"
							:value="__(s.end_date)"
							:removable="false"
						/>
						<p class="text-p-sm text-ink-gray-5">
							{{
								__(
									"Each part counts {0} up to each month's end, by its own date.",
									[__(s.source).toLowerCase()]
								)
							}}
						</p>
					</Section>
				</template>
				<template v-else>
					<Section :title="__('Source')" :can_add="false" :count="1">
						<Item :icon="s.source_icon" :label="__(s.source)" :removable="false" />
					</Section>
					<Section
						:title="__('Filters')"
						:count="0"
						:empty="__('All {0}', [__(s.source).toLowerCase()])"
					/>
					<Section :title="__('Value')" :can_add="false" :count="1">
						<Item icon="lucide-sigma" :label="__(s.value)" :removable="false" />
					</Section>
					<!-- B and C on two dates: when each thing starts and ends -->
					<Section
						v-if="span && idea === 'B'"
						:title="__('Dates')"
						:can_add="false"
						:count="2"
					>
						<Item
							icon="lucide-calendar"
							:label="__('Starts on')"
							:value="__(s.date)"
							:removable="false"
						/>
						<Item
							icon="lucide-calendar"
							:label="__('Ends on')"
							:value="__(s.end_date)"
							:removable="false"
						/>
						<p class="text-p-sm text-ink-gray-5">
							{{ __("Each month shows how many had started and not yet ended.") }}
						</p>
					</Section>
					<Section v-else :title="__('Date')" :can_add="false" :count="1">
						<Item
							icon="lucide-calendar"
							:label="
								idea === 'C' && span
									? __('{0} to {1}', [s.started, s.ended])
									: __(s.date)
							"
							:value="
								idea !== 'C'
									? __('by month')
									: !level
									? __('by month')
									: span
									? __('at month end')
									: __('at month end')
							"
							:removable="false"
							:active="open?.what === 'date'"
							data-date-item
							@open="
								(el) => idea === 'C' && open_on('date', el, DATE_LIST(), [reads])
							"
						/>
					</Section>
					<!-- A: its own row -->
					<Section
						v-if="idea === 'A'"
						:title="__('Each month shows')"
						:can_add="false"
						:count="1"
					>
						<Item
							:icon="level ? 'lucide-layers' : 'lucide-calendar-range'"
							:label="level ? __('At month end') : __('In the month')"
							:removable="false"
							:active="open?.what === 'reads'"
							data-reads-item
							@open="(el) => open_on('reads', el, READS(), [reads])"
						/>
					</Section>
				</template>
				<Section :title="__('Description')" :can_add="false" :count="1" :divider="false">
					<p class="text-p-sm text-ink-gray-7">
						{{
							level
								? __("{0} at the end of each month: everything up to that day.", [
										__(name),
								  ])
								: __("{0} in each month.", [__(s.flow)])
						}}
					</p>
				</Section>
			</aside>
		</Page6>

		<!-- ============== Explore: picking it, and what it refuses ============== -->
		<Page6
			v-else-if="place === 'pick' || place === 'cannot'"
			:title="__('Explore')"
			nav="Explore"
			:height="600"
		>
			<template #actions>
				<Button icon-left="lucide-layout-grid" :label="__('Add to Dashboard')" />
				<Button icon="lucide-ellipsis" :aria-label="__('More')" />
				<Button variant="solid" icon-left="lucide-save" :label="__('Save')" disabled />
			</template>
			<div class="flex min-w-0 flex-1 flex-col gap-3 overflow-auto p-4">
				<p class="text-sm text-ink-gray-6">{{ __("Last 12 months") }}</p>
				<ChartCard class="h-[300px] analytics-mock-chart">
					<LineChart
						:data="picked_rows"
						x="month"
						y="value"
						:series-config="{ value: { label: __(picked_name) } }"
						:y-axis="{ format: fmt }"
					/>
				</ChartCard>
				<p class="text-p-sm text-ink-gray-6">
					{{
						chosen_flow
							? __("Each month shows {0} in it.", [__(picked_name).toLowerCase()])
							: __("Each month shows {0} at its end: everything up to that day.", [
									__(picked_name).toLowerCase(),
							  ])
					}}
				</p>
			</div>
			<aside
				class="flex w-[19rem] shrink-0 flex-col overflow-y-auto border-l border-outline-gray-1 px-4"
				data-panel
			>
				<Section :title="__('Source')" :can_add="false" :count="1">
					<Item
						:icon="picked_s.source_icon"
						:label="__(picked_s.source)"
						:removable="false"
					/>
				</Section>
				<Section
					:title="__('Filters')"
					:count="0"
					:empty="__('Last 12 months')"
					:adding="open?.what === 'filter'"
					@add="(e) => open_on('filter', e.opener, FILTER_LIST())"
				/>
				<Section :title="__('Group By')" :count="1">
					<Item icon="lucide-calendar" :label="__(picked_s.date)" :value="__('Month')" />
				</Section>
				<Section
					:title="__('Values')"
					:count="1"
					:adding="open?.what === 'value'"
					@add="(e) => open_on('value', e.opener, VALUES_LIST())"
				>
					<Item
						icon="lucide-circle-check"
						:label="__(picked_name)"
						:value="chosen_flow ? __('in each month') : AT_END"
						:active="open?.what === 'own'"
						data-value-item
						@open="(el) => open_on('own', el, OWN_LIST())"
					/>
				</Section>
			</aside>
		</Page6>

		<!-- ======================= on a chart ======================= -->
		<div
			v-else
			class="flex flex-col gap-3 rounded-5 border border-outline-gray-2 bg-surface-base p-4"
			data-frame
		>
			<div class="grid grid-cols-2 gap-3">
				<ChartCard
					v-for="x in [SAMPLES.stock, SAMPLES.tickets]"
					:key="x.key"
					class="h-[300px] analytics-mock-chart"
				>
					<LineChart
						:title="__(x.metric)"
						:subtitle="__('Last 12 months · at each month\'s end')"
						:data="
							MONTHS.map((m, i) => ({
								month: m.month ? month_label(m, { short: true }) : String(m.year),
								value: x.balance[i],
							}))
						"
						x="month"
						y="value"
						:series-config="{ value: { label: __(x.metric) } }"
						:y-axis="{ format: fmt }"
					/>
				</ChartCard>
			</div>
		</div>

		<PickerPopover
			v-if="open"
			:key="open.what + sample"
			:anchor="open.anchor"
			:opener="open.opener"
			:width="open.width"
			:root="open.root"
			:current="open.current"
			@pick="picked"
			@close="open = null"
		/>
	</div>
</template>
