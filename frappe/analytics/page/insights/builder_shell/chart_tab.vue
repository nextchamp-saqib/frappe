<script setup>
// The panel's Chart tab, on the panel's sections (grammar S1): Chart (its type, three a row, a
// type this result cannot draw disabled with why; Title, the chart's name as its placeholder;
// Description), X Axis › Title, Y Axis › Title and Y-Min, Show (data labels, stacked bars, a
// donut's slices before Others). Options are chart_config.js's.
import { Button, Switch, TextInput, Textarea } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import Section from "./section.vue";

const props = defineProps({
	chart_type: { type: String, default: "Bar" },
	options: { type: Object, default: () => ({}) },
	// the value axis's name when no title is given ("Count")
	y_placeholder: { type: String, default: "" },
	// the title's placeholder: the chart's own name, which it shows when no title is given
	title_placeholder: { type: String, default: "" },
	// types this result can draw
	types: { type: Array, default: () => ["Bar", "Row", "Line", "Donut", "Number", "Table"] },
	// why a type is not in `types`, said on it
	why_not: { type: String, default: "" },
	// the result splits its series (a second grouping): bars can stack
	split: { type: Boolean, default: false },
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
const AXES = ["Bar", "Row", "Line"];

function set(key, value) {
	const next = { ...props.options, [key]: value };
	if (value === "" || value === null || value === false) delete next[key];
	emit("update:options", next);
}
</script>

<template>
	<div class="flex flex-col" data-chart-tab>
		<Section :title="__('Chart')" :can_add="false" :count="1">
			<div class="grid grid-cols-3 gap-1" role="group" :aria-label="__('Chart type')">
				<Button
					v-for="t in ORDER"
					:key="t"
					:variant="chart_type === t ? 'outline' : 'subtle'"
					:icon-left="ICONS[t]"
					:label="__(t)"
					class="!justify-start !gap-1.5 !px-1.5"
					:disabled="!types.includes(t)"
					:tooltip="!types.includes(t) ? why_not || undefined : undefined"
					:aria-pressed="chart_type === t"
					:data-chart-type="t"
					@click="emit('update:chart_type', t)"
				/>
			</div>
			<label class="grid grid-cols-[5rem_1fr] items-center gap-2 pt-1">
				<span class="text-sm text-ink-gray-5">{{ __("Title") }}</span>
				<TextInput
					:model-value="options.title || ''"
					:placeholder="title_placeholder || __('Title')"
					:debounce="400"
					data-option="title"
					@update:model-value="(v) => set('title', String(v).trim())"
				/>
			</label>
			<label class="grid grid-cols-[5rem_1fr] items-start gap-2">
				<span class="pt-1.5 text-sm text-ink-gray-5">{{ __("Description") }}</span>
				<Textarea
					:model-value="options.description || ''"
					:rows="2"
					:debounce="400"
					data-option="description"
					@update:model-value="(v) => set('description', String(v).trim())"
				/>
			</label>
		</Section>
		<template v-if="AXES.includes(chart_type)">
			<Section :title="__('X Axis')" :can_add="false" :count="1">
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
			</Section>
			<Section :title="__('Y Axis')" :can_add="false" :count="1">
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
			</Section>
		</template>
		<Section
			v-if="chart_type !== 'Table' && chart_type !== 'Number'"
			:title="__('Show')"
			:can_add="false"
			:count="1"
		>
			<label class="flex h-7 items-center justify-between">
				<span class="text-base text-ink-gray-8">{{ __("Data labels") }}</span>
				<Switch
					:model-value="Boolean(options.show_values)"
					data-option="show_values"
					@update:model-value="(v) => set('show_values', v)"
				/>
			</label>
			<label
				v-if="split && (chart_type === 'Bar' || chart_type === 'Row')"
				class="flex h-7 items-center justify-between"
			>
				<span class="text-base text-ink-gray-8">{{ __("Stacked") }}</span>
				<Switch
					:model-value="Boolean(options.stacked)"
					data-option="stacked"
					@update:model-value="(v) => set('stacked', v)"
				/>
			</label>
			<label
				v-if="chart_type === 'Donut'"
				class="grid grid-cols-[1fr_5rem] items-center gap-2"
			>
				<span class="text-base text-ink-gray-8">{{ __("Slices before Others") }}</span>
				<TextInput
					type="number"
					:model-value="options.max_series ?? ''"
					:placeholder="__('All')"
					:debounce="400"
					data-option="max_series"
					@update:model-value="
						(v) =>
							set('max_series', v === '' || v === null ? '' : Math.max(1, Number(v)))
					"
				/>
			</label>
		</Section>
	</div>
</template>
