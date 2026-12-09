<script setup>
// Choice 45 (ticket 238): what a tick on a module takes. A its DocTypes only (today: Stock
// makes 4 Datasets, without the delivery items), B its DocTypes and their item tables.
import ListPage9 from "./list_page9.vue";

defineProps({ idea: { type: String, required: true } });
const LIST = { A: { items: false }, B: { items: true } };
</script>

<template>
	<ListPage9 :key="idea" :list="LIST[idea]" />
</template>
