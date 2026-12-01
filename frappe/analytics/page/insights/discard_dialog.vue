<script setup>
// "Discard your changes?": the one question a screen asks before it throws away unsaved work, from
// its own Discard or on the way out (leave_guard.js). Every one-question or one-name dialog is md,
// the width of frappe-ui's own dialog.confirm and dialog.prompt.
import { Button, Dialog } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

defineProps({
	open: { type: Boolean, default: false },
	description: { type: String, default: "" },
});
const emit = defineEmits(["update:open", "discard"]);
</script>

<template>
	<Dialog
		size="md"
		:open="open"
		:title="__('Discard your changes?')"
		@update:open="(v) => emit('update:open', v)"
	>
		<p class="text-p-base text-ink-gray-7">{{ description }}</p>
		<template #actions>
			<div class="flex justify-end gap-2">
				<Button
					variant="outline"
					:label="__('Cancel')"
					@click="emit('update:open', false)"
				/>
				<Button
					variant="solid"
					theme="red"
					:label="__('Discard')"
					data-discard-confirm
					@click="emit('discard')"
				/>
			</div>
		</template>
	</Dialog>
</template>
