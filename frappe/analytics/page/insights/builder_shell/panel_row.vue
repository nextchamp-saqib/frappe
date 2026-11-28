<script setup>
// A row of the builder panel: a grey control with an icon, a name and a value, and on hover a ⋯
// and a × beside the value (they keep their room at rest, so a click on the value never lands on ×). `label` puts a label over it (a filter: the field over its value). A click emits
// `open` with the control, so the host opens its menu beside it. The control is our own: frappe-ui's
// Button cannot hold the × and ⋯ buttons, and ItemListRow is a menu's row, not a grey control.
import { Button } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

const props = defineProps({
	icon: { type: String, default: null },
	name: { type: String, default: "" },
	// the value, at the right in grey ("Month")
	value: { type: String, default: "" },
	// a label over the control: a filter row
	label: { type: String, default: "" },
	placeholder: { type: String, default: "" },
	removable: { type: Boolean, default: false },
	// show a ⋯ on hover; emits `menu`
	has_menu: { type: Boolean, default: false },
	menu_disabled: { type: Boolean, default: false },
	active: { type: Boolean, default: false },
	data_row: { type: String, default: null },
});
const emit = defineEmits(["open", "remove", "menu"]);
</script>

<template>
	<div class="flex flex-col gap-1" :data-row="data_row || name || label">
		<span v-if="label" class="truncate text-xs text-ink-gray-5">{{ label }}</span>
		<div
			role="button"
			tabindex="0"
			class="group/ctl flex h-7 min-w-0 cursor-pointer items-center gap-2 rounded-3 bg-surface-gray-2 px-2 text-base text-ink-gray-8 hover:bg-surface-gray-3"
			:class="active ? 'ring-2 ring-outline-gray-3' : ''"
			data-panel-row
			@click="emit('open', $event.currentTarget)"
			@keydown.enter.prevent="emit('open', $event.currentTarget)"
		>
			<span v-if="icon" :class="icon" class="size-4 shrink-0 text-ink-gray-5" />
			<span class="min-w-0 flex-1 truncate" :class="name ? '' : 'text-ink-gray-4'">
				{{ name || placeholder }}
			</span>
			<span v-if="value" class="max-w-[45%] shrink-0 truncate text-sm text-ink-gray-5">{{
				value
			}}</span>
			<Button
				v-if="has_menu"
				variant="ghost"
				size="sm"
				icon="lucide-ellipsis"
				class="invisible !size-5 group-hover/ctl:visible"
				:aria-label="__('Menu')"
				:tooltip="menu_disabled ? __('Coming in a later build') : __('Menu')"
				:disabled="menu_disabled"
				@click.stop="emit('menu', $event.currentTarget)"
			/>
			<Button
				v-if="removable"
				variant="ghost"
				size="sm"
				icon="lucide-x"
				class="invisible !size-5 group-hover/ctl:visible"
				:aria-label="__('Remove')"
				:tooltip="__('Remove')"
				data-row-remove
				@click.stop="emit('remove')"
			/>
		</div>
	</div>
</template>
