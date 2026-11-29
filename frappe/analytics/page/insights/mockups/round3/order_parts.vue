<script setup>
// How a grouping's values are ordered and how many show (choice 16, spec part 3: `order_by` with
// `values`, then `limit`). Drawn inside an editor step: in the group's own editor (A), or as a
// step of its own from the column head (B) or from the Order section (C).
//   order  "desc" largest first · "asc" smallest first · "az" A to Z · "za" Z to A · "mine"
//   My order lists the values to arrange: drag, or Alt+↑ / Alt+↓ on the focused one
//   limit  0 for all; N shows the first N in that order, and `other` adds the rest as "Other"
import { computed, nextTick, ref } from "vue";
import { Checkbox, Select, TextInput } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

const props = defineProps({
	// the parts it shows: "order", "limit" or both
	parts: { type: Array, default: () => ["order", "limit"] },
	noun: { type: String, default: "values" },
});
const model = defineModel({ type: Object, required: true }); // { order, values, limit, other }

const ORDERS = [
	{ label: __("Largest first"), value: "desc" },
	{ label: __("Smallest first"), value: "asc" },
	{ label: __("A to Z"), value: "az" },
	{ label: __("Z to A"), value: "za" },
	{ label: __("My order"), value: "mine" },
];
const SHOW = [
	{ label: __("All"), value: "all" },
	{ label: __("The first few"), value: "some" },
];
// "some" holds while the number is typed again, so an empty box stays a box to type in
if (model.value.some === undefined) model.value.some = !!model.value.limit;
const show = computed({
	get: () => (model.value.some ? "some" : "all"),
	set: (v) => {
		model.value.some = v === "some";
		model.value.limit = v === "all" ? 0 : model.value.limit || 10;
	},
});
const list = ref(null);
const dragging = ref(null);
function move(k, by) {
	const j = k + by;
	const l = [...model.value.values];
	if (j < 0 || j >= l.length) return;
	const [v] = l.splice(k, 1);
	l.splice(j, 0, v);
	model.value.values = l;
	nextTick(() => list.value?.querySelectorAll("[data-mine]")[j]?.focus());
}
function keys(e, k) {
	if (!e.altKey) return;
	if (e.key === "ArrowUp" || e.key === "ArrowDown") {
		e.preventDefault();
		move(k, e.key === "ArrowUp" ? -1 : 1);
	}
}
const first_words = computed(() => (model.value.order === "desc" ? __("Top") : __("The first")));
</script>

<template>
	<div class="flex flex-col gap-3" data-order-parts>
		<label v-if="parts.includes('order')" class="flex flex-col gap-1.5">
			<span class="text-xs text-ink-gray-5">{{ __("Order") }}</span>
			<Select v-model="model.order" size="sm" :options="ORDERS" data-step-focus />
		</label>
		<div
			v-if="parts.includes('mine') || (parts.includes('order') && model.order === 'mine')"
			class="flex flex-col gap-1"
		>
			<ul
				ref="list"
				class="flex max-h-48 flex-col gap-1 overflow-y-auto"
				:aria-label="__('My order')"
			>
				<li
					v-for="(v, k) in model.values"
					:key="v"
					draggable="true"
					tabindex="0"
					class="flex h-7 cursor-grab items-center gap-1.5 rounded-4 bg-surface-gray-2 px-1.5 text-base text-ink-gray-8 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-outline-gray-3"
					data-mine
					@keydown="(e) => keys(e, k)"
					@dragstart="dragging = k"
					@dragover.prevent
					@drop="move(dragging, k - dragging)"
				>
					<span class="lucide-grip-vertical size-4 shrink-0 text-ink-gray-4" />
					<span class="w-4 shrink-0 text-right text-sm tabular-nums text-ink-gray-5">{{
						k + 1
					}}</span>
					<span class="min-w-0 flex-1 truncate">{{ v }}</span>
				</li>
			</ul>
			<span class="text-xs text-ink-gray-5">{{
				__("Drag, or Alt+↑ and Alt+↓. A value not listed comes after, A to Z.")
			}}</span>
		</div>
		<div v-if="parts.includes('limit')" class="flex flex-col gap-1.5">
			<span class="text-xs text-ink-gray-5">{{ __("Show") }}</span>
			<div class="flex items-center gap-1.5">
				<Select
					v-model="show"
					size="sm"
					class="flex-1"
					:options="SHOW"
					:aria-label="__('Show')"
				/>
				<template v-if="model.some">
					<span class="text-sm text-ink-gray-6">{{ first_words }}</span>
					<TextInput
						v-model.number="model.limit"
						size="sm"
						type="number"
						min="1"
						class="w-16"
						:aria-label="__('How many')"
					/>
				</template>
			</div>
			<Checkbox
				v-if="model.some"
				v-model="model.other"
				size="sm"
				:label="__('The rest as one bar, Other')"
			/>
		</div>
	</div>
</template>
