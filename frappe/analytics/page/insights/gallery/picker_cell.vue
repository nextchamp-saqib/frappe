<script setup>
// A gallery cell that opens the step picker the way the panel does: from a section's + or from
// an item, at the panel's width. What is picked is written back into the item, so a second
// open is "on a value".
import { computed, ref } from "vue";
import { translate as __ } from "@framework/ui/utils";

import Item from "../builder_shell/item.vue";
import PickerPopover from "../builder_shell/picker_popover.vue";
import Section from "../builder_shell/section.vue";
import { filter_summary } from "../builder_shell/item_summary.js";
import DaysEditor from "./days_editor.vue";

const props = defineProps({
	title: { type: String, default: "Filters" },
	empty: { type: String, default: "All invoices" },
	// the item the section holds: { icon, label, value, key, current: [...], value_now }
	item: { type: Object, default: null },
	root: { type: Function, required: true },
	// open from the item at this depth along its current choice (a filter: 1, its condition)
	open_depth: { type: Number, default: 0 },
	placement: { type: String, default: "below" },
	add_disabled: { type: String, default: "" },
	add_label: { type: String, default: "" },
	hints: { type: Boolean, default: true },
	divider: { type: Boolean, default: false },
});

const held = ref(props.item ? { ...props.item } : null);
const open = ref(null);
const level = ref(null);

function from_add({ anchor, opener }) {
	level.value = props.root();
	open.value = { anchor, opener, current: [], depth: 0, value: null };
}
function from_item(el) {
	level.value = props.root();
	const anchor = el.closest("section")?.querySelector("[data-section-head]") || el;
	open.value = {
		anchor,
		opener: el,
		current: held.value?.current || [],
		depth: props.open_depth,
		value: held.value?.value_now ?? null,
	};
}
function kind_of(f) {
	const t = f?.fieldtype;
	if (t === "Date" || t === "Datetime") return "date";
	if (["Currency", "Float", "Int", "Percent"].includes(t)) return "number";
	return "list";
}
function pick({ item, value, path }) {
	const fieldish = path[path.length - 1] || item;
	const f = fieldish?.field;
	const text =
		value === undefined || value?.label
			? { text: "", more: 0 }
			: value?.between
			? { text: value.between.join(" to "), more: 0 }
			: filter_summary(value, {
					kind: kind_of(f),
					fmt: (v) => new Intl.NumberFormat("en-IN").format(v),
			  });
	// a step that names what is picked under it ("Sum of…" → "Sum of Grand Total") gives the
	// item its name, and the field's hint ("invoice currency") is its value (I2)
	const namer = path.find((p) => p.name);
	const named = namer && path[path.length - 1] !== namer;
	held.value = {
		icon: named ? namer.icon : fieldish?.icon,
		label: named
			? namer.name(fieldish)
			: value?.label || path.map((p) => p.label).join(" › ") || item?.label,
		value: named && !text.text ? { text: fieldish.hint || "", more: 0 } : text,
		current: path.map((p) => p.key),
		value_now: value ?? null,
		key: path.map((p) => p.key).join("."),
	};
}
const anchor_width = computed(() => (props.placement === "below" ? "anchor" : 272));
</script>

<template>
	<!-- the hairline under a section is on the cell: each cell holds one section (S1) -->
	<div
		class="w-[272px]"
		:class="divider ? 'border-b border-outline-gray-1' : ''"
		data-picker-cell
	>
		<Section
			:title="title"
			:empty="empty"
			:count="held ? 1 : 0"
			:adding="!!open && !open.current.length"
			:add_disabled="add_disabled"
			:add_label="add_label"
			:divider="false"
			@add="from_add"
		>
			<Item
				v-if="held"
				:icon="held.icon"
				:label="held.label"
				:value="held.value"
				:active="!!open && !!open.current.length"
				:focus_key="`gallery:${title}`"
				@open="from_item"
				@remove="held = null"
			/>
		</Section>
		<PickerPopover
			v-if="open"
			:anchor="open.anchor"
			:opener="open.opener"
			:placement="placement"
			:width="anchor_width"
			:root="level"
			:current="open.current"
			:value="open.value"
			:open_depth="open.depth"
			:hints="hints"
			@pick="pick"
			@close="open = null"
		>
			<template #editor="{ pick_field, done }">
				<DaysEditor :pick_field="pick_field" :done="done" />
			</template>
		</PickerPopover>
	</div>
</template>
