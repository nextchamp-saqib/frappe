<script setup>
// The builder page: a page area that does not scroll, with the chart card on top and the
// table under it that scrolls inside itself, and the panel on the right, 19rem, with the tabs Data
// and Chart. Explore, a saved chart, the metric and the dataset draw on it; a dashboard card in
// Edit takes the panel alone. The page head (title, actions) is Desk's: the host reports it.
import { ref } from "vue";
import { TabList, TabPanel, TabTrigger, Tabs } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

defineProps({
	panel_open: { type: Boolean, default: true },
	// draw the chart card (slot `chart`) over the table
	show_chart: { type: Boolean, default: false },
	// tabs of the panel; one tab draws no tab bar
	tabs: { type: Array, default: () => ["Data", "Chart"] },
});
const tab = defineModel("tab", { default: "Data" });
const root = ref(null);
defineExpose({ root });
</script>

<template>
	<div ref="root" class="flex h-full min-h-0 w-full bg-surface-base" data-builder-page>
		<div class="flex min-h-0 min-w-0 flex-1 flex-col gap-3 px-4 pb-3 pt-3" data-builder-main>
			<slot name="notes" />
			<div
				v-if="show_chart"
				class="min-h-[180px] shrink-0 basis-[58%] overflow-hidden rounded-5 border border-outline-gray-2 p-3"
				data-builder-chart
			>
				<slot name="chart" />
			</div>
			<div class="flex min-h-0 flex-1 flex-col" data-builder-table>
				<slot />
			</div>
		</div>
		<aside
			v-if="panel_open"
			class="flex w-[19rem] shrink-0 flex-col border-l border-outline-gray-1"
			data-builder-panel
		>
			<Tabs v-model="tab" class="flex min-h-0 flex-1 flex-col">
				<TabList v-if="tabs.length > 1" class="shrink-0 px-4">
					<TabTrigger
						v-for="t in tabs"
						:key="t"
						:value="t"
						:label="__(t)"
						:data-tab="t"
					/>
				</TabList>
				<TabPanel
					v-for="t in tabs"
					:key="t"
					:value="t"
					class="min-h-0 flex-1 overflow-y-auto px-4"
					data-builder-panel-body
				>
					<slot v-if="t === 'Chart'" name="chart_tab" />
					<slot v-else name="data_tab" />
				</TabPanel>
			</Tabs>
		</aside>
	</div>
</template>
