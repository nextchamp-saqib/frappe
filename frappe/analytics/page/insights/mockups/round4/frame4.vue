<script setup>
// A slice of the builder at its real size, as round 3's frame, and as Explore lays it out on a
// phone: under `md` the panel goes under the result at full width (explore_screen.vue does the
// same), so a shot at 390 shows what a phone shows.
import PanelTabs from "../../builder_shell/panel_tabs.vue";

defineProps({
	height: { type: Number, default: 560 },
	tabs: { type: Array, default: () => ["Data", "Chart"] },
});
const tab = defineModel("tab", { default: "Data" });
</script>

<template>
	<div
		class="flex flex-col overflow-hidden rounded-5 border border-outline-gray-2 bg-surface-base md:h-[var(--frame-h)] md:flex-row"
		:style="{ '--frame-h': height + 'px' }"
		data-frame
	>
		<div
			class="relative flex min-w-0 flex-1 flex-col overflow-hidden max-md:min-h-[320px]"
			data-result
		>
			<slot name="result" />
		</div>
		<PanelTabs
			v-model="tab"
			:tabs="tabs"
			class="max-md:w-full max-md:border-l-0 max-md:border-t max-md:pb-3"
		>
			<template #Data><slot /></template>
			<template #Chart><slot name="chart_tab" /></template>
		</PanelTabs>
	</div>
</template>
