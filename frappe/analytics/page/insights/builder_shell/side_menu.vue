<script setup>
// A menu beside the builder panel: it opens left of the row that opened it, over the
// result, so the panel stays whole behind it; a deeper level opens left of its parent menu.
// frappe-ui's Popover draws it and closes it (Escape, a click outside, the focus); its reference
// is the row's height on the edge it opens against, so every level lines up on the panel's edge
// whatever opened it, a row in the panel or the section's +.
import { computed, ref } from "vue";
import { Popover } from "frappe-ui";

const props = defineProps({
	// the element that opened it: a panel row, or a row of the menu one level up
	anchor: { type: Object, default: null },
	width: { type: Number, default: 280 },
});
const emit = defineEmits(["close"]);

const GAP = 6;
const open = ref(true);

// the edge it opens against: the parent menu's, else the panel's, else the row's own
const reference = computed(() => {
	const a = props.anchor;
	if (!a?.getBoundingClientRect) return undefined;
	const edge_el = a.closest?.("[data-side-menu]") || a.closest?.("[data-builder-panel]") || a;
	return {
		getBoundingClientRect() {
			const row = a.getBoundingClientRect();
			const left = edge_el.getBoundingClientRect().left;
			return new DOMRect(left, row.top - 4, 0, row.height);
		},
		contextElement: a,
	};
});

function set_open(v) {
	open.value = v;
	if (!v) emit("close");
}
</script>

<template>
	<Popover
		:open="open"
		trigger="manual"
		:reference="reference"
		side="left"
		align="start"
		:offset="GAP"
		@update:open="set_open"
	>
		<div
			data-side-menu
			class="flex max-h-[360px] flex-col overflow-hidden p-1"
			:style="{ width: `${width}px` }"
		>
			<slot />
		</div>
	</Popover>
</template>
