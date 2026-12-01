<script setup>
// ‹ › for a table wider than its box (list_table.vue): beside the table, never over it, so they
// cover no head (critic 6 #32). Both stay in place while it scrolls; the one with nothing more
// that way is off. A fade alone is missed, and an overlay scrollbar hides at rest.
import { Button } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

defineProps({
	left: { type: Boolean, default: false },
	right: { type: Boolean, default: false },
});
const emit = defineEmits(["slide"]);
</script>

<template>
	<div class="flex shrink-0 gap-1" data-scroll-buttons>
		<Button
			size="sm"
			variant="outline"
			icon="lucide-chevron-left"
			:aria-label="__('Scroll left')"
			:disabled="!left"
			data-scroll-button="left"
			@click="emit('slide', -1)"
		/>
		<Button
			size="sm"
			variant="outline"
			icon="lucide-chevron-right"
			:aria-label="__('Scroll right')"
			:disabled="!right"
			data-scroll-button="right"
			@click="emit('slide', 1)"
		/>
	</div>
</template>
