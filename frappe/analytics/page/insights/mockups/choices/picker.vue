<script setup>
// Choice 2: the picker. The same Data tab, its pickers as frappe-ui's Combobox (A), as one
// popover with steps under the item (B), or the same steps beside the panel (C).
import DataPanel from "../parts/data_panel.vue";
import Frame from "../parts/frame.vue";

defineProps({ idea: { type: String, required: true } });
const PICKER = { A: "combobox", B: "steps-below", C: "steps-beside" };
</script>

<template>
	<Frame :height="560" :result_width="idea === 'C' ? 300 : 110">
		<DataPanel shape="line" :picker="PICKER[idea]" start="grouped" />
	</Frame>
</template>
