<script setup>
// The builder's panel (grammar S4): 19rem beside the result, frappe-ui's Tabs on top (Data and
// Chart), each tab's sections under them on the 16px gutter. A tab is a slot of its name.
import { TabList, TabPanel, TabTrigger, Tabs } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

defineProps({
	tabs: { type: Array, default: () => ["Data", "Chart"] },
	// a tab that cannot open now: { Chart: "Pick a source first" }
	disabled: { type: Object, default: () => ({}) },
});
const tab = defineModel({ type: String, default: "Data" });
</script>

<template>
	<aside
		class="flex w-[19rem] shrink-0 flex-col border-l border-outline-gray-1 bg-surface-base"
		data-panel
		:aria-label="__('Builder')"
	>
		<Tabs v-model="tab" class="flex min-h-0 flex-1 flex-col">
			<TabList v-if="tabs.length > 1" class="shrink-0 px-4" data-panel-tabs>
				<TabTrigger
					v-for="t in tabs"
					:key="t"
					:value="t"
					:label="__(t)"
					:disabled="!!disabled[t]"
					:title="disabled[t] || undefined"
				/>
			</TabList>
			<TabPanel
				v-for="t in tabs"
				:key="t"
				:value="t"
				class="min-h-0 flex-1 overflow-y-auto px-4"
				data-panel-body
			>
				<slot :name="t" />
			</TabPanel>
		</Tabs>
	</aside>
</template>

<style>
/* The panel beside the result while the island has room for both: a result no narrower than the
panel, 19rem and its 2rem of gutters beside the panel's 19rem. Narrower, the panel goes under the
result and the page scrolls as one, as on a phone. Measured on the island (insights.vue), not the
window: Desk's sidebar takes 280px of it (critic 7 #15: at 900 the result was 273px). Each class
twice, to win over the utilities it replaces whatever order the styles load in. */
@container insights (min-width: 40rem) {
	.builder-page.builder-page {
		flex-direction: row-reverse;
		overflow: hidden;
	}
	.builder-result.builder-result {
		min-height: 0;
	}
	.metric-chart.metric-chart {
		height: auto;
		min-height: 180px;
		flex-basis: 50%;
	}
	.metric-rows.metric-rows {
		min-height: 0;
	}
}
@container insights (max-width: 39.99rem) {
	.builder-panel.builder-panel {
		order: 9999;
		width: 100%;
		border-left-width: 0;
		border-top-width: 1px;
	}
	.builder-chart.builder-chart {
		max-height: 20rem;
	}
}
</style>
