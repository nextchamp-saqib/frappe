<script setup>
// The panel foot's +: Filters on the result's rows, after counting, or
// Group By the result again. Emits "filters" or "group"; the host makes the next step.
import { translate as __ } from "@framework/ui/utils";

import ListMenu from "./list_menu.vue";
import SideMenu from "./side_menu.vue";

defineProps({ anchor: { type: Object, default: null } });
const emit = defineEmits(["pick", "close"]);

const rows = [
	{
		key: "filters",
		label: __("Filters"),
		icon: "lucide-list-filter",
		description: __("On the rows of the result, after counting"),
	},
	{
		key: "group",
		label: __("Group By"),
		icon: "lucide-group",
		description: __("Group the result again"),
	},
];
</script>

<template>
	<SideMenu :anchor="anchor" :width="260" @close="emit('close')">
		<ListMenu
			:groups="[{ items: rows }]"
			:searchable="false"
			data-foot-menu
			@pick="(row) => emit('pick', row.key)"
		/>
	</SideMenu>
</template>
