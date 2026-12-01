<script setup>
// A control of the dashboard's bar (grammar D1): a trigger that opens the step picker
// under it (P1, P2). `root` builds the picker's first level when it opens; `current` and `value`
// open it on what the control holds now (A1). Closing gives the focus back to the button (A3).
import { ref, shallowRef } from "vue";
import { Button } from "frappe-ui";

defineOptions({ inheritAttrs: false });

import PickerPopover from "../builder_shell/picker_popover.vue";

const props = defineProps({
	root: { type: Function, required: true },
	current: { type: Array, default: () => [] },
	value: { default: null },
	open_depth: { type: Number, default: 0 },
	// unset, the one picker width (picker_popover.vue's); wider only for a step that names cards
	width: { type: Number, default: undefined },
	hints: { type: Boolean, default: true },
	variant: { type: String, default: "subtle" },
	icon: { type: String, default: null },
	label: { type: String, default: "" },
	// what the control is, for a screen reader and the tooltip: "Period: This year"
	name: { type: String, default: "" },
	// an action ("+ Filter") is a Button; a control that holds a value is a trigger with a chevron
	action: { type: Boolean, default: false },
});
// A value's trigger is Combobox's (critic 4 #15), not a Combobox: the bar opens the step picker,
// which Combobox's listbox cannot hold. frappe-ui exports no trigger classes, so these are
// Combobox's own at size sm, variant subtle (frappe-ui 1.0.2, components/shared/selection/utils.ts:
// triggerBaseClassesFocusVisible, triggerSizeClasses, inputFontSizeClasses, triggerVariantClasses).
const TRIGGER = {
	base: "relative inline-flex items-center gap-2 text-left text-ink-gray-7 transition-[background-color,border-color,box-shadow] duration-150 ease-[cubic-bezier(0.23,1,0.32,1)] data-[state=open]:focus-ring outline-none focus-visible:focus-ring min-h-7 rounded-4 px-2 text-base justify-between",
	subtle: "border border-[--surface-gray-2] bg-surface-gray-2 hover:border-outline-elevation-2 hover:bg-surface-gray-3",
	ghost: "border border-transparent bg-transparent hover:bg-surface-gray-3 focus-within:bg-surface-gray-3",
};
const emit = defineEmits(["pick", "close"]);

const button = ref(null);
const open = shallowRef(null);
// a press on the button while the picker is open closes it as a click outside; the click that
// follows must not open it again
let closed_at = 0;
function close() {
	open.value = null;
	closed_at = performance.now();
	emit("close");
}
function toggle() {
	if (open.value) return close();
	if (performance.now() - closed_at < 300) return;
	const el = button.value?.$el || button.value;
	open.value = { el, level: props.root() };
}
function pick(e) {
	emit("pick", e);
}
// asked by the control itself (a step that opens again after a pick): not a click after a close
defineExpose({
	open() {
		if (open.value) return;
		closed_at = 0;
		toggle();
	},
});
</script>

<template>
	<Button
		v-if="action"
		v-bind="$attrs"
		ref="button"
		:variant="variant"
		:icon-left="icon || undefined"
		:aria-label="name || label"
		:aria-expanded="Boolean(open)"
		aria-haspopup="dialog"
		@click="toggle"
	>
		<slot>{{ label }}</slot>
	</Button>
	<button
		v-else
		v-bind="$attrs"
		ref="button"
		type="button"
		:class="[TRIGGER.base, TRIGGER[variant] || TRIGGER.subtle]"
		:data-state="open ? 'open' : 'closed'"
		:aria-label="name || label"
		:aria-expanded="Boolean(open)"
		aria-haspopup="dialog"
		@click="toggle"
	>
		<span
			v-if="icon"
			:class="icon"
			class="size-4 shrink-0 text-ink-gray-6"
			aria-hidden="true"
		/>
		<span class="flex min-w-0 flex-1 items-center truncate font-normal leading-tighter">
			<slot>{{ label }}</slot>
		</span>
		<span
			class="lucide-chevron-down size-4 shrink-0 text-ink-gray-4 transition-transform duration-200 ease-[cubic-bezier(0.23,1,0.32,1)]"
			:class="open ? 'rotate-180' : ''"
			aria-hidden="true"
		/>
	</button>
	<PickerPopover
		v-if="open"
		:anchor="open.el"
		:opener="open.el"
		:root="open.level"
		:current="current"
		:value="value"
		:open_depth="open_depth"
		:width="width"
		:hints="hints"
		@pick="pick"
		@close="close"
	/>
</template>
