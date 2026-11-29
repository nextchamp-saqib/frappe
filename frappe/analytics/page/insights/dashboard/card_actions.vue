<script setup>
// A card's controls in its header row: in Edit its grip and its ×, always in view (N1); else the
// ⋯ menu. A small spinner while the card reloads over what it shows.
import { Button, Dropdown, LoadingIndicator } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

defineProps({
	title: { type: String, default: "" },
	editing: { type: Boolean, default: false },
	loading: { type: Boolean, default: false },
	menu: { type: Array, default: null },
});
const emit = defineEmits(["grip", "remove"]);
</script>

<template>
	<div class="flex items-center gap-1" @click.stop>
		<LoadingIndicator v-if="loading" class="size-3.5 text-ink-gray-4" />
		<template v-if="editing">
			<span
				class="lucide-grip-vertical size-4 shrink-0 cursor-grab text-ink-gray-4"
				:title="__('Drag to move')"
				aria-hidden="true"
				data-grip
				@pointerdown="emit('grip')"
			/>
			<Button
				variant="ghost"
				size="sm"
				icon="lucide-x"
				:tooltip="__('Remove from dashboard')"
				:aria-label="__('Remove {0} from the dashboard', [title])"
				data-card-remove
				@click="emit('remove')"
			/>
		</template>
		<Dropdown v-else-if="menu" :options="menu" align="end">
			<template #trigger>
				<Button
					variant="ghost"
					size="sm"
					icon="lucide-more-horizontal"
					:aria-label="__('{0}: menu', [title])"
					data-card-menu
				/>
			</template>
		</Dropdown>
	</div>
</template>
