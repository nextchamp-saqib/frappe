<script setup>
// Choice 46 (ticket 238): the records the picked DocTypes link to (Customer, Company…), which a
// chart grouping by a linked field needs. A a count and "Pick them too" (today), B listed to tick,
// C taken along, each with a × to leave it out.
import ListPage9 from "./list_page9.vue";

defineProps({ idea: { type: String, required: true } });
const LIST = {
	A: { linked: "count", start: ["Sales Invoice", "Sales Order"] },
	B: { linked: "suggest", start: ["Sales Invoice", "Sales Order"] },
	C: { linked: "auto", start: ["Sales Invoice", "Sales Order"] },
};
</script>

<template>
	<ListPage9 :key="idea" :list="LIST[idea]" />
</template>
