<script setup>
// "Show by" on the dashboard's bar (grammar D1, spec-next 9a): the interval every card over time
// reads in, or each card's own (no pick). A breakdown, a number and a list keep theirs, and a
// chart the interval did not reach says so (U6). One picker opened on the interval now (P1, A1).
import { computed } from "vue";
import { translate as __ } from "@framework/ui/utils";

import BarButton from "./bar_button.vue";
import { INTERVALS, interval_key, interval_label } from "./periods.js";

const model = defineModel({ type: String, default: null });

const EACH = "__each";
const label = computed(() => interval_label(model.value, __));

function root() {
	return {
		title: __("Show by"),
		placeholder: __("Show by…"),
		noun: __("interval"),
		groups: [
			{
				label: "",
				items: [{ key: EACH, label: __("Each card's own"), icon: "lucide-layers" }],
			},
			{
				label: "",
				items: INTERVALS.map((k) => ({
					key: k,
					label: __(k[0].toUpperCase() + k.slice(1)),
					icon: "lucide-calendar",
				})),
			},
		],
	};
}
const current = computed(() => [interval_key(model.value) || EACH]);

function pick({ item }) {
	if (item) model.value = item.key === EACH ? null : item.key;
}
</script>

<template>
	<BarButton
		:root="root"
		:current="current"
		:width="208"
		icon="lucide-chart-line"
		:label="label"
		:name="label"
		data-filter="interval"
		@pick="pick"
	/>
</template>
