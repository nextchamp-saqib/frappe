<script setup>
// The value picker: Count, Sum of…, Average of…, Minimum of…, Maximum of…, Unique count
// of…, each "… of" opening the field picker one menu further left. The same control picks a
// number in Values, in the metric and on a dashboard card. Custom Expression at the foot emits
// `expression`: the host opens its dialog (custom_expression.vue).
import { computed, ref } from "vue";
import { translate as __ } from "@framework/ui/utils";

import ListMenu from "./list_menu.vue";
import Picker from "./picker.vue";
import SideMenu from "./side_menu.vue";
import { is_numeric } from "../explore/state.js";

const props = defineProps({
	anchor: { type: Object, default: null },
	// the step's fields, split as the picker takes them
	own: { type: Array, default: () => [] },
	deeper: { type: Array, default: () => [] },
	self: { type: String, default: null },
	// offer Custom Expression at the foot (not inside the expression's own dialog)
	expression: { type: Boolean, default: true },
});
const emit = defineEmits(["pick", "close", "expression"]);

const is_date = (f) => f.is_date || ["Date", "Datetime"].includes(f.fieldtype);
const number = (f) => f.can_aggregate && is_numeric(f.fieldtype);
const KINDS = [
	{ key: "Sum", label: __("Sum of…"), accept: number },
	{ key: "Average", label: __("Average of…"), accept: number },
	{ key: "Min", label: __("Minimum of…"), accept: (f) => number(f) || is_date(f) },
	{ key: "Max", label: __("Maximum of…"), accept: (f) => number(f) || is_date(f) },
	// a list column's whole value is no member: Assigned To is grouped by each
	{
		key: "Count Distinct",
		label: __("Unique count of…"),
		accept: (f) => f.can_group !== false && !f.each,
	},
];

const rows = computed(() => [
	{ key: "Count", label: __("Count"), icon: "lucide-hash", pick: true },
	...KINDS.filter((k) => props.own.some(k.accept)).map((k) => ({
		key: k.key,
		label: k.label,
		into: true,
	})),
]);
const foot = computed(() =>
	props.expression
		? [{ key: "expression", label: __("Custom Expression"), icon: "lucide-plus" }]
		: []
);

const sub = ref(null); // {kind, anchor}
const kind = computed(() => KINDS.find((k) => k.key === sub.value?.kind));

function pick(row) {
	if (row.key === "Count") emit("pick", { kind: "field", aggregate: "Count" });
	if (row.key === "expression") emit("expression");
}
function pick_field(f) {
	emit("pick", { kind: "field", aggregate: sub.value.kind, field: f.fieldname });
}
</script>

<template>
	<SideMenu :anchor="anchor" :width="240" @close="emit('close')">
		<ListMenu
			:groups="[{ items: rows }]"
			:foot="foot"
			:searchable="false"
			:open_key="sub?.kind || null"
			data-value-picker
			@pick="pick"
			@into="(row, el) => (sub = { kind: row.key, anchor: el })"
		/>
	</SideMenu>
	<Picker
		v-if="sub"
		:key="sub.kind"
		:anchor="sub.anchor"
		:own="own"
		:deeper="[]"
		:self="self"
		:accept="kind.accept"
		:links="false"
		@pick="pick_field"
		@close="sub = null"
	/>
</template>
