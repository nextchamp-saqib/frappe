<script setup>
// The panel's Chart tab: the chart type as a grid of three a row, Title; Description
// (folded); X Axis › Title; Y Axis › Title, Y-Min; Data labels. Options are chart_config.js's.
import { Button, Switch, TextInput, Textarea } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import PanelSection from "./panel_section.vue";

const props = defineProps({
	chart_type: { type: String, default: "Bar" },
	options: { type: Object, default: () => ({}) },
	// the value axis's name when no title is given ("Count")
	y_placeholder: { type: String, default: "" },
	// types this result can draw
	types: { type: Array, default: () => ["Bar", "Row", "Line", "Donut", "Number", "Table"] },
});
const emit = defineEmits(["update:chart_type", "update:options"]);

const ICONS = {
	Bar: "lucide-chart-column",
	Row: "lucide-chart-bar",
	Line: "lucide-chart-line",
	Donut: "lucide-chart-pie",
	Number: "lucide-hash",
	Table: "lucide-table",
};
const ORDER = ["Bar", "Row", "Line", "Donut", "Number", "Table"];

function set(key, value) {
	const next = { ...props.options, [key]: value };
	if (value === "" || value === null || value === false) delete next[key];
	emit("update:options", next);
}
</script>

<template>
	<div class="flex flex-col" data-chart-tab>
		<PanelSection :title="__('Chart')">
			<div class="grid grid-cols-3 gap-1">
				<Button
					v-for="t in ORDER"
					:key="t"
					:variant="chart_type === t ? 'outline' : 'subtle'"
					:icon-left="ICONS[t]"
					:label="__(t)"
					class="!justify-start !gap-1.5 !px-1.5"
					:disabled="!types.includes(t)"
					:aria-pressed="chart_type === t"
					:data-chart-type="t"
					@click="emit('update:chart_type', t)"
				/>
			</div>
			<label class="grid grid-cols-[5rem_1fr] items-center gap-2 pt-1">
				<span class="text-sm text-ink-gray-5">{{ __("Title") }}</span>
				<TextInput
					:model-value="options.title || ''"
					:placeholder="__('Title')"
					:debounce="400"
					data-option="title"
					@update:model-value="(v) => set('title', String(v).trim())"
				/>
			</label>
		</PanelSection>
		<PanelSection :title="__('Description')" :folded="!options.description">
			<Textarea
				:model-value="options.description || ''"
				:rows="3"
				:debounce="400"
				data-option="description"
				@update:model-value="(v) => set('description', String(v).trim())"
			/>
		</PanelSection>
		<PanelSection :title="__('X Axis')">
			<label class="grid grid-cols-[5rem_1fr] items-center gap-2">
				<span class="text-sm text-ink-gray-5">{{ __("Title") }}</span>
				<TextInput
					:model-value="options.x_label || ''"
					:placeholder="__('Title')"
					:debounce="400"
					data-option="x_label"
					@update:model-value="(v) => set('x_label', String(v).trim())"
				/>
			</label>
		</PanelSection>
		<PanelSection :title="__('Y Axis')">
			<label class="grid grid-cols-[5rem_1fr] items-center gap-2">
				<span class="text-sm text-ink-gray-5">{{ __("Title") }}</span>
				<TextInput
					:model-value="options.y_label || ''"
					:placeholder="y_placeholder || __('Title')"
					:debounce="400"
					data-option="y_label"
					@update:model-value="(v) => set('y_label', String(v).trim())"
				/>
			</label>
			<label class="grid grid-cols-[5rem_1fr] items-center gap-2">
				<span class="text-sm text-ink-gray-5">{{ __("Y-Min") }}</span>
				<TextInput
					class="!w-20"
					type="number"
					:model-value="options.y_min ?? ''"
					placeholder="0"
					:debounce="400"
					data-option="y_min"
					@update:model-value="
						(v) => set('y_min', v === '' || v === null ? '' : Number(v))
					"
				/>
			</label>
		</PanelSection>
		<div class="flex items-center justify-between py-3">
			<span class="text-base text-ink-gray-8">{{ __("Data labels") }}</span>
			<Switch
				:model-value="Boolean(options.show_values)"
				data-option="show_values"
				@update:model-value="(v) => set('show_values', v)"
			/>
		</div>
	</div>
</template>
