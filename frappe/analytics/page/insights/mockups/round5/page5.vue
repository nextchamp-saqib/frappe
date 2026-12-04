<script setup>
// A page of the Desk at its real size, for the fifth round (ticket 179): Desk's header (the
// breadcrumb title at the left, the page's buttons at the right, as a Metric's page has them) over
// the page's body. Under `md` the body's parts stack, as Explore and a Metric's page do on a phone.
defineProps({
	title: { type: String, required: true },
	// the list it belongs to, in grey before the title: "Datasets"
	parent: { type: String, default: "" },
	height: { type: Number, default: 600 },
});
</script>

<template>
	<div
		class="flex flex-col overflow-hidden rounded-5 border border-outline-gray-2 bg-surface-base md:h-[var(--frame-h)]"
		:style="{ '--frame-h': height + 'px' }"
		data-frame
	>
		<header
			class="flex min-h-12 shrink-0 flex-wrap items-center gap-2 border-b border-outline-gray-1 px-4 py-2"
			data-page-head
		>
			<div class="flex min-w-0 items-center gap-1.5 text-lg font-semibold">
				<template v-if="parent">
					<span class="shrink-0 text-ink-gray-5">{{ parent }}</span>
					<span class="shrink-0 text-ink-gray-4">/</span>
				</template>
				<span class="truncate text-ink-gray-9" data-page-title>{{ title }}</span>
				<slot name="badge" />
			</div>
			<span class="flex-1" />
			<div class="flex shrink-0 items-center gap-2"><slot name="actions" /></div>
		</header>
		<div class="flex min-h-0 flex-1 flex-col md:flex-row"><slot /></div>
	</div>
</template>
