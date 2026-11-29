<script setup>
// Choice 14: the dashboard's bar (spec part 9), on UR40 and DK18. Kaveri Traders' receivables:
// the period, "Show by" (week or month) and one customer reach four cards. Billed reads Sales
// Invoice's Customer, Received reads Payment Entry's Party (when its type is Customer);
// Outstanding by age is a breakdown, so no interval reaches it; Purchases has no field
// that links to Customer, so the customer does not reach it. Each idea says so its own way.
//   A  a row of buttons; a card names what it skipped in its subtitle, the reason in a tooltip
//   B  the bar is a sentence of chips; a card that a part misses wears a grey badge
//   C  each filter counts the cards it reaches; the cards it misses dim while it is open
import { computed, reactive, ref } from "vue";
import { Badge, Button, Popover, Tooltip } from "frappe-ui";
import { BarChart, ChartCard, LineChart } from "frappe-ui/charts";
import { translate as __ } from "@framework/ui/utils";

import { condition_level } from "../levels.js";
import { BY_TERRITORY, ONE_CUSTOMER, RECEIVABLES } from "../sample_next.js";
import { inr } from "../sample.js";
import PickerPopover from "../kit/picker_popover.vue";

const props = defineProps({ idea: { type: String, required: true } });

const bar = reactive({ period: "Last 3 months", interval: "week", customer: ["Agra Builders"] });
const one = computed(() => bar.customer.length > 0);
const who = computed(() =>
	bar.customer.length > 2 ? __("{0} customers", [bar.customer.length]) : bar.customer.join(", ")
);

// the cards: what each reads, and which of the bar's parts reach it
const CARDS = [
	{
		key: "billed",
		title: __("Billed"),
		doctype: "Sales Invoice",
		by: __("Customer"),
		trend: true,
	},
	{
		key: "received",
		title: __("Received"),
		doctype: "Payment Entry",
		by: __("Party, when Party Type is Customer"),
		trend: true,
	},
	{
		key: "outstanding",
		title: __("Outstanding by age"),
		doctype: "Sales Invoice",
		by: __("Customer"),
		trend: false,
	},
	{
		key: "purchases",
		title: __("Purchases"),
		doctype: "Purchase Invoice",
		by: null,
		trend: true,
	},
];
function skipped(c) {
	const out = [];
	if (!c.trend && bar.interval)
		out.push({
			part: "interval",
			short: __("not by {0}", [bar.interval]),
			badge: __("not by {0}", [bar.interval]),
			why: __("{0} is a breakdown, not a trend: 'Show by' does not change it.", [c.title]),
		});
	if (!c.by && one.value)
		out.push({
			part: "customer",
			short: __("every customer"),
			badge: __("every customer"),
			why: __("{0} has no field that links to Customer.", [c.doctype]),
		});
	return out;
}
const reaches = (part) => CARDS.filter((c) => !skipped(c).some((s) => s.part === part)).length;

// ---- the numbers, from the fixed sample
const k = computed(() => (one.value ? ONE_CUSTOMER * bar.customer.length : 1));
const series = computed(() => (bar.interval === "month" ? RECEIVABLES.month : RECEIVABLES.week));
const billed = computed(() =>
	series.value.map((r) => ({ period: r.period, v: r.billed * k.value }))
);
const received = computed(() =>
	series.value.map((r) => ({ period: r.period, v: r.received * k.value }))
);
const purchases = computed(() =>
	series.value.map((r, i) => ({ period: r.period, v: r.billed * (0.52 + (i % 3) * 0.04) }))
);
// by age, not by territory: one customer's outstanding splits by age, where a split by
// territory would read as a filter that did not apply
const OWED = BY_TERRITORY.reduce((n, r) => n + r.unpaid, 0);
const AGES = [
	[__("0–30 days"), 0.46],
	[__("31–60 days"), 0.27],
	[__("61–90 days"), 0.15],
	[__("Over 90 days"), 0.12],
];
const outstanding = computed(() => AGES.map(([age, f]) => ({ age, v: OWED * f * k.value })));

// ---- the subtitle: the period, the interval, and (A) what was skipped
function subtitle(c) {
	const parts = [__(bar.period)];
	if (c.trend && bar.interval) parts.push(__("by {0}", [bar.interval]));
	if (one.value && c.by) parts.push(who.value);
	if (props.idea === "A") for (const s of skipped(c)) parts.push(s.short);
	return parts.join(" · ");
}

// ---- the bar's pickers
const open = ref(null); // { anchor, part }
const DATE = {
	fieldname: "posting_date",
	label: __("Period"),
	fieldtype: "Date",
	icon: "lucide-calendar",
};
const CUSTOMER = {
	fieldname: "customer",
	label: __("Customer"),
	fieldtype: "Link",
	options: "Customer",
	icon: "lucide-user",
};
const INTERVALS = [
	{ key: "", label: __("As each chart is"), icon: "lucide-chart-line" },
	{ key: "week", label: __("Week"), icon: "lucide-calendar" },
	{ key: "month", label: __("Month"), icon: "lucide-calendar" },
];
function root(part) {
	if (part === "period") return { ...condition_level(DATE), title: __("Period") };
	if (part === "customer") return { ...condition_level(CUSTOMER), title: __("Customer") };
	return {
		title: __("Show by"),
		placeholder: __("Show by…"),
		groups: [{ label: "", items: INTERVALS }],
	};
}
function show(part, anchor) {
	if (open.value?.anchor === anchor) return (open.value = null);
	open.value = {
		anchor,
		part,
		root: root(part),
		current: part === "interval" ? [bar.interval] : [],
	};
}
function on_pick({ value, path }) {
	const p = open.value.part;
	if (p === "period") bar.period = value;
	else if (p === "customer") bar.customer = Array.isArray(value) ? value : value?.values || [];
	else bar.interval = path[path.length - 1].key;
}
const dim = (c) =>
	props.idea === "C" && open.value && skipped(c).some((s) => s.part === open.value.part);
const reach_open = ref(false);
const label = {
	period: computed(() => __(bar.period)),
	interval: computed(() =>
		bar.interval ? __("by {0}", [bar.interval]) : __("as each chart is")
	),
	customer: computed(() => (one.value ? who.value : __("any customer"))),
};
</script>

<template>
	<div
		class="flex flex-col gap-4 rounded-5 border border-outline-gray-2 bg-surface-base p-4"
		data-frame
	>
		<div class="flex items-center gap-2">
			<span class="text-lg font-semibold text-ink-gray-9">{{ __("Receivables") }}</span>
			<span class="text-base text-ink-gray-5">{{ __("Kaveri Traders") }}</span>
		</div>

		<!-- the bar -->
		<div class="flex flex-wrap items-center gap-2" data-bar>
			<!-- A and C: buttons -->
			<template v-if="idea !== 'B'">
				<Button
					icon-left="lucide-calendar"
					:label="label.period.value"
					:class="open?.part === 'period' ? '!bg-surface-gray-3' : ''"
					@click="(e) => show('period', e.currentTarget)"
				/>
				<Button
					icon-left="lucide-chart-line"
					:label="
						idea === 'C'
							? __('Show by {0} · {1} of 4 cards', [
									bar.interval || '—',
									reaches('interval'),
							  ])
							: bar.interval
							? __('Show by {0}', [bar.interval])
							: __('Show by: as each chart is')
					"
					:class="open?.part === 'interval' ? '!bg-surface-gray-3' : ''"
					@click="(e) => show('interval', e.currentTarget)"
				/>
				<Button
					icon-left="lucide-user"
					:label="
						idea === 'C' && one
							? __('{0} · {1} of 4 cards', [who, reaches('customer')])
							: one
							? who
							: __('Any customer')
					"
					:class="open?.part === 'customer' ? '!bg-surface-gray-3' : ''"
					@click="(e) => show('customer', e.currentTarget)"
				/>
			</template>
			<!-- B: a sentence -->
			<p
				v-else
				class="flex flex-wrap items-center gap-1 text-base text-ink-gray-6"
				data-sentence
			>
				<span>{{ __("Showing") }}</span>
				<Button
					size="sm"
					variant="subtle"
					:label="label.period.value"
					@click="(e) => show('period', e.currentTarget)"
				/>
				<Button
					size="sm"
					variant="subtle"
					:label="label.interval.value"
					@click="(e) => show('interval', e.currentTarget)"
				/>
				<span>{{ __("for") }}</span>
				<Button
					size="sm"
					variant="subtle"
					:label="label.customer.value"
					@click="(e) => show('customer', e.currentTarget)"
				/>
			</p>
			<span class="flex-1" />
			<Popover v-model:open="reach_open" side="bottom" align="end">
				<template #trigger>
					<Button
						variant="ghost"
						icon-left="lucide-waypoints"
						:label="__('Where Customer applies')"
					/>
				</template>
				<div class="flex w-[22rem] flex-col p-1" data-reach>
					<div class="px-2 pb-1 pt-1.5 text-sm font-medium text-ink-gray-8">
						{{ __("Customer filters each card by") }}
					</div>
					<div
						v-for="c in CARDS"
						:key="c.key"
						class="flex items-start gap-2 rounded-4 px-2 py-1.5"
					>
						<span
							:class="
								c.by
									? 'lucide-check text-ink-gray-6'
									: 'lucide-minus text-ink-gray-4'
							"
							class="mt-0.5 size-4 shrink-0"
						/>
						<div class="flex min-w-0 flex-col">
							<span class="text-base text-ink-gray-8">{{ c.title }}</span>
							<span class="text-sm text-ink-gray-5">{{
								c.by
									? __("{0}: {1}", [c.doctype, c.by])
									: __("{0} has no field that links to Customer", [c.doctype])
							}}</span>
						</div>
					</div>
					<p class="border-t border-outline-gray-1 px-2 pt-1.5 text-xs text-ink-gray-5">
						{{
							__(
								"Found from each DocType's links. Where two fields link to Customer, the dashboard's editor picks one."
							)
						}}
					</p>
				</div>
			</Popover>
		</div>

		<!-- the cards -->
		<!-- one column on a narrow screen, so a card's subtitle keeps what it skipped -->
		<div class="grid grid-cols-1 gap-3 lg:grid-cols-2">
			<div
				v-for="c in CARDS"
				:key="c.key"
				class="h-[250px] transition-opacity"
				:class="dim(c) ? 'opacity-40' : ''"
				:data-card="c.key"
			>
				<ChartCard class="analytics-mock-chart h-full">
					<component
						:is="c.key === 'billed' ? LineChart : BarChart"
						class="h-full"
						:title="c.title"
						:subtitle="subtitle(c)"
						:data="
							c.key === 'outstanding'
								? outstanding
								: c.key === 'billed'
								? billed
								: c.key === 'received'
								? received
								: purchases
						"
						:x="c.key === 'outstanding' ? 'age' : 'period'"
						y="v"
						:horizontal="c.key === 'outstanding' || undefined"
						:series-config="{ v: { label: c.title } }"
						:y-axis="{ format: (v) => inr(v) }"
					>
						<template v-if="skipped(c).length && idea !== 'C'" #title-suffix>
							<Tooltip v-for="s in skipped(c)" :key="s.part" :text="s.why">
								<Badge
									v-if="idea === 'B'"
									variant="subtle"
									theme="gray"
									size="sm"
									:label="s.badge"
								/>
								<span
									v-else
									class="lucide-info size-3.5 text-ink-gray-5"
									:aria-label="s.why"
									tabindex="0"
								/>
							</Tooltip>
						</template>
					</component>
				</ChartCard>
			</div>
		</div>

		<PickerPopover
			v-if="open"
			:key="open.part"
			:anchor="open.anchor"
			:root="open.root"
			:current="open.current"
			:value="
				open.part === 'period'
					? bar.period
					: open.part === 'customer'
					? bar.customer
					: null
			"
			@pick="on_pick"
			@close="open = null"
		/>
	</div>
</template>
