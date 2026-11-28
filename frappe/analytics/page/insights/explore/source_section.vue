<script setup>
// The panel's Source: the DocType the rows come from. A click opens the capped list of DocTypes,
// most used first; a pick opens Explore on it. (The first beta ships no Datasets.)
import { computed, inject, ref } from "vue";
import { translate as __ } from "@framework/ui/utils";

import ListMenu from "../builder_shell/list_menu.vue";
import PanelRow from "../builder_shell/panel_row.vue";
import PanelSection from "../builder_shell/panel_section.vue";
import SideMenu from "../builder_shell/side_menu.vue";
import { source_icon } from "../builder_shell/use_field_picker.js";

const ex = inject("explore");
const menu = ref(null); // the row it opened from

const first = computed(() => ex.steps.value[0]?.source || null);
const groups = computed(() => {
	const s = ex.sources.value;
	if (!s) return [];
	const used = [...s.doctypes].sort((a, b) => (b.visits || 0) - (a.visits || 0));
	return [
		{
			label: __("DocTypes"),
			items: used.map((d) => ({
				key: `DocType:${d.name}`,
				label: d.label || d.name,
				hint: d.label && d.label !== d.name ? d.name : "",
				search: `${d.name} ${d.module || ""}`,
				icon: "lucide-file-text",
			})),
		},
	];
});
async function open(el) {
	menu.value = el;
	ex.load_sources().catch(() => null);
}
function pick(item) {
	menu.value = null;
	const [type, ...rest] = item.key.split(":");
	ex.go_to_source(type, rest.join(":"));
}
</script>

<template>
	<PanelSection :title="__('Source')" :foldable="false" data_section="source">
		<PanelRow
			:icon="source_icon(first)"
			:name="first?.label || first?.name || ''"
			:active="Boolean(menu)"
			data_row="source"
			@open="open"
		/>
	</PanelSection>
	<SideMenu v-if="menu" :anchor="menu" @close="menu = null">
		<ListMenu
			:groups="groups"
			:loading="!ex.sources.value"
			:placeholder="__('Search')"
			@pick="pick"
		/>
	</SideMenu>
</template>
