<script setup>
// A section of the builder panel: its title with a chevron that folds it, a + on the right, and
// its rows. An empty section is its title and its +.
import { ref } from "vue";
import { Button } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

const props = defineProps({
	title: { type: String, required: true },
	// false: a section that does not fold (Source)
	foldable: { type: Boolean, default: true },
	folded: { type: Boolean, default: false },
	// show the + ; it emits `add` with itself, so the host opens its menu beside it
	can_add: { type: Boolean, default: false },
	add_label: { type: String, default: "" },
	add_disabled: { type: Boolean, default: false },
	// the + is open: it stays pressed
	adding: { type: Boolean, default: false },
	data_section: { type: String, default: null },
});
const emit = defineEmits(["add"]);

const is_folded = ref(props.folded);
</script>

<template>
	<section
		class="flex flex-col gap-2 border-b border-outline-gray-1 py-3 last:border-b-0"
		:data-section="data_section || title"
	>
		<div class="flex h-6 items-center gap-1">
			<Button
				v-if="foldable"
				variant="ghost"
				size="sm"
				class="-ml-2 !font-semibold !text-ink-gray-8"
				:label="title"
				:icon-right="is_folded ? 'lucide-chevron-right' : 'lucide-chevron-down'"
				:aria-expanded="!is_folded"
				@click="is_folded = !is_folded"
			/>
			<span v-else class="text-sm font-semibold text-ink-gray-8">{{ title }}</span>
			<span class="flex-1" />
			<slot name="actions" />
			<Button
				v-if="can_add"
				variant="ghost"
				icon="lucide-plus"
				:class="adding ? '!bg-surface-gray-3' : ''"
				:aria-label="add_label || __('Add')"
				:tooltip="add_label || __('Add')"
				:disabled="add_disabled"
				:data-section-add="data_section || title"
				@click="emit('add', $event.currentTarget)"
			/>
		</div>
		<div v-if="!is_folded && $slots.default" class="flex flex-col gap-1.5">
			<slot />
		</div>
	</section>
</template>
