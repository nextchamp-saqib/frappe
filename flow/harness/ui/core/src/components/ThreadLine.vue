<template>
	<!-- a small line of the thread: an icon in the thread's slot and one line of words. With `open` the whole line is one
	     press, pressed while open; without it, plain text. A `lead` slot holds a link before the words: the press then lies
	     under the line, so the two are side by side and never one inside the other. -->
	<div
		v-if="open !== null && $slots.lead"
		class="flow-line group relative -ml-1.5 flex min-h-6 w-fit min-w-0 max-w-full items-center px-1.5 tabular-nums text-ink-gray-5 has-[>[data-fold-line]:hover]:text-ink-gray-8"
	>
		<span class="flow-slot pointer-events-none relative z-[1]"><LineIcon :icon="icon" :open="reading ? null : open" /></span>
		<span class="relative z-[1] flex flex-none"><slot name="lead" /></span>
		<Button :variant="open ? 'subtle' : 'ghost'" size="xs" class="!absolute !inset-0 !h-auto" :aria-expanded="open" data-fold-line>
			<span class="sr-only">{{ name }}</span>
		</Button>
		<span class="pointer-events-none relative z-[1] flex min-w-0" aria-hidden="true"><slot>{{ label }}</slot></span>
		<span class="lucide-chevron-right flow-trail pointer-events-none relative z-[1] ml-1 size-3.5 flex-none transition-transform" :class="open && 'rotate-90'" aria-hidden="true" />
	</div>
	<Button
		v-else-if="open !== null"
		:variant="open ? 'subtle' : 'ghost'"
		size="xs"
		class="flow-line group relative -ml-1.5 min-w-0 max-w-full !shrink !justify-start !gap-0 tabular-nums !text-ink-gray-5 hover:!text-ink-gray-8"
		:aria-expanded="open"
		data-fold-line
	>
		<template #prefix>
			<span class="flow-slot"><LineIcon :icon="icon" :open="reading ? null : open" /></span>
		</template>
		<slot>{{ label }}</slot>
		<template #suffix><span class="lucide-chevron-right flow-trail ml-1 size-3.5 flex-none transition-transform" :class="open && 'rotate-90'" aria-hidden="true" /></template>
	</Button>
	<div v-else class="flow-line flex min-h-6 min-w-0 items-center text-ink-gray-5">
		<span class="flow-slot"><LineIcon :icon="icon" /></span>
		<slot name="lead" />
		<slot><span class="min-w-0 truncate">{{ label }}</span></slot>
	</div>
</template>

<script setup>
import { Button } from "frappe-ui"
import { inject } from "vue"

import LineIcon from "./LineIcon.vue"

const reading = inject("flowReading", false)

defineProps({
	// an icon class, or a component that draws one
	icon: { type: [String, Object], required: true },
	label: { type: String, default: "" },
	// null: there is nothing to open
	open: { type: Boolean, default: null },
	// what the press is called beside a `lead`, where its words are not inside it
	name: { type: String, default: null },
})
</script>
