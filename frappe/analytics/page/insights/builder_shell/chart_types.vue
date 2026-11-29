<script setup>
// The Chart tab's type row (grammar H1, choice 15 A): one icon button a type, the current one
// pressed. A type this result cannot draw is disabled and says why in its tooltip (N3); it keeps
// the focus and the pointer, so its tooltip shows. Arrow keys move between the buttons.
import { Tooltip } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import { TYPES } from "./chart_options.js";

const props = defineProps({
	// the tab's type: a chart type, or Area
	value: { type: String, default: "Bar" },
	// the types this result can draw
	types: { type: Array, default: () => TYPES },
	// why a type is not in `types`
	why_not: { type: String, default: "" },
});
const emit = defineEmits(["pick"]);

const ICONS = {
	Bar: "lucide-chart-column",
	Row: "lucide-chart-bar",
	Line: "lucide-chart-line",
	Area: "lucide-chart-area",
	Donut: "lucide-chart-pie",
	Number: "lucide-hash",
	Table: "lucide-table-2",
};
const LABELS = {
	Bar: __("Bar"),
	Row: __("Row"),
	Line: __("Line"),
	Area: __("Area"),
	Donut: __("Pie"),
	Number: __("Number"),
	Table: __("Table"),
};
// an Area is a Line drawn as areas: where a Line is drawn, so is an Area
const can = (t) => props.types.includes(t === "Area" ? "Line" : t);

function keys(e) {
	const step = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key];
	if (!step) return;
	e.preventDefault();
	const buttons = [...e.currentTarget.querySelectorAll("button")];
	const k = buttons.indexOf(e.target);
	buttons[(k + step + buttons.length) % buttons.length]?.focus();
}
</script>

<template>
	<div
		class="grid grid-cols-4 gap-1"
		role="group"
		:aria-label="__('Chart type')"
		data-chart-types
		@keydown="keys"
	>
		<Tooltip v-for="t in TYPES" :key="t" :text="can(t) ? '' : why_not" :disabled="can(t)">
			<button
				type="button"
				class="flex h-12 flex-col items-center justify-center gap-1 rounded-4 text-xs outline-none transition-colors focus-visible:ring-2 focus-visible:ring-outline-gray-3"
				:class="
					value === t
						? 'bg-surface-gray-3 text-ink-gray-9'
						: can(t)
						? 'bg-surface-gray-2 text-ink-gray-6 hover:bg-surface-gray-3 active:bg-surface-gray-4'
						: 'cursor-not-allowed bg-surface-gray-1 text-ink-gray-4'
				"
				:aria-disabled="!can(t) || undefined"
				:aria-pressed="value === t"
				:aria-label="can(t) ? LABELS[t] : `${LABELS[t]}: ${why_not}`"
				:data-chart-type="t"
				@click="value === t || !can(t) || emit('pick', t)"
			>
				<span :class="ICONS[t]" class="size-4" aria-hidden="true" />
				<span>{{ LABELS[t] }}</span>
			</button>
		</Tooltip>
	</div>
</template>
