<script setup>
// How a grouping's values are ordered, and how many show (SQ01). "As I arrange" lists the
// values to drag; Alt+↑ and Alt+↓ move the focused one, so the keyboard can do it too.
import { ref } from "vue";
import { Button, Checkbox, Select, TabButtons } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

const props = defineProps({
	values: { type: Array, required: true },
	order: { type: String, default: "mine" },
	show_limit: { type: Boolean, default: true },
	show_order: { type: Boolean, default: true },
	limit: { type: String, default: "all" },
});
const emit = defineEmits(["change", "limit"]);

const order = ref(props.order);
const list = ref([...props.values]);
const limit = ref(props.limit);
const other = ref(true);
const dragging = ref(null);

const ORDERS = [
	{ label: __("Largest"), value: "desc" },
	{ label: __("A to Z"), value: "asc" },
	{ label: __("My order"), value: "mine" },
];
const LIMITS = [
	{ label: __("All"), value: "all" },
	{ label: __("Top 3"), value: "3" },
	{ label: __("Top 10"), value: "10" },
	{ label: __("Top 20"), value: "20" },
];

function move(k, by) {
	const j = k + by;
	if (j < 0 || j >= list.value.length) return;
	const l = [...list.value];
	const [v] = l.splice(k, 1);
	l.splice(j, 0, v);
	list.value = l;
	emit("change", l);
}
function drop(k) {
	if (dragging.value === null) return;
	move(dragging.value, k - dragging.value);
	dragging.value = null;
}
function keys(e, k) {
	if (!e.altKey) return;
	if (e.key === "ArrowUp" || e.key === "ArrowDown") {
		e.preventDefault();
		move(k, e.key === "ArrowUp" ? -1 : 1);
		const el = e.currentTarget.parentElement;
		requestAnimationFrame(() => el?.children[k + (e.key === "ArrowUp" ? -1 : 1)]?.focus());
	}
}
</script>

<template>
	<div class="flex flex-col gap-3 p-2" data-order-editor>
		<div v-if="show_order" class="flex flex-col gap-1.5">
			<span class="text-xs text-ink-gray-5">{{ __("Order") }}</span>
			<TabButtons v-model="order" :options="ORDERS" fluid />
		</div>
		<div v-if="show_order && order === 'mine'" class="flex flex-col gap-1">
			<div class="flex flex-col" role="list" :aria-label="__('Order of the values')">
				<div
					v-for="(v, k) in list"
					:key="v"
					role="listitem"
					tabindex="0"
					draggable="true"
					class="group flex h-7 cursor-grab items-center gap-2 rounded-4 px-1.5 text-base text-ink-gray-8 outline-none hover:bg-surface-gray-2 focus-visible:ring-2 focus-visible:ring-outline-gray-3"
					:class="dragging === k ? 'opacity-50' : ''"
					@dragstart="dragging = k"
					@dragover.prevent
					@drop="drop(k)"
					@keydown="keys($event, k)"
				>
					<span class="lucide-grip-vertical size-4 text-ink-gray-4" />
					<span class="w-4 text-right text-sm text-ink-gray-5">{{ k + 1 }}</span>
					<span class="min-w-0 flex-1 truncate">{{ v }}</span>
					<Button
						variant="ghost"
						size="sm"
						icon="lucide-arrow-up"
						:aria-label="__('Move {0} up', [v])"
						:disabled="k === 0"
						tabindex="-1"
						@click="move(k, -1)"
					/>
				</div>
			</div>
			<p class="px-1.5 text-xs text-ink-gray-5">
				{{ __("Drag, or Alt + ↑ ↓. A value not listed goes last.") }}
			</p>
		</div>
		<div
			v-if="show_limit"
			class="flex flex-col gap-1.5"
			:class="show_order ? 'border-t border-outline-gray-1 pt-3' : ''"
		>
			<span class="text-xs text-ink-gray-5">{{ __("Show") }}</span>
			<Select
				v-model="limit"
				size="sm"
				:options="LIMITS"
				@update:model-value="(v) => emit('limit', v)"
			/>
			<Checkbox
				v-if="limit !== 'all'"
				v-model="other"
				size="sm"
				:label="__('The rest as one bar, Other')"
			/>
		</div>
	</div>
</template>
