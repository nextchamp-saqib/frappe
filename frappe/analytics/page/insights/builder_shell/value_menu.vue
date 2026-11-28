<script setup>
// A value's ⋯: Save as Metric, Duplicate, Remove, and Add Column, which
// keeps the value and adds one beside it that shows it another way. Emits the row's key; the host
// does it.
import { computed } from "vue";
import { translate as __ } from "@framework/ui/utils";

import ListMenu from "./list_menu.vue";
import SideMenu from "./side_menu.vue";

const props = defineProps({
	anchor: { type: Object, default: null },
	// why the value cannot be saved as a Metric, or "" when it can
	save_blocked: { type: String, default: "" },
	// the step groups by a date with a period: a change has a row before it
	dated: { type: Boolean, default: false },
	// an added column has no Add Column of its own
	added: { type: Boolean, default: false },
	// a saved Metric is used once in a chart: no copy, no added column
	saved: { type: Boolean, default: false },
});
const emit = defineEmits(["action", "close"]);

const groups = computed(() => {
	const own = [
		{
			key: "save_metric",
			label: __("Save as Metric"),
			icon: "lucide-circle-check",
			disabled: Boolean(props.save_blocked),
			description: props.save_blocked || "",
		},
		...(props.saved
			? []
			: [{ key: "duplicate", label: __("Duplicate"), icon: "lucide-copy" }]),
		{ key: "remove", label: __("Remove"), icon: "lucide-trash-2" },
	];
	if (props.added || props.saved) return [{ items: own }];
	return [
		{ items: own },
		{
			label: __("Add Column"),
			items: [
				{
					key: "share_of_total",
					label: __("% of total"),
					icon: "lucide-percent",
					description: __("Each row as a share of the total"),
				},
				{
					key: "percent_change",
					label: __("% change"),
					icon: "lucide-trending-up",
					description: props.dated
						? __("Each row against the row before it")
						: __("Needs a date in Group By, by a period"),
					disabled: !props.dated,
				},
				{
					key: "running_total",
					label: __("Running total"),
					icon: "lucide-sigma",
					description: __("This row added to the rows before it"),
				},
			],
		},
	];
});
</script>

<template>
	<SideMenu :anchor="anchor" :width="260" @close="emit('close')">
		<ListMenu
			:groups="groups"
			:searchable="false"
			:cut="10"
			data-value-menu
			@pick="(row) => emit('action', row.key)"
		/>
	</SideMenu>
</template>
