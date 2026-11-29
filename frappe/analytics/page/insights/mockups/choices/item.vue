<script setup>
// Choice 1: the item's shape. The same Data tab three times, in shapes line, stacked, sentence.
import DataPanel from "../parts/data_panel.vue";
import Frame from "../parts/frame.vue";

defineProps({ idea: { type: String, required: true } });
const SHAPE = { A: "line", B: "stacked", C: "sentence" };
</script>

<template>
	<Frame :height="560" :result_width="110">
		<DataPanel :shape="SHAPE[idea]" picker="steps-below" start="filters" />
	</Frame>
</template>
