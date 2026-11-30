<script setup>
// A control of the dashboard's bar (grammar D1): a frappe-ui Button that opens the step picker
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
	width: { type: Number, default: 272 },
	hints: { type: Boolean, default: true },
	variant: { type: String, default: "subtle" },
	icon: { type: String, default: null },
	label: { type: String, default: "" },
	// what the control is, for a screen reader and the tooltip: "Period: This year"
	name: { type: String, default: "" },
});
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
		v-bind="$attrs"
		ref="button"
		:variant="variant"
		:icon-left="icon || undefined"
		icon-right="lucide-chevron-down"
		:aria-label="name || label"
		:aria-expanded="Boolean(open)"
		aria-haspopup="dialog"
		:class="open ? '!bg-surface-gray-3' : ''"
		@click="toggle"
	>
		<slot>{{ label }}</slot>
	</Button>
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
