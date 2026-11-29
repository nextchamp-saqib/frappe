<script setup>
// A slice of the builder at its real size, on ticket 91's primitives: the result on the left
// and builder_shell's panel (frappe-ui Tabs, 19rem) on the right. The third round's mockups
// draw in this, so they look as the screens on the primitives do.
import PanelTabs from "../../builder_shell/panel_tabs.vue";

defineProps({
	height: { type: Number, default: 560 },
	tabs: { type: Array, default: () => ["Data", "Chart"] },
});
const tab = defineModel("tab", { default: "Data" });
</script>

<template>
	<div
		class="flex overflow-hidden rounded-5 border border-outline-gray-2 bg-surface-base"
		:style="{ height: height + 'px' }"
		data-frame
	>
		<div class="relative flex min-w-0 flex-1 flex-col overflow-hidden" data-result>
			<slot name="result" />
		</div>
		<PanelTabs v-model="tab" :tabs="tabs">
			<template #Data><slot /></template>
			<template #Chart><slot name="chart_tab" /></template>
		</PanelTabs>
	</div>
</template>
