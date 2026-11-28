<script setup>
// Columns, from the table head's settings icon: the shown columns, each with a ×, and Add Column,
// which opens the field picker further left.
import { ref } from "vue";
import { Button, ItemListRow } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import Picker from "./picker.vue";
import SideMenu from "./side_menu.vue";

const props = defineProps({
	anchor: { type: Object, default: null },
	// [{name, label}]
	columns: { type: Array, default: () => [] },
	own: { type: Array, default: () => [] },
	deeper: { type: Array, default: () => [] },
	related: { type: Array, default: () => [] },
	self: { type: String, default: null },
});
const emit = defineEmits(["remove", "add", "close"]);
const adding = ref(null);
</script>

<template>
	<SideMenu :anchor="anchor" :width="260" @close="emit('close')">
		<div class="min-h-0 flex-1 overflow-y-auto" data-columns-menu>
			<ItemListRow v-for="c in columns" :key="c.name" class="text-base">
				<span class="block truncate">{{ c.label }}</span>
				<template v-if="columns.length > 1" #suffix>
					<Button
						variant="ghost"
						size="sm"
						icon="lucide-x"
						class="!size-5"
						:aria-label="__('Remove')"
						:tooltip="__('Remove')"
						@click="emit('remove', c.name)"
					/>
				</template>
			</ItemListRow>
		</div>
		<div class="mt-1 shrink-0 border-t border-outline-gray-1 pt-1">
			<ItemListRow
				as="button"
				type="button"
				class="cursor-pointer text-left text-base"
				data-menu-row
				:active="Boolean(adding)"
				@click="adding = $event.currentTarget"
			>
				<template #prefix><span class="lucide-plus size-4 text-ink-gray-6" /></template>
				{{ __("Add Column") }}
				<template #suffix
					><span class="lucide-chevron-right size-4 text-ink-gray-5"
				/></template>
			</ItemListRow>
		</div>
	</SideMenu>
	<Picker
		v-if="adding"
		:anchor="adding"
		:own="own"
		:deeper="deeper"
		:related="related"
		:self="self"
		:accept="(f) => !columns.some((c) => c.name === f.fieldname)"
		with_related
		@pick="(f) => ((adding = null), emit('add', f))"
		@close="adding = null"
	/>
</template>
