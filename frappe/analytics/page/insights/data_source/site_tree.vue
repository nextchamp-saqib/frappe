<script setup>
// A Frappe site's DocTypes in frappe-ui's own Tree (design A of choice 51): a module, its
// DocTypes, their child tables under them; a tick on each row and its rows at the right. What is
// made already is ticked and fixed. What a tick takes is site_tree.js's.
import { computed, ref, watch } from "vue";
import { Checkbox, TextInput, Tree } from "frappe-ui";
import { useHost } from "@framework/ui/island";
import { translate as __ } from "@framework/ui/utils";

import { made_keys, opened_by, tick_state, toggle, tree_nodes } from "./site_tree.js";

const props = defineProps({
	doctypes: { type: Array, required: true },
	// keys picked: "d:Customer", "c:Sales Invoice:Sales Invoice Item"
	picked: { type: Object, required: true },
	loading: { type: Boolean, default: false },
});
const emit = defineEmits(["update:picked"]);
const host = useHost();

const search = ref("");
const nodes = computed(() => tree_nodes(props.doctypes, { search: search.value }));
const expanded = ref([]);
// a search opens what it found, and the DocTypes whose child table it found
watch(search, (q) => {
	expanded.value = q.trim()
		? [...nodes.value.map((n) => n.key), ...opened_by(nodes.value, q)]
		: [];
});

const made = computed(() => made_keys(props.doctypes));
const ticked = computed(() => new Set([...props.picked, ...made.value]));
const state = (node) => tick_state(node, ticked.value);
const fixed = (node) =>
	node.kind === "module" ? state(node) === "all" && is_all_made(node) : made.value.has(node.key);
function is_all_made(node) {
	return node.children.every(
		(d) => made.value.has(d.key) && d.children.every((c) => made.value.has(c.key))
	);
}
const tick = (node) => emit("update:picked", toggle(props.picked, node, made.value));
const number = (n) => (n == null ? "—" : Number(n).toLocaleString(host.locale || undefined));
</script>

<template>
	<div class="flex min-h-0 flex-1 flex-col gap-2" data-site-tree>
		<TextInput
			v-model="search"
			class="w-full"
			type="text"
			:placeholder="__('Search {0} DocTypes', [number(doctypes.length)])"
			:aria-label="__('Search DocTypes')"
			data-site-tree="search"
		>
			<template #prefix>
				<span class="lucide-search size-4 text-ink-gray-5" aria-hidden="true" />
			</template>
		</TextInput>
		<div class="min-h-0 flex-1 overflow-y-auto" data-site-tree="rows">
			<p v-if="loading" class="px-2 py-3 text-base text-ink-gray-5">{{ __("Loading…") }}</p>
			<Tree
				v-else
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
						:title="node.label"
						>{{ node.label
						}}<span v-if="node.app" class="ml-1.5 font-normal text-ink-gray-5">{{
							node.app
						}}</span></span
					>
				</template>
				<template #item-suffix="{ node }">
					<span
						v-if="node.kind !== 'module'"
						class="pr-1 text-sm tabular-nums"
						:class="node.rows == null ? 'text-ink-gray-4' : 'text-ink-gray-5'"
						>{{ number(node.rows) }}</span
					>
				</template>
				<template #empty>
					<p class="px-2 py-3 text-base text-ink-gray-5" data-site-tree="none">
						{{ __("No DocType found") }}
					</p>
				</template>
			</Tree>
		</div>
	</div>
</template>
