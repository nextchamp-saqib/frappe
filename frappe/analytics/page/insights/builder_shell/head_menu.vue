<script setup>
// A menu under a button of the page head (Add to Dashboard, About). The head is the host's
// (decision 0010), so the button is outside the island: frappe-ui's Popover is placed against
// its box, under it and start-aligned as every picker opens (grammar P2, critic 6 #37; the popper
// moves it in only where the window ends), and closes as any Popover does (Escape, a click
// outside, the focus).
import { computed, ref } from "vue";
import { Popover } from "frappe-ui";

const props = defineProps({
	// the head's button that opened it
	anchor: { type: Object, default: null },
	width: { type: Number, default: 260 },
});
const emit = defineEmits(["close"]);

const open = ref(true);

const reference = computed(() => {
	const a = props.anchor;
	if (!a?.getBoundingClientRect) return undefined;
	return { getBoundingClientRect: () => a.getBoundingClientRect(), contextElement: a };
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
		side="bottom"
		align="start"
		:offset="4"
		@update:open="set_open"
	>
		<div
			data-head-menu
			class="flex max-h-[360px] flex-col overflow-hidden"
			:style="{ width: `${width}px` }"
		>
			<slot />
		</div>
	</Popover>
</template>
