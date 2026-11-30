<script setup>
// A card's controls in its header row: in Edit its grip, its ⋯ (Open in Explore) and its ×,
// always in view (N1); else the ⋯ menu. A small spinner while the card reloads over what it shows. An info mark says why the
// dashboard's bar did not reach the card (grammar U6), and what the reader's User Permissions let them read: a click, a tap or Enter opens the reasons,
// wrapped, since a one-line tooltip runs off a phone's screen.
import { Button, Dropdown, LoadingIndicator, Popover } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

defineProps({
	title: { type: String, default: "" },
	editing: { type: Boolean, default: false },
	loading: { type: Boolean, default: false },
	menu: { type: Array, default: null },
	// what the bar did not reach, and what the reader may read: [{key, why}]
	notes: { type: Array, default: () => [] },
});
const emit = defineEmits(["grip", "remove"]);
</script>

<template>
	<div class="flex items-center gap-1" @click.stop>
		<LoadingIndicator v-if="loading" class="size-3.5 text-ink-gray-4" />
		<Popover v-if="notes.length" align="end">
			<template #trigger>
				<Button
					variant="ghost"
					size="sm"
					icon="lucide-info"
					:aria-label="__('Notes on {0}', [title])"
					data-card-notes
				/>
			</template>
			<ul
				class="flex max-w-[min(18rem,calc(100vw-2rem))] flex-col gap-1.5 p-3 text-p-sm text-ink-gray-7"
				data-card-notes-list
			>
				<li v-for="n in notes" :key="n.key">{{ n.why }}</li>
			</ul>
		</Popover>
		<template v-if="editing">
			<Dropdown v-if="menu?.length" :options="menu" align="end">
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
