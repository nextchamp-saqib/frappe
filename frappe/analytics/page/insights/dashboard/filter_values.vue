<script setup>
// The values a dashboard filter can take, as a capped list with search (the builder's ListMenu): a
// Link's records searched on the server as Desk's Link field does, a Select's options, and "Any"
// first. A date takes a DatePicker and anything else a TextInput.
import { computed, onMounted, ref } from "vue";
import { call, DatePicker, TextInput } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import ListMenu from "../builder_shell/list_menu.vue";

const props = defineProps({
	// {fieldname, label, fieldtype, options}
	filter: { type: Object, required: true },
	value: { type: String, default: null },
});
const emit = defineEmits(["pick"]);

const ANY = "__any";
const results = ref([]);
const loading = ref(false);
let asked = 0;

async function search(text = "") {
	if (props.filter.fieldtype !== "Link") return;
	const mine = ++asked;
	loading.value = true;
	try {
		const out = await call("frappe.desk.search.search_link", {
			doctype: props.filter.options,
			txt: text,
			page_length: 20,
		});
		if (mine === asked) results.value = out || [];
	} catch {
		if (mine === asked) results.value = [];
	} finally {
		if (mine === asked) loading.value = false;
	}
}
onMounted(() => search());

const groups = computed(() => {
	const any = { key: ANY, label: __("Any {0}", [__(props.filter.label)]) };
	let rows = [];
	if (props.filter.fieldtype === "Link")
		rows = results.value.map((r) => ({
			key: r.value,
			label: r.label || r.value,
			hint: r.description && r.description !== r.value ? r.description : "",
		}));
	else
		rows = String(props.filter.options || "")
			.split("\n")
			.map((o) => o.trim())
			.filter(Boolean)
			.map((o) => ({ key: o, label: __(o) }));
	return [{ items: [any, ...rows] }];
});

function pick(row) {
	emit("pick", row.key === ANY ? null : row.key);
}
const text = ref(props.value || "");
</script>

<template>
	<ListMenu
		v-if="['Link', 'Select'].includes(filter.fieldtype)"
		:groups="groups"
		:local="filter.fieldtype !== 'Link'"
		:loading="loading"
		:open_key="value || ANY"
		:cut="6"
		:placeholder="__('Search')"
		@search="search"
		@pick="pick"
	/>
	<DatePicker
		v-else-if="filter.fieldtype === 'Date'"
		clearable
		:model-value="value || ''"
		:placeholder="__(filter.label)"
		@update:model-value="(v) => emit('pick', v || null)"
	/>
	<TextInput
		v-else
		v-model="text"
		:placeholder="__(filter.label)"
		@keydown.enter="emit('pick', text.trim() || null)"
	/>
</template>
