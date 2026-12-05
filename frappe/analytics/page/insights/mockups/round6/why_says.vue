<script setup>
// Choice 29 C (ticket 185): a card or a result that could not be read says so quietly, and "Why?"
// beside it opens the reason: one neutral sentence for a reader; the cause, what to do and one way
// to it for a System Manager.
import { Button, Popover } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

defineProps({
	// {text, detail}
	why: { type: Object, required: true },
	// {label, icon}: a System Manager's way to fix it
	way: { type: Object, required: true },
	manager: { type: Boolean, default: false },
	// a page's result area, not a card: a size up
	page: { type: Boolean, default: false },
});
</script>

<template>
	<div class="flex flex-col items-center gap-1 px-2 text-center" role="status">
		<span
			v-if="page"
			class="lucide-cloud-off mb-2 size-5 text-ink-gray-5"
			aria-hidden="true"
		/>
		<span :class="page ? 'text-base-medium text-ink-gray-8' : 'text-p-sm text-ink-gray-7'">{{
			__("Not available just now")
		}}</span>
		<Popover side="bottom" align="center">
			<template #trigger>
				<Button
					variant="ghost"
					size="sm"
					icon-left="lucide-info"
					:label="__('Why?')"
					data-why
				/>
			</template>
			<div class="flex w-80 flex-col gap-2 p-3 text-left text-p-sm" data-why-says>
				<span :class="manager ? 'text-ink-gray-9' : 'text-ink-gray-7'">{{
					why.text
				}}</span>
				<span v-if="why.detail" class="text-ink-gray-6">{{ why.detail }}</span>
				<Button
					v-if="manager"
					class="self-start"
					:icon-left="way.icon"
					:label="way.label"
				/>
			</div>
		</Popover>
	</div>
</template>
