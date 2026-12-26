<template>
	<!-- the icon of a small line. Where the line opens (`open` not null) and no chevron follows its words, it gives way to a chevron under the pointer or the
	     keyboard (the line is the `group`, or holds its press), and to the turned chevron while open -->
	<span class="relative block size-3.5" aria-hidden="true">
		<component
			:is="typeof icon === 'string' ? 'span' : icon"
			class="flow-line-icon block size-3.5 transition-opacity"
			:class="[typeof icon === 'string' && icon, open && 'opacity-0', open === false && 'group-hover:opacity-0 group-focus-visible:opacity-0 group-has-[>[data-fold-line]:focus-visible]:opacity-0']"
		/>
		<span
			v-if="open !== null"
			class="flow-line-opens lucide-chevron-right absolute inset-0 size-3.5 transition-[opacity,transform]"
			:class="open ? 'rotate-90 opacity-100' : 'opacity-0 group-hover:opacity-100 group-focus-visible:opacity-100 group-has-[>[data-fold-line]:focus-visible]:opacity-100'"
		/>
	</span>
</template>

<script setup>
defineProps({
	// an icon class, or a component that draws one
	icon: { type: [String, Object], required: true },
	open: { type: Boolean, default: null },
})
</script>
