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
				<div
					class="m-3 flex h-[calc(100%-1.5rem)] items-center justify-center rounded-4 border border-dashed border-outline-gray-2 p-2 text-center text-sm text-ink-gray-4"
				>
					{{ __("Result") }}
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
		<!-- popovers a tab opens, kept mounted whichever tab shows -->
		<slot name="panel_extra" />
	</div>
</template>
