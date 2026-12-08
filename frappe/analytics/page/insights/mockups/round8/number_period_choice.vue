<script setup>
// Choice 42 (ticket 229): a Number that needs a period to work out. "Growth over 3 months,
// compounded" is one figure, but it is worked out from each month's level, so today its chart has
// a Group By of month, which a Number does not otherwise show.
//   A  the span on the value: no Group By; the value says "over 3 months" and its list changes it
//   B  the months kept in Group By, but locked and quiet: a lock, and why on hover
//   C  the span is the period filter: no Group By; "Last 3 months" in Filters is what it grows over
// In each, the figure says the months it spans under it ("Sep → Dec 2026").
import { computed, ref, watch } from "vue";
import { Button, TabButtons } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import Item from "../../builder_shell/item.vue";
import PickerPopover from "../../builder_shell/picker_popover.vue";
import Section from "../../builder_shell/section.vue";
import Builder8 from "./builder8.vue";
import { compounded } from "./run8.js";

const props = defineProps({ idea: { type: String, required: true } });

// each month's level from Dec 2025 to Dec 2026: a growth over 12 months starts at Dec 2025
const M = [
	"Dec 2025",
	"Jan",
	"Feb",
	"Mar",
	"Apr",
	"May",
	"Jun",
	"Jul",
	"Aug",
	"Sep",
	"Oct",
	"Nov",
	"Dec",
];
const EXAMPLES = {
	revenue: {
		label: __("A club's dues"),
		title: __("Monthly dues, growth"),
		source: ["Monthly Bills", "lucide-receipt"],
		date: __("Bill Month"),
		value: __("Monthly Dues"),
		levels: [35.4, 36.0, 36.8, 37.5, 38.1, 38.9, 39.3, 39.8, 40.4, 40.9, 41.3, 41.9, 42.4],
	},
	members: {
		label: __("A help desk's customers"),
		title: __("Customers with a plan, growth"),
		source: ["Customers", "lucide-users"],
		date: __("Plan Start"),
		value: __("Customers with a Plan"),
		levels: [296, 301, 305, 312, 318, 322, 331, 336, 344, 349, 351, 360, 372],
	},
};
const EXAMPLE_TABS = Object.entries(EXAMPLES).map(([value, e]) => ({ value, label: e.label }));
const ex = ref("revenue");
const E = computed(() => EXAMPLES[ex.value]);
const span = ref(3);
const start = () => (span.value = 3);
watch(ex, start);

const growth = computed(() => compounded(E.value.levels.slice(12 - span.value)));
const figure = computed(() =>
	growth.value == null ? "—" : `${growth.value > 0 ? "+" : ""}${growth.value}%`
);
const months = computed(() =>
	span.value === 12 ? __("Dec 2025 → Dec 2026") : __("{0} → Dec 2026", [M[12 - span.value]])
);
const SPANS = [3, 6, 12];
const span_label = (n) => (n === 12 ? __("Last 12 months") : __("Last {0} months", [n]));

const open = ref(null);
function open_spans(what, el) {
	open.value = {
		what,
		anchor:
			el?.closest?.("[data-item],[data-order-item]") ||
			el?.closest?.("[data-section-head]") ||
			el,
		opener: el,
		root: {
			title: what === "value" ? __("Over") : __("Period"),
			groups: [
				{
					label: "",
					items: SPANS.map((n) => ({
						key: `span:${n}`,
						label: what === "value" ? __("{0} months", [n]) : span_label(n),
						icon: "lucide-calendar-range",
						n,
					})),
				},
			],
		},
		current: [`span:${span.value}`],
	};
}
const picked = ({ item }) => item.n && (span.value = item.n);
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
				@click="start"
			/>
		</div>
		<Builder8 :title="E.title" :height="480">
			<template #result>
				<div
					class="flex w-80 flex-col gap-1 rounded-4 border border-outline-gray-1 px-4 py-3"
					data-number
				>
					<span class="text-sm text-ink-gray-6">{{ E.title }}</span>
					<span
						class="text-2xl font-semibold tabular-nums text-ink-gray-9"
						data-figure
						>{{ figure }}</span
					>
					<span class="text-sm text-ink-gray-5" data-months>{{
						__("a month, {0}", [months])
					}}</span>
				</div>
			</template>

			<Section :title="__('Source')" :can_add="false" :count="1">
				<Item :icon="E.source[1]" :label="E.source[0]" :removable="false" />
			</Section>
			<Section :title="__('Filters')" :count="idea === 'C' ? 1 : 0">
				<!-- C: the period is what it grows over -->
				<Item
					icon="lucide-calendar"
					:label="E.date"
					:value="span_label(span)"
					:removable="false"
					:active="open?.what === 'period'"
					data-period-item
					@open="(el) => open_spans('period', el)"
				/>
			</Section>
			<!-- B: the months kept, locked and quiet -->
			<Section v-if="idea === 'B'" :title="__('Group By')" :count="1" :can_add="false">
				<Item
					icon="lucide-calendar"
					:label="E.date"
					:value="__('Month')"
					readonly
					:note="__('A growth is worked out month by month: this stays')"
					data-locked-group
				/>
			</Section>
			<Section :title="__('Values')" :count="1" :divider="false">
				<Item
					icon="lucide-trending-up"
					:label="__('Growth')"
					:value="idea === 'C' ? '' : __('over {0} months', [span])"
					:removable="false"
					:active="open?.what === 'value'"
					data-value-item
					@open="(el) => (idea === 'C' ? null : open_spans('value', el))"
				/>
			</Section>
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
