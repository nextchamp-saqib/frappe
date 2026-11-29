<script setup>
// The step picker in frappe-ui's Popover. Where it opens is one prop (grammar P2, choice 2):
//   placement "below"   under what opened it, start-aligned, 4px down, as Combobox and Dropdown
//                       open; it flips above when there is no room below
//   placement "beside"  left of the panel, over the result, its top on the opener's row
//                       (Saqib's pick of 26 Nov, round 7's way C)
// `anchor` is what it is placed against (a section's heading, so it sits on the items' left edge
// as wide as the items); `opener` is what takes the focus back when it closes (A3).
import { computed, ref } from "vue";
import { Popover } from "frappe-ui";

import StepPicker from "./step_picker.vue";
import { focus_back } from "./focus_back.js";

const props = defineProps({
	anchor: { type: Object, default: null },
	opener: { type: Object, default: null },
	placement: { type: String, default: "below" },
	// a number, or "anchor" to be as wide as what it is placed against
	width: { type: [Number, String], default: 272 },
	root: { type: Object, required: true },
	current: { type: Array, default: () => [] },
	value: { default: null },
	open_depth: { type: Number, default: 0 },
	hints: { type: Boolean, default: true },
});
const emit = defineEmits(["pick", "close"]);

// the opener's page, kept while it is on it: a pick can redraw it, and focus_back finds it again
const page = (props.opener || props.anchor)?.getRootNode?.();
const fallback = props.opener?.closest?.("section")?.querySelector("[data-add]") || null;

const reference = computed(() => {
	const a = props.anchor;
	if (!a?.getBoundingClientRect) return undefined;
	if (props.placement !== "beside") return a;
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
const px = computed(() => {
	if (props.width !== "anchor") return props.width;
	return Math.max(props.anchor?.getBoundingClientRect?.().width || 272, 240);
});
// an editor step is 320px wide (P8)
const wide = ref(false);

// The side is chosen once, at open, from the room there is. Left to the popper, it flips back
// below as soon as a search shortens the list, and the search jumps under the pointer. Opened
// above, it keeps its full height for every step, so its search stays where it was.
const FULL = 440;
function choose_side() {
	if (props.placement === "beside") return { side: "left", height: 0 };
	const r = props.anchor?.getBoundingClientRect?.();
	if (!r) return { side: "bottom", height: 0 };
	const below = window.innerHeight - r.bottom;
	if (below >= FULL || below >= r.top) return { side: "bottom", height: 0 };
	return { side: "top", height: Math.min(FULL, r.top - 14) };
}
const { side, height } = choose_side();

function close() {
	emit("close");
	focus_back(props.opener || props.anchor, { root: page, fallback });
}
function pick(e) {
	emit("pick", e);
	close();
}
</script>

<template>
	<Popover
		v-if="anchor"
		:open="true"
		trigger="manual"
		:reference="reference"
		:side="side"
		align="start"
		:offset="placement === 'beside' ? 8 : 4"
		@update:open="(v) => v || close()"
	>
		<template #trigger><span class="hidden" /></template>
		<div
			class="flex flex-col"
			:style="{
				width: (wide ? Math.max(px, 320) : px) + 'px',
				minHeight: height ? height + 'px' : undefined,
			}"
			data-picker-popover
			:data-side="side"
		>
			<StepPicker
				class="flex-1"
				:root="root"
				:current="current"
				:value="value"
				:open_depth="open_depth"
				:hints="hints"
				@pick="pick"
				@step="wide = $event.kind === 'editor'"
			>
				<template v-if="$slots.editor" #editor="scope">
					<slot name="editor" v-bind="scope" />
				</template>
			</StepPicker>
		</div>
	</Popover>
</template>
