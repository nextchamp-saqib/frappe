<script setup>
// A line under a chart or a number that says what it cannot show as set, or what it shows of
// the rows (grammar H1, N3).
defineProps({ note: { type: String, required: true } });
</script>

<template>
	<p class="flex shrink-0 items-start gap-1.5 text-p-sm text-ink-gray-6" data-chart-note>
		<span class="lucide-info mt-0.5 size-3.5 shrink-0 text-ink-gray-5" aria-hidden="true" />
		<span>{{ note }}</span>
	</p>
</template>
