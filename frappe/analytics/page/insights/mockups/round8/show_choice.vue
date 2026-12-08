<script setup>
// Choice 38 (ticket 229): how many rows a chart shows, from the top or the bottom, and the rest as
// one row "Others". Today: a tab "All | The first", a box for the number, and a switch "The rest as
// one row, Other".
//   A  a list of the usual ones (All, Top 5, 10, 20, Bottom 5, 10) and "Rest as Others" ticked at
//      its foot, as Insights' and most BI tools' limit lists do
//   B  one row of controls: Top or Bottom, the number, and an Others box; the chart follows as
//      they change
//   C  no Show of its own: the Order item says it ("High to low · top 10"), and its list holds the
//      number as small buttons under the direction
import { computed, ref, watch } from "vue";
import { Button, Checkbox, TabButtons, TextInput } from "frappe-ui";
import { BarChart, ChartCard } from "frappe-ui/charts";
import { translate as __ } from "@framework/ui/utils";

import Item from "../../builder_shell/item.vue";
import PickerPopover from "../../builder_shell/picker_popover.vue";
import Section from "../../builder_shell/section.vue";
import Builder8 from "./builder8.vue";
import Panel8 from "./panel8.vue";
import { top_rows } from "./run8.js";
import { GROUPED, GROUPED_TABS } from "./sample8.js";

const props = defineProps({ idea: { type: String, required: true } });

const site = ref("shop");
const G = computed(() => GROUPED[site.value]);
const show = ref({ n: 5, from: "top", others: true });
const start = () => (show.value = { n: 5, from: "top", others: true });
watch(site, start);

const col = (key) => G.value.columns.find((c) => c.key === key);
const value = computed(() => col(G.value.value));
const rows = computed(() =>
	top_rows(G.value.rows, {
		key: G.value.value,
		n: show.value.n,
		from: show.value.from,
		others: show.value.others,
		label_key: G.value.label_key,
	})
);
const chart_rows = computed(() =>
	rows.value.map((r) => ({ name: r[G.value.label_key], value: r[G.value.value] }))
);
const said = computed(() => {
	const s = show.value;
	if (!s.n) return __("All");
	const w = s.from === "top" ? __("Top {0}", [s.n]) : __("Bottom {0}", [s.n]);
	return s.others ? __("{0} + Others", [w]) : w;
});

// -- A: the usual ones as a list
const open = ref(null);
const PRESETS = [
	[null, "top"],
	[5, "top"],
	[10, "top"],
	[20, "top"],
	[5, "bottom"],
	[10, "bottom"],
];
const key_of = (n, from) => (n ? `${from}:${n}` : "all");
function open_list(el) {
	open.value = {
		anchor: el?.closest?.("section")?.querySelector("[data-section-head]") || el,
		opener: el,
		root: {
			title: __("Show"),
			groups: [
				{
					label: "",
					items: PRESETS.map(([n, from]) => ({
						key: key_of(n, from),
						label: !n
							? __("All")
							: from === "top"
							? __("Top {0}", [n])
							: __("Bottom {0}", [n]),
						icon: !n
							? "lucide-list"
							: from === "top"
							? "lucide-arrow-down-wide-narrow"
							: "lucide-arrow-up-narrow-wide",
						n,
						from,
					})),
				},
				{
					label: "",
					items: [
						{
							key: "others",
							label: __("Rest as Others"),
							icon: show.value.others ? "lucide-square-check" : "lucide-square",
							disabled: !show.value.n,
							title: show.value.n ? "" : __("All rows show: there is no rest"),
						},
					],
				},
			],
		},
		current: [key_of(show.value.n, show.value.from)],
	};
}
function picked({ item }) {
	if (item.key === "others") show.value.others = !show.value.others;
	else show.value = { ...show.value, n: item.n, from: item.from };
}

// -- B: one row of controls
const panel = ref(null);
const toggle = (el) => (panel.value = panel.value ? null : el);
const SIDES = [
	{ label: __("All"), value: "all" },
	{ label: __("Top"), value: "top" },
	{ label: __("Bottom"), value: "bottom" },
];
const side = computed({
	get: () => (show.value.n ? show.value.from : "all"),
	set: (v) =>
		(show.value =
			v === "all"
				? { ...show.value, n: null }
				: { ...show.value, from: v, n: show.value.n || 10 }),
});
const n_text = computed({
	get: () => (show.value.n ? String(show.value.n) : ""),
	set: (v) => {
		const n = parseInt(v, 10);
		if (n >= 1) show.value.n = n;
	},
});

// -- C: in the Order item's list
const C_NS = [null, 5, 10, 20];
const order_said = computed(() => {
	const dir = show.value.from === "top" ? __("High to low") : __("Low to high");
	return show.value.n ? __("{0} · first {1}", [dir, show.value.n]) : dir;
});
</script>

<template>
	<div class="flex flex-col gap-2">
		<div class="flex flex-wrap items-center gap-x-4 gap-y-2">
			<div class="flex items-center gap-2">
				<span class="text-sm text-ink-gray-5">{{ __("Example") }}</span>
				<TabButtons v-model="site" :options="GROUPED_TABS" data-cases />
			</div>
			<Button
				variant="ghost"
				icon-left="lucide-rotate-ccw"
				:label="__('Start again')"
				data-reset
				@click="start"
			/>
		</div>
		<Builder8 :title="__('{0} by {1}', [value.label, col(G.label_key).label])" :height="600">
			<template #result>
				<ChartCard class="h-[440px] analytics-mock-chart">
					<BarChart
						:data="chart_rows"
						x="name"
						y="value"
						:series-config="{ value: { label: value.label } }"
						:y-axis="{ format: (v) => Number(v).toLocaleString('en-IN') }"
					/>
				</ChartCard>
			</template>

			<Section :title="__('Source')" :can_add="false" :count="1">
				<Item :icon="G.source[1]" :label="G.source[0]" :removable="false" />
			</Section>
			<Section :title="__('Group By')" :count="1">
				<Item icon="lucide-type" :label="col(G.label_key).label" />
			</Section>
			<Section :title="__('Values')" :count="1">
				<Item icon="lucide-sigma" :label="__('Sum of {0}', [value.label])" />
			</Section>

			<!-- C: the number lives in the order -->
			<div v-if="idea === 'C'" class="relative">
				<Section :title="__('Order')" :can_add="false" :count="1" :divider="false">
					<Item
						icon="lucide-arrow-down-wide-narrow"
						:label="value.label"
						:value="order_said"
						:removable="false"
						:active="Boolean(panel)"
						data-show-item
						@open="toggle"
					/>
				</Section>
				<Panel8 v-if="panel" :anchor="panel" keep="[data-show-item]" @close="panel = null">
					<div class="flex flex-col gap-0.5" data-c-dir>
						<button
							v-for="from in ['top', 'bottom']"
							:key="from"
							type="button"
							class="flex h-7 items-center gap-2 rounded-3 px-2 text-left text-base text-ink-gray-8 hover:bg-surface-gray-2"
							:data-dir="from"
							@click="show.from = from"
						>
							<span
								:class="
									from === 'top'
										? 'lucide-arrow-down-wide-narrow'
										: 'lucide-arrow-up-narrow-wide'
								"
								class="size-4 text-ink-gray-5"
								aria-hidden="true"
							/>
							<span class="flex-1">{{
								from === "top" ? __("High to low") : __("Low to high")
							}}</span>
							<span
								v-if="show.from === from"
								class="lucide-check size-4 text-ink-gray-7"
								aria-hidden="true"
							/>
						</button>
					</div>
					<div
						class="flex items-center gap-1 border-t border-outline-gray-1 px-1 pt-1.5"
						data-c-ns
					>
						<span class="mr-1 text-sm text-ink-gray-5">{{ __("Show") }}</span>
						<Button
							v-for="n in C_NS"
							:key="String(n)"
							size="sm"
							:variant="show.n === n ? 'subtle' : 'ghost'"
							:class="show.n === n ? '!bg-surface-gray-3' : ''"
							:label="n ? String(n) : __('All')"
							:data-n="n || 'all'"
							@click="show.n = n"
						/>
					</div>
					<div class="px-1 pb-0.5">
						<Checkbox
							v-model="show.others"
							size="sm"
							:label="__('Rest as Others')"
							:disabled="!show.n"
						/>
					</div>
				</Panel8>
			</div>

			<template v-else>
				<Section :title="__('Order')" :can_add="false" :count="1">
					<Item
						icon="lucide-arrow-down-wide-narrow"
						:label="value.label"
						:value="__('High to low')"
					/>
				</Section>
				<div class="relative">
					<Section :title="__('Show')" :can_add="false" :count="1" :divider="false">
						<Item
							icon="lucide-list-filter"
							:label="said"
							:removable="false"
							:active="idea === 'A' ? Boolean(open) : Boolean(panel)"
							data-show-item
							@open="(el) => (idea === 'A' ? open_list(el) : toggle(el))"
						/>
					</Section>
					<!-- B: one row of controls -->
					<Panel8
						v-if="idea === 'B' && panel"
						:anchor="panel"
						keep="[data-show-item]"
						@close="panel = null"
					>
						<div class="flex items-center gap-1.5 p-0.5" data-b-row>
							<TabButtons
								v-model="side"
								:options="SIDES"
								class="flex-1"
								data-b-side
							/>
							<TextInput
								v-if="show.n"
								v-model="n_text"
								size="sm"
								type="text"
								inputmode="numeric"
								class="w-14"
								:aria-label="__('How many')"
								data-b-n
							/>
						</div>
						<div class="px-1 pb-0.5">
							<Checkbox
								v-model="show.others"
								size="sm"
								:label="__('Rest as Others')"
								:disabled="!show.n"
							/>
						</div>
					</Panel8>
				</div>
			</template>
		</Builder8>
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
