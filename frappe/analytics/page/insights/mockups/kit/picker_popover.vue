<script setup>
// The step picker in frappe-ui's Popover, against the item (or the +) that opened it.
//   placement "below": under its anchor, as frappe-ui's Combobox and Dropdown open
//   placement "beside": left of the panel, over the result, its top on the anchor's row
// A caller may give its own `editor` slot for editor steps; without one, a step is a condition.
// Closing gives the focus back to the anchor, so the keyboard goes on from where it was.
import { computed } from "vue";
import { Popover } from "frappe-ui";

import Condition from "./condition.vue";
import StepPicker from "./step_picker.vue";

const props = defineProps({
	anchor: { type: Object, default: null },
	placement: { type: String, default: "below" },
	width: { type: Number, default: 272 },
	root: { type: Object, required: true },
	current: { type: Array, default: () => [] },
	// the current value of the condition step
	value: { default: null },
	open_depth: { type: Number, default: 0 },
	align: { type: String, default: "start" },
});
const emit = defineEmits(["pick", "close"]);

const reference = computed(() => {
	const a = props.anchor;
	if (!a?.getBoundingClientRect) return undefined;
	// a section's + : the popover hangs under the section's heading, on the items' left edge
	if (props.placement !== "beside") return a.hasAttribute?.("data-add") ? a.parentElement : a;
	const edge = a.closest?.("[data-panel]") || a;
	return {
		getBoundingClientRect() {
			const row = a.getBoundingClientRect();
			const left = edge.getBoundingClientRect().left;
			return new DOMRect(left, row.top - 4, 0, row.height);
		},
		contextElement: a,
	};
});

function set_open(v) {
	if (v) return;
	emit("close");
	props.anchor?.focus?.();
}
function pick(e) {
	emit("pick", e);
	emit("close");
	props.anchor?.focus?.();
}
</script>

<template>
	<Popover
		v-if="anchor"
		:open="true"
		trigger="manual"
		:reference="reference"
		:side="placement === 'beside' ? 'left' : 'bottom'"
		:align="align"
		:offset="placement === 'beside' ? 8 : 4"
		@update:open="set_open"
	>
		<template #trigger><span class="hidden" /></template>
		<div :style="{ width: width + 'px' }">
			<StepPicker :root="root" :current="current" :open_depth="open_depth" @pick="pick">
				<template #editor="{ level, done, back, crumbs }">
					<!-- a caller's own editor step (a new column's kind, a formula); else a filter's condition -->
					<slot
						v-if="$slots.editor"
						name="editor"
						:level="level"
						:done="done"
						:back="back"
						:crumbs="crumbs"
					/>
					<Condition v-else :field="level.field" :value="value" @done="done" />
				</template>
			</StepPicker>
		</div>
	</Popover>
</template>
