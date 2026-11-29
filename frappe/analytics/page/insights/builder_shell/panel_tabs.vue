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
