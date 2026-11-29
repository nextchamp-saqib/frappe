<script setup>
// A slice of the builder at its real size: the result on the left and the 19rem panel on the
// right, with the tabs Data and Chart as the builder has them. `result_width` is how much of
// the result shows; popovers that open beside the panel open over it.
import { TabList, TabPanel, TabTrigger, Tabs } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

defineProps({
	height: { type: Number, default: 520 },
	result_width: { type: Number, default: 120 },
	tabs: { type: Array, default: () => ["Data", "Chart"] },
	panel: { type: Boolean, default: true },
});
const tab = defineModel("tab", { default: "Data" });
</script>

<template>
	<div
		class="flex overflow-hidden rounded-5 border border-outline-gray-2 bg-surface-base"
		:style="{ height: height + 'px' }"
		data-frame
	>
		<div
			class="relative min-w-0 overflow-hidden bg-surface-base"
			:class="panel ? '' : 'flex-1'"
			:style="
				panel
					? { width: result_width + 'px', flex: result_width ? '1 1 auto' : '0 0 0' }
					: {}
			"
		>
			<slot name="result">
				<div class="flex h-full flex-col gap-2 p-3">
					<div class="h-3 w-24 rounded-3 bg-surface-gray-2" />
					<div v-for="k in 12" :key="k" class="h-2.5 rounded-3 bg-surface-gray-1" />
				</div>
			</slot>
		</div>
		<aside
			v-if="panel"
			class="flex w-[19rem] shrink-0 flex-col border-l border-outline-gray-1"
			data-panel
		>
			<Tabs v-model="tab" class="flex min-h-0 flex-1 flex-col">
				<TabList v-if="tabs.length > 1" class="shrink-0 px-4">
					<TabTrigger v-for="t in tabs" :key="t" :value="t" :label="__(t)" />
				</TabList>
				<TabPanel
					v-for="t in tabs"
					:key="t"
					:value="t"
					class="min-h-0 flex-1 overflow-y-auto px-4"
				>
					<slot v-if="t === 'Chart'" name="chart_tab" />
					<slot v-else />
				</TabPanel>
			</Tabs>
		</aside>
	</div>
</template>
