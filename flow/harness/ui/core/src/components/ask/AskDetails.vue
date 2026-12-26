<template>
	<!-- what a yes runs, for an ask its app sent no card for: the host's view of the arguments, else the body or the edits.
	     The host's view fills the box with its own padding, so a table can go edge to edge -->
	<div v-if="view" class="mt-1.5 max-h-[260px] overflow-y-auto rounded-6 border border-outline-gray-1">
		<component :is="view" :arguments="args" v-bind="call ? { call } : {}" />
	</div>
	<pre
		v-else-if="body"
		class="m-0 mt-1.5 max-h-[260px] overflow-auto rounded-6 border border-outline-gray-1 bg-surface-gray-1 px-3.5 py-2 font-mono text-xs leading-[1.7] text-ink-gray-6"
	>{{ body }}</pre>
	<div v-else-if="edits" class="mt-1.5 max-h-[260px] overflow-auto rounded-6 border border-outline-gray-1 bg-surface-gray-1">
		<div v-for="(r, i) in edits" :key="i" :class="i > 0 ? 'border-t border-outline-gray-1' : ''">
			<pre
				class="m-0 grid overflow-auto px-3.5 py-1 font-mono text-xs leading-[1.7]"
			><span v-for="(line, j) in r.old.split('\n')" :key="'o' + j" class="block bg-surface-red-1 text-ink-red-6">- {{ line }}</span><span v-for="(line, j) in r.new.split('\n')" :key="'n' + j" class="block bg-surface-green-1 text-ink-green-6">+ {{ line }}</span></pre>
		</div>
	</div>
</template>

<script setup>
defineProps({
	view: { type: Object, default: null },
	args: { type: Object, required: true },
	// given to a view that declares it
	call: { type: Object, default: null },
	body: { type: String, default: null },
	edits: { type: Array, default: null },
})
</script>
