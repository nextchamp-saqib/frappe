<script setup>
// Choice 5: an order of the person's choosing (SQ01), and where sort and top N live.
// A: in the grouping's own editor. B: a section of its own. C: on the result itself.
import { computed, ref } from "vue";
import { Popover } from "frappe-ui";
import { BarChart, ChartCard } from "frappe-ui/charts";
import { translate as __ } from "@framework/ui/utils";

import { ORDER_STATUSES } from "../sample.js";
import Frame from "../parts/frame.vue";
import ItemRow from "../parts/item_row.vue";
import OrderEditor from "../parts/order_editor.vue";
import Section from "../parts/section.vue";

const props = defineProps({ idea: { type: String, required: true } });

const statuses = ref(ORDER_STATUSES.map((s) => s.status));
const data = computed(() => statuses.value.map((s) => ORDER_STATUSES.find((o) => o.status === s)));
const anchor = ref(null);
const group_row = ref(null);
const order_row = ref(null);
const tab = ref("Data");

function drag_row(k, j) {
	if (j < 0 || j >= statuses.value.length) return;
	const l = [...statuses.value];
	const [v] = l.splice(k, 1);
	l.splice(j, 0, v);
	statuses.value = l;
}
const dragging = ref(null);
</script>

<template>
	<Frame v-model:tab="tab" :height="560" :result_width="560">
		<template #result>
			<div class="flex h-full flex-col gap-3 p-3">
				<div :class="idea === 'C' ? 'h-[230px] shrink-0' : 'h-full'">
					<ChartCard class="h-full analytics-mock-chart">
						<BarChart
							class="h-full"
							:title="__('Sales Orders by Status')"
							:data="data"
							x="status"
							y="count"
							:series-config="{ count: { label: __('Count') } }"
						/>
					</ChartCard>
				</div>
				<div
					v-if="idea === 'C'"
					class="min-h-0 flex-1 overflow-auto rounded-4 border border-outline-gray-2"
				>
					<div
						class="flex h-8 items-center gap-2 border-b border-outline-gray-1 bg-surface-gray-1 px-2 text-sm text-ink-gray-6"
					>
						<span class="w-4" />
						<span class="flex-1">{{ __("Status") }}</span>
						<button
							type="button"
							class="flex items-center gap-1 hover:text-ink-gray-8"
						>
							{{ __("Count") }}<span class="lucide-arrow-up-down size-3.5" />
						</button>
					</div>
					<div
						v-for="(d, k) in data"
						:key="d.status"
						draggable="true"
						tabindex="0"
						class="flex h-8 cursor-grab items-center gap-2 border-b border-outline-gray-1 px-2 text-base text-ink-gray-8 last:border-b-0 focus-visible:ring-2 focus-visible:ring-outline-gray-3"
						@dragstart="dragging = k"
						@dragover.prevent
						@drop="drag_row(dragging, k)"
					>
						<span class="lucide-grip-vertical size-4 text-ink-gray-4" />
						<span class="flex-1 truncate">{{ d.status }}</span>
						<span class="tabular-nums">{{ d.count.toLocaleString("en-IN") }}</span>
					</div>
				</div>
			</div>
		</template>

		<Section :title="__('Source')" add="none">
			<ItemRow
				icon="lucide-file-text"
				:label="__('Sales Order')"
				:value="__('1,495 rows')"
				:removable="false"
			/>
		</Section>
		<Section :title="__('Group By')">
			<div ref="group_row">
				<ItemRow
					icon="lucide-list"
					:label="__('Status')"
					:value="idea === 'A' ? __('your order') : ''"
					:active="idea === 'A' && !!anchor"
					@open="(el) => idea === 'A' && (anchor = anchor ? null : el)"
				/>
			</div>
		</Section>
		<Section :title="__('Values')">
			<ItemRow icon="lucide-sigma" :label="__('Count')" />
		</Section>
		<Section v-if="idea === 'B'" :title="__('Order')">
			<div ref="order_row">
				<ItemRow
					icon="lucide-list-ordered"
					:label="__('Status')"
					:value="statuses.slice(0, 2).join(', ') + ' +3'"
					:active="!!anchor"
					@open="(el) => (anchor = anchor ? null : el)"
				/>
			</div>
			<ItemRow icon="lucide-list-filter" :label="__('Show')" :value="__('All')" />
		</Section>

		<template #chart_tab>
			<div v-if="idea === 'C'" class="flex flex-col gap-1.5 py-3">
				<span class="text-xs text-ink-gray-5">{{ __("Show the first") }}</span>
				<ItemRow
					icon="lucide-chart-bar"
					:label="__('Bars')"
					:value="__('All')"
					:removable="false"
				/>
			</div>
			<p v-else class="py-3 text-sm text-ink-gray-5">
				{{ __("The chart's own settings.") }}
			</p>
		</template>

		<Popover
			v-if="anchor && idea !== 'C'"
			:open="true"
			trigger="manual"
			:reference="anchor"
			side="bottom"
			align="start"
			@update:open="(v) => !v && (anchor = null)"
		>
			<template #trigger><span class="hidden" /></template>
			<div class="w-[272px]">
				<OrderEditor
					:values="statuses"
					:show_limit="idea === 'A'"
					@change="(l) => (statuses = l)"
				/>
			</div>
		</Popover>
	</Frame>
</template>
