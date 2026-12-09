<script setup>
// A Frappe site's DocTypes in frappe-ui's own Tree (ticket 240, Saqib on round nine: "should use
// tree view from frappe-ui"): a module, its DocTypes, and (children "under") their child tables;
// a tick on each row, the rows at the right. What a tick takes is run10.js's.
import { computed, ref, watch } from "vue";
import { Checkbox, TextInput, Tree } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import { tick_state, toggle, tree_nodes } from "./run10.js";

const props = defineProps({
	doctypes: { type: Array, required: true },
	// keys picked: "d:Customer", "c:Sales Invoice:Sales Invoice Item"
	picked: { type: Object, required: true },
	// DocTypes already made: ticked and fixed
	made: { type: Array, default: () => [] },
	// DocTypes the last sync changed: a mark at the right
	changed: { type: Array, default: () => [] },
	children: { type: String, default: "under" },
	disabled: { type: Boolean, default: false },
	open: { type: Array, default: () => ["m:Selling", "m:Accounts"] },
});
const emit = defineEmits(["update:picked"]);

const search = ref("");
const nodes = computed(() =>
	tree_nodes(props.doctypes, { children: props.children, search: search.value })
);
const expanded = ref([...props.open]);
// a search opens what it found
watch(search, (q) => {
	if (q.trim()) expanded.value = nodes.value.map((n) => n.key);
	else expanded.value = [...props.open];
});

const locked = computed(() => {
	const out = new Set();
	for (const name of props.made) {
		out.add(`d:${name}`);
		const d = props.doctypes.find((x) => x.name === name);
		for (const [c] of d?.children || []) out.add(`c:${name}:${c}`);
	}
	return out;
});
const ticked = computed(() => new Set([...props.picked, ...locked.value]));
const state = (node) => tick_state(node, ticked.value);
function tick(node) {
	if (props.disabled) return;
	emit("update:picked", toggle(props.picked, node, locked.value));
}
const fixed = (node) => props.disabled || (node.kind !== "module" && locked.value.has(node.key));
const fmt = (n) => Number(n).toLocaleString("en-US");
const count = computed(() => props.doctypes.length);
</script>

<template>
	<div class="flex min-h-0 flex-1 flex-col gap-2" data-tree10>
		<div class="flex items-center gap-3">
			<TextInput
				v-model="search"
				class="w-full"
				:placeholder="__('Search {0} DocTypes', [count])"
				:disabled="disabled"
				data-tree-search
			>
				<template #prefix><span class="lucide-search size-4 text-ink-gray-5" /></template>
			</TextInput>
		</div>
		<div class="min-h-0 flex-1 overflow-y-auto" :class="disabled ? 'opacity-60' : ''">
			<Tree
				v-model:expanded="expanded"
				:nodes="nodes"
				node-key="key"
				guides="lines"
				class="[--tree-row-height:30px]"
			>
				<template #item-prefix="{ node }">
					<span class="flex items-center" @click.stop>
						<Checkbox
							:model-value="state(node) === 'all'"
							:indeterminate="state(node) === 'some'"
							:disabled="fixed(node)"
							:aria-label="__('Pick {0}', [node.label])"
							:data-tick="node.key"
							@update:model-value="tick(node)"
						/>
					</span>
				</template>
				<template #item-label="{ node }">
					<span
						class="truncate text-base"
						:class="
							node.kind === 'module'
								? 'font-medium text-ink-gray-8'
								: node.kind === 'child'
								? 'text-ink-gray-6'
								: 'text-ink-gray-8'
						"
						>{{ node.label }}</span
					>
				</template>
				<template #item-suffix="{ node }">
					<span class="flex items-center gap-2 pr-1 text-sm tabular-nums">
						<span
							v-if="changed.includes(node.name)"
							class="lucide-triangle-alert size-3.5 text-ink-amber-6"
							:title="__('Changed by the last sync')"
							data-changed-mark
						/>
						<span v-if="node.kind !== 'module'" class="text-ink-gray-5">{{
							fmt(node.rows)
						}}</span>
					</span>
				</template>
				<template #empty>
					<p class="px-2 py-3 text-base text-ink-gray-5">{{ __("No DocType found") }}</p>
				</template>
			</Tree>
		</div>
	</div>
</template>
