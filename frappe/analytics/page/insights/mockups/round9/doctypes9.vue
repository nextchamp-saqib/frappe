<script setup>
// The ninth round's DocType list (ticket 238): the real list part (ListTable, a Desk list's band)
// with a tick per row, as the Data Source page draws it today. Each choice changes one rule:
//   by        "module" (today), "doctype" (A to Z), "topic" (what a person wants to look at)
//   children  "always" (today), "demand" ("+ 2" opens them), "never" (made with the parent)
//   items     a module's tick takes its child tables too
//   linked    "count" (today: "3 linked DocTypes", Pick them too), "suggest" (listed as rows to
//             tick, under the list's head), "auto" (taken along, each with a × to leave it out)
import { computed, ref, watch } from "vue";
import { Button, Checkbox, TextInput } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import ListTable from "../../list_table.vue";
import { datasets_of, group_state, linked_of, rows_of, tick_group } from "./run9.js";
import { ERP, TOPICS } from "./sample9.js";

const props = defineProps({
	by: { type: String, default: "module" },
	children: { type: String, default: "always" },
	items: { type: Boolean, default: false },
	linked: { type: String, default: "count" },
	// picked at the start, to show a state
	start: { type: Array, default: () => [] },
	height: { type: Number, default: 380 },
	// the made ones, for "after picking"
	made: { type: Array, default: () => [] },
	doctypes: { type: Array, default: () => ERP },
	source: { type: String, default: "ERP" },
	// no head (a step-by-step page puts its own)
	bare: { type: Boolean, default: false },
	// the page's own button makes them (43 C's step)
	make_button: { type: Boolean, default: true },
});
const emit = defineEmits(["make", "picked"]);

const search = ref("");
const picked = ref(new Set(props.start));
const opened = ref(new Set());
// "auto": the linked ones a person took out
const left_out = ref(new Set());
watch(
	() => props.start,
	(s) => (picked.value = new Set(s))
);

const rows = computed(() =>
	rows_of(props.doctypes, {
		by: props.by,
		topics: TOPICS,
		search: search.value,
		children: props.children,
		opened: opened.value,
		picked: picked.value,
	})
);
const linked = computed(() => linked_of(props.doctypes, picked.value));
const taken = computed(() => {
	if (props.linked !== "auto") return picked.value;
	const all = new Set(picked.value);
	for (const l of linked.value) if (!left_out.value.has(l)) all.add(l);
	return all;
});
const makes = computed(() =>
	datasets_of(props.doctypes, taken.value, { children: props.children, source: props.source })
);
watch(makes, (m) => emit("picked", m), { immediate: true });

function toggle(key, on) {
	// a record taken along and unticked is left out, as its × does
	if (!on && !picked.value.has(key)) return leave(key);
	if (on) left_out.value = new Set([...left_out.value].filter((x) => x !== key));
	const next = new Set(picked.value);
	on ? next.add(key) : next.delete(key);
	picked.value = next;
}
function toggle_group(row, on) {
	picked.value = tick_group(rows.value, row.name, picked.value, on, {
		items: props.items,
		doctypes: props.doctypes,
	});
}
function open_more(name) {
	opened.value = new Set([...opened.value, name]);
}
function pick_linked() {
	picked.value = new Set([...picked.value, ...linked.value]);
}
function leave(name) {
	left_out.value = new Set([...left_out.value, name]);
}
const number = (n) => Number(n).toLocaleString("en-IN");
const COLUMNS = [
	{ key: "pick", label: "", width: "2.25rem" },
	{ key: "name", label: __("DocType") },
	{ key: "rows", label: __("Rows"), figure: true, align: "end", width: "6rem" },
	{ key: "dataset", label: __("Dataset"), width: "11rem" },
];
const make_label = computed(() =>
	makes.value.length > 1 ? __("Make {0} Datasets", [makes.value.length]) : __("Make Dataset")
);
const made = computed(() => new Set(props.made));
</script>

<template>
	<section class="flex min-w-0 flex-col gap-2" data-doctypes9>
		<div v-if="!bare" class="flex items-center gap-2">
			<h3 class="text-base font-semibold text-ink-gray-8">{{ __("DocTypes") }}</h3>
			<span class="text-base text-ink-gray-5">{{ doctypes.length }}</span>
			<span class="flex-1" />
			<TextInput v-model="search" class="w-56" :placeholder="__('Search')" :debounce="150">
				<template #prefix><span class="lucide-search size-4 text-ink-gray-5" /></template>
			</TextInput>
			<Button
				v-if="make_button"
				variant="solid"
				:label="make_label"
				:disabled="!makes.length"
				@click="emit('make', makes)"
			/>
		</div>
		<!-- the DocTypes the picked ones link to -->
		<p
			v-if="props.linked === 'count' && linked.length"
			class="flex flex-wrap items-center gap-x-2 text-p-sm text-ink-gray-6"
		>
			<span :title="linked.join(', ')">{{
				__("{0} linked DocTypes", [linked.length])
			}}</span>
			<button
				type="button"
				class="text-ink-gray-8 underline decoration-outline-gray-3 underline-offset-2"
				@click="pick_linked"
			>
				{{ __("Pick them too") }}
			</button>
		</p>
		<div
			v-else-if="props.linked === 'suggest' && linked.length"
			class="flex flex-col gap-1 rounded-4 bg-surface-gray-1 px-3 py-2"
			data-linked="suggest"
		>
			<span class="text-sm text-ink-gray-5">{{ __("Linked") }}</span>
			<div class="flex flex-wrap gap-x-4 gap-y-1">
				<label
					v-for="l in linked"
					:key="l"
					class="flex items-center gap-1.5 text-base text-ink-gray-7"
				>
					<Checkbox
						size="sm"
						:model-value="false"
						@update:model-value="toggle(l, true)"
					/>
					{{ l }}
				</label>
			</div>
		</div>
		<div
			v-else-if="props.linked === 'auto' && linked.length"
			class="flex flex-wrap items-center gap-1.5"
			data-linked="auto"
		>
			<span class="text-sm text-ink-gray-5">{{ __("With") }}</span>
			<span
				v-for="l in linked.filter((x) => !left_out.has(x))"
				:key="l"
				class="flex h-6 items-center gap-1 rounded-full bg-surface-gray-2 pl-2.5 pr-1 text-sm text-ink-gray-7"
			>
				{{ l }}
				<button
					type="button"
					class="grid size-4 place-items-center rounded-full hover:bg-surface-gray-4"
					:aria-label="__('Leave {0} out', [l])"
					@click="leave(l)"
				>
					<span class="lucide-x size-3" />
				</button>
			</span>
		</div>
		<div :style="{ height: height + 'px' }" class="min-h-0">
			<ListTable :columns="COLUMNS" :rows="rows" row_key="key" band scroll>
				<template #cell-pick="{ row }">
					<Checkbox
						v-if="row.kind === 'group'"
						size="sm"
						:model-value="group_state(rows, row.name, picked) === 'all'"
						:indeterminate="group_state(rows, row.name, picked) === 'some'"
						:aria-label="__('Pick {0}', [row.name])"
						@update:model-value="(v) => toggle_group(row, v)"
					/>
					<span
						v-else-if="made.has(row.kind === 'child' ? row.name : row.id)"
						class="lucide-check size-4 text-ink-gray-5"
					/>
					<Checkbox
						v-else
						size="sm"
						:model-value="
							row.kind === 'child' ? picked.has(row.key) : taken.has(row.id)
						"
						:aria-label="__('Pick {0}', [row.name])"
						@update:model-value="
							(v) => toggle(row.kind === 'child' ? row.key : row.id, v)
						"
					/>
				</template>
				<template #cell-name="{ row }">
					<span v-if="row.kind === 'group'" class="flex items-center gap-1.5 truncate">
						<span v-if="row.icon" :class="row.icon" class="size-4 text-ink-gray-5" />
						<span class="font-medium text-ink-gray-8">{{ row.name }}</span>
						<span v-if="row.app" class="text-ink-gray-5">{{ row.app }}</span>
					</span>
					<span v-else class="flex min-w-0 items-center gap-2">
						<span
							class="truncate"
							:class="
								row.kind === 'child' ? 'pl-5 text-ink-gray-7' : 'text-ink-gray-8'
							"
							>{{ row.name }}</span
						>
						<button
							v-if="row.more"
							type="button"
							class="shrink-0 rounded-3 px-1 text-sm text-ink-gray-5 hover:bg-surface-gray-3"
							:title="__('Its item tables')"
							@click="open_more(row.id)"
						>
							+ {{ row.more }}
						</button>
						<span
							v-if="row.with?.length && picked.has(row.id)"
							class="truncate text-sm text-ink-gray-5"
							:title="row.with.join(', ')"
							>{{ __("with {0}", [row.with.join(", ")]) }}</span
						>
					</span>
				</template>
				<template #cell-rows="{ row }">
					<span v-if="row.kind === 'group'" />
					<span v-else class="tabular-nums">{{ number(row.rows) }}</span>
				</template>
				<template #cell-dataset="{ row }">
					<span
						v-if="
							row.kind !== 'group' &&
							made.has(row.kind === 'child' ? row.name : row.id)
						"
						class="truncate text-ink-gray-8 underline decoration-outline-gray-3 underline-offset-2"
						>{{ row.name }} ({{ source }})</span
					>
					<span v-else-if="row.kind === 'group'" />
					<span v-else class="text-ink-gray-4">—</span>
				</template>
			</ListTable>
		</div>
	</section>
</template>
