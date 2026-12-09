<script setup>
// Choice 47 (ticket 238): how child tables show. A always under their parent (today), B on
// demand from the parent's "+ 2", C never listed: made with the parent, said by "with …".
import ListPage9 from "./list_page9.vue";

defineProps({ idea: { type: String, required: true } });
const LIST = {
	A: { children: "always", start: ["Sales Order"] },
	B: { children: "demand", start: ["Sales Order"] },
	C: { children: "never", start: ["Sales Order"] },
};
</script>

<template>
	<ListPage9 :key="idea" :list="LIST[idea]" />
</template>
