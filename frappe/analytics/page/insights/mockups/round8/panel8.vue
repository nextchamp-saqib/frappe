<script setup>
// A small popover for the eighth round's ideas that are not a list (a row of controls, a sort
// panel): frappe-ui's popover surface on the page's body, under its item and right-aligned to it
// (above when there is no room below), so the builder panel's scroll box does not cut it. Closed
// by Escape or a press outside it and its opener (`keep`, a selector); menus it opens count as
// inside.
import { inject, nextTick, onBeforeUnmount, onMounted, ref } from "vue";
import { portalTargetKey } from "frappe-ui";

const props = defineProps({
	anchor: { type: Object, default: null },
	width: { type: Number, default: 280 },
	keep: { type: String, default: "" },
});
const emit = defineEmits(["close"]);
// the island's own portal, inside its shadow root and its styles (ui/island/mount.js)
const target = inject(portalTargetKey, null) || "body";
const el = ref(null);
const pos = ref({ top: 0, left: 0 });
async function place() {
	const r = props.anchor?.getBoundingClientRect?.();
	if (!r) return;
	const left = Math.max(8, r.right - props.width);
	pos.value = { top: r.bottom + 4, left };
	await nextTick();
	const h = el.value?.offsetHeight || 0;
	if (r.bottom + 4 + h > window.innerHeight - 8)
		pos.value = { top: Math.max(8, r.top - 4 - h), left };
}
// a press in a shadow root reaches the window as its host: its path says where it was
function outside(e) {
	const path = e.composedPath().filter((n) => n instanceof Element);
	if (
		path.some(
			(n) =>
				n === el.value ||
				n.getAttribute("role") === "menu" ||
				(props.keep && n.matches(props.keep))
		)
	)
		return;
	emit("close");
}
const esc = (e) => e.key === "Escape" && emit("close");
onMounted(() => {
	place();
	window.addEventListener("pointerdown", outside, true);
	window.addEventListener("keydown", esc);
});
onBeforeUnmount(() => {
	window.removeEventListener("pointerdown", outside, true);
	window.removeEventListener("keydown", esc);
});
</script>

<template>
	<Teleport :to="target">
		<div
			ref="el"
			class="fixed z-50 flex flex-col gap-1 rounded-4 border border-outline-gray-1 bg-surface-elevation-3 p-1.5 shadow-xl"
			:style="{ top: pos.top + 'px', left: pos.left + 'px', width: width + 'px' }"
			data-panel8
		>
			<slot />
		</div>
	</Teleport>
</template>
