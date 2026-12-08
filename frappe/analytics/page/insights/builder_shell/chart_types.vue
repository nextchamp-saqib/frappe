<script setup>
// The Chart tab's type row (grammar H1, choice 15 A): one icon button a type, the current one
// pressed. A type this result cannot draw is disabled and says why in its tooltip (N3); it keeps
// the focus and the pointer, so its tooltip shows. The row is one Tab stop, on the current type;
// arrow keys move in its grid of four.
import { Tooltip } from "frappe-ui";
import { TooltipProvider } from "reka-ui";
import { translate as __ } from "@framework/ui/utils";

import { TYPES } from "./chart_options.js";

const props = defineProps({
	// the tab's type: a chart type, or Area
	value: { type: String, default: "Bar" },
	// the types this result can draw
	types: { type: Array, default: () => TYPES },
	// why a type is not in `types`: one sentence for all, or one a type (`why_not_of`)
	why_not: { type: [String, Object], default: "" },
});
// the type shown is picked too: a Number the person pressed stays a Number when a group comes,
// as one picked after the group does (critic 6 #10); a type not pressed follows the result
const emit = defineEmits(["pick"]);

const ICONS = {
	Bar: "lucide-chart-column",
	Row: "lucide-chart-bar",
	Line: "lucide-chart-line",
	Area: "lucide-chart-area",
	Donut: "lucide-chart-pie",
	Funnel: "lucide-funnel",
	Number: "lucide-hash",
	Table: "lucide-table-2",
};
const LABELS = {
	Bar: __("Bar"),
	Row: __("Row"),
	Line: __("Line"),
	Area: __("Area"),
	Donut: __("Pie"),
	Funnel: __("Funnel"),
	Number: __("Number"),
	Table: __("Table"),
};
// an Area is a Line drawn as areas: where a Line is drawn, so is an Area
const can = (t) => props.types.includes(t === "Area" ? "Line" : t);
const why = (t) => (typeof props.why_not === "string" ? props.why_not : props.why_not?.[t] || "");

function keys(e) {
	const step = { ArrowRight: 1, ArrowDown: 4, ArrowLeft: -1, ArrowUp: -4 }[e.key];
	if (!step) return;
	e.preventDefault();
	const buttons = [...e.currentTarget.querySelectorAll("button")];
	const k = buttons.indexOf(e.target);
	buttons[Math.min(Math.max(k + step, 0), buttons.length - 1)]?.focus();
}
</script>

<template>
	<div
		class="grid grid-cols-4 gap-2"
		role="group"
		:aria-label="__('Chart type')"
		data-chart-types
		@keydown="keys"
	>
		<!-- a disabled type's reason closes as the pointer leaves it: held open, it lay over the row
		     above and took its clicks -->
		<TooltipProvider :delay-duration="500" disable-hoverable-content>
			<Tooltip v-for="t in TYPES" :key="t" :text="can(t) ? '' : why(t)" :disabled="can(t)">
				<button
					type="button"
					class="flex h-12 flex-col items-center justify-center gap-1 rounded border text-sm outline-none transition-colors focus-visible:ring-2 focus-visible:ring-outline-gray-3"
					:class="
						value === t
							? 'border-outline-gray-2 bg-surface-white text-ink-gray-8 shadow-sm'
							: can(t)
							? 'border-transparent bg-surface-gray-2 text-ink-gray-7 hover:bg-surface-gray-3 active:bg-surface-gray-4'
							: 'cursor-not-allowed border-transparent bg-surface-gray-1 text-ink-gray-4'
					"
					:tabindex="value === t ? 0 : -1"
					:aria-disabled="!can(t) || undefined"
					:aria-pressed="value === t"
					:aria-label="can(t) ? LABELS[t] : `${LABELS[t]}: ${why(t)}`"
					:data-chart-type="t"
					@click="!can(t) || emit('pick', t)"
				>
					<span :class="ICONS[t]" class="size-4" aria-hidden="true" />
					<span>{{ LABELS[t] }}</span>
				</button>
			</Tooltip>
		</TooltipProvider>
	</div>
</template>
