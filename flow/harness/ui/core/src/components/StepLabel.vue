<template>
	<!-- In the reading layout the chevron follows the words. Else it takes the icon's place. -->
	<span class="flow-step-icon relative size-3.5 flex-none self-center text-ink-gray-5">
		<component
			:is="typeof icon === 'string' ? 'span' : icon"
			class="size-3.5 transition-opacity"
			:class="[typeof icon === 'string' && icon, !reading && opens && (open ? 'opacity-0' : 'group-hover:opacity-0')]"
			aria-hidden="true"
		/>
		<span
			v-if="opens && !reading"
			class="lucide-chevron-right absolute inset-0 size-3.5 transition-[opacity,transform]"
			:class="open ? 'rotate-90 opacity-100' : 'opacity-0 group-hover:opacity-100'"
			aria-hidden="true"
		/>
	</span>
	<slot />
	<span
		v-if="opens && reading"
		class="lucide-chevron-right flow-trail ml-1 size-3.5 flex-none self-center text-ink-gray-5 transition-transform"
		:class="open && 'rotate-90'"
		aria-hidden="true"
	/>
</template>

<script setup>
import { inject } from "vue"

defineProps({
	icon: { type: [String, Object], required: true },
	opens: Boolean,
	open: Boolean,
})
const reading = inject("flowReading", false)
</script>
