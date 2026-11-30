<script setup>
// The shades at the edges a box scrolls toward (scroll_edges.js): over its parent, which is
// `relative`, in the surface the box sits on.
defineProps({
	left: { type: Boolean, default: false },
	right: { type: Boolean, default: false },
	bottom: { type: Boolean, default: false },
	// the surface under the box, so the shade fades into it
	surface: { type: String, default: "from-surface-base" },
});
</script>

<template>
	<div
		v-if="left"
		class="pointer-events-none absolute inset-y-0 left-0 w-10 bg-gradient-to-r to-transparent"
		:class="surface"
		aria-hidden="true"
		data-scroll-shade="left"
	/>
	<div
		v-if="right"
		class="pointer-events-none absolute inset-y-0 right-0 w-10 bg-gradient-to-l to-transparent"
		:class="surface"
		aria-hidden="true"
		data-scroll-shade="right"
	/>
	<div
		v-if="bottom"
		class="pointer-events-none absolute inset-x-0 bottom-0 h-10 bg-gradient-to-t to-transparent"
		:class="surface"
		aria-hidden="true"
		data-scroll-shade="bottom"
	/>
</template>
