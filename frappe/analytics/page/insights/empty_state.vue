<script setup>
// An empty or failed state, drawn as Desk's own frappe-ui pages draw theirs (the Notifications
// page): a dashed box, an icon on a grey tile, a title and a line under it. frappe-ui has no
// EmptyState component yet; this is the pattern to move there.
defineProps({
	icon: { type: String, default: "lucide-inbox" },
	title: { type: String, required: true },
	description: { type: String, default: "" },
	// no box: for a state inside something that already has one, such as a card
	bare: { type: Boolean, default: false },
});
</script>

<template>
	<div
		class="flex flex-col items-center justify-center px-6 text-center"
		:class="
			bare ? 'h-full py-4' : 'rounded-4 border border-dashed border-outline-gray-2 py-12'
		"
	>
		<div class="grid size-10 place-items-center rounded-4 bg-surface-gray-2">
			<span :class="icon" class="size-5 text-ink-gray-5" aria-hidden="true" />
		</div>
		<div class="mt-3 text-base-medium text-ink-gray-8">{{ title }}</div>
		<div v-if="description" class="mt-1 max-w-md text-p-base text-ink-gray-5">
			{{ description }}
		</div>
		<div v-if="$slots.default" class="mt-4 flex items-center gap-2">
			<slot />
		</div>
	</div>
</template>
