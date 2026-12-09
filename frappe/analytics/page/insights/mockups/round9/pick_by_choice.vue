<script setup>
// Choice 44 (ticket 238): how a person finds what to pick. A by module (today), B by DocType
// A to Z, C by what they want to look at (Sales, Money in, Stock, People), with the search.
import ListPage9 from "./list_page9.vue";

defineProps({ idea: { type: String, required: true } });
const LIST = { A: { by: "module" }, B: { by: "doctype" }, C: { by: "topic" } };
</script>

<template>
	<ListPage9 :key="idea" :list="LIST[idea]" />
</template>
