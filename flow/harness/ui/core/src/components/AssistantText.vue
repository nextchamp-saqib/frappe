<template>
	<MarkdownContent :text="block.text" :still-typing="provisional" class="flow-prose text-ink-gray-8" />
</template>

<script setup>
import MarkdownContent from "./MarkdownContent.vue"

defineProps({
	block: { type: Object, required: true },
	provisional: Boolean, // still streaming in: a long list stays whole until the reply ends
})
</script>
