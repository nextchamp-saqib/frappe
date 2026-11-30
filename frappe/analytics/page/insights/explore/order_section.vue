<script setup>
// The panel's Order section, under Values (grammar U2, choice 16 C): two items, Order and Show,
// each opened as a filter is (I1, A1) in the step picker. Order: largest or smallest first by a
// value, A to Z or Z to A by a grouping, or My order, the grouping's values as the person arranges
// them. Show: all, or the first N, with the rest as one row "Other". At rest each says what holds
// now. A date by its grain keeps time's order: with nothing else grouped, the section says so.
import { computed, inject, nextTick, ref } from "vue";
import { Switch, TabButtons, TextInput, Tree } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import EditorStep from "../builder_shell/editor_step.vue";
import Item from "../builder_shell/item.vue";
import PickerPopover from "../builder_shell/picker_popover.vue";
import Section from "../builder_shell/section.vue";
import { INTERVALS } from "./state.js";
import {
	order_words,
	orderable_groups,
	other_refusal,
	read_sort,
	show_words,
	values_to_order,
} from "./order.js";

const ex = inject("explore");
const step = computed(() => ex.step.value);
const label_of = (f) => ex.label_of(ex.at.value, f);
const groups = computed(() => (step.value ? orderable_groups(step.value, label_of) : []));
const labels = computed(() => ex.labels.value);
// a sort names a value by its label (the panel) or its key (a column head)
const names = computed(() => labels.value.map((l, k) => [l, ex.value_keys.value[k]]));
const parts = computed(() => ({ groups: groups.value, labels: labels.value, names: names.value }));
const order_value = computed(() => order_words(step.value, parts.value, __));
// the engine gives no Other when the rest is in several currencies: Show says so, not "Other"
const other_refused = computed(() =>
	ex.result.value?.other_refused && step.value?.other ? ex.result.value.other_refused : ""
);
const show_value = computed(() =>
	show_words(other_refused.value ? { ...step.value, other: false } : step.value, parts.value, __)
);
const time_only = computed(() => {
	const g = step.value?.group.find((x) => x.interval);
	if (!g || groups.value.length) return "";
	const grain = INTERVALS.find((i) => i.value === g.interval);
	return __("In time's order, {0} by {0}", [__(grain?.label || "")]);
});

// -- the picker
const open = ref(null); // { anchor, opener, what: "order" | "show", root, current }
const SORT_ICONS = {
	desc: "lucide-arrow-down-wide-narrow",
	asc: "lucide-arrow-up-narrow-wide",
	az: "lucide-arrow-down-a-z",
	za: "lucide-arrow-down-z-a",
};
function order_level() {
	const out = [];
	labels.value.forEach((l, k) =>
		out.push({
			label: __("By {0}", [l]),
			items: [
				{ key: `value:${k}:desc`, label: __("Largest first"), icon: SORT_ICONS.desc },
				{ key: `value:${k}:asc`, label: __("Smallest first"), icon: SORT_ICONS.asc },
			],
		})
	);
	for (const g of groups.value) {
		const items = g.ranges
			? [
					{
						key: `ranges:${g.column}`,
						label: __("In the ranges' order"),
						icon: "lucide-ruler",
					},
			  ]
			: [
					{ key: `group:${g.column}:asc`, label: __("A to Z"), icon: SORT_ICONS.az },
					{ key: `group:${g.column}:desc`, label: __("Z to A"), icon: SORT_ICONS.za },
					{
						key: `mine:${g.column}`,
						label: __("My order…"),
						icon: "lucide-grip-vertical",
						next: () => ({
							kind: "editor",
							editor: "mine",
							title: __("{0} in my order", [g.label]),
							column: g.column,
						}),
					},
			  ];
		out.push({ label: __("By {0}", [g.label]), items });
	}
	return { title: __("Order"), placeholder: __("Order by…"), noun: __("order"), groups: out };
}
function current_order() {
	const s = read_sort(step.value, groups.value, names.value);
	if (s.kind === "value") return `value:${s.index}:${s.dir}`;
	if (s.kind === "group") return `group:${s.column}:${s.dir}`;
	if (s.kind === "mine") return `mine:${s.column}`;
	// none: what the engine does, as the item says it
	if (step.value.limit) return "value:0:desc";
	const g = groups.value[0];
	return g?.ranges ? `ranges:${g.column}` : g ? `group:${g.column}:asc` : "";
}
function open_order(el) {
	open.value = {
		anchor: el,
		opener: el,
		what: "order",
		root: order_level(),
		current: [current_order()],
	};
}
function open_show(el) {
	open.value = {
		anchor: el,
		opener: el,
		what: "show",
		root: { kind: "editor", editor: "show", title: __("Show") },
		current: [],
	};
}
defineExpose({ open_order, open_show });

function picked({ item, value }) {
	const what = open.value?.what;
	if (what === "show") {
		Object.assign(step.value, value);
		return;
	}
	const key = item?.key || "";
	const [kind, a, b] = key.split(":");
	// by its key, as a column head writes it, so the head shows the arrow
	if (kind === "value") step.value.sort = { by: ex.value_keys.value[Number(a)], order: b };
	else if (kind === "group") step.value.sort = { by: a, order: b };
	else if (kind === "ranges") step.value.sort = null;
	else if (kind === "mine" && value) step.value.sort = { by: a, order: "asc", values: value };
}

// -- Show: all, or the first N, the rest as Other (a switch of the same step)
const other_why = computed(() =>
	step.value ? other_refusal(step.value, parts.value, __) || other_refused.value : ""
);
const show = ref(null);
function show_draft() {
	if (!show.value)
		show.value = {
			some: Boolean(step.value.limit),
			limit: step.value.limit || 10,
			other: Boolean(step.value.other),
		};
	return show.value;
}
const SHOW = [
	{ label: __("All"), value: "all" },
	{ label: __("The first"), value: "some" },
];
const show_why = computed(() => {
	const d = show.value;
	if (!d?.some) return "";
	const n = Number(d.limit);
	return Number.isInteger(n) && n >= 1 ? "" : __("Type how many show: a whole number from 1");
});
function apply_show(done) {
	const d = show_draft();
	if (show_why.value) return;
	done(
		d.some
			? { limit: Number(d.limit), other: Boolean(d.other) && !other_why.value }
			: { limit: null, other: false }
	);
}

// -- My order: the grouping's values on frappe-ui's Tree, flat; drag, or Alt+↑ / Alt+↓
const mine = ref(null);
function mine_nodes(column) {
	if (!mine.value || mine.value.column !== column) {
		const values = values_to_order(step.value, column, ex.result.value);
		mine.value = {
			column,
			nodes: values.map((v, k) => ({ key: `v${k}`, label: v ?? __("Not set"), value: v })),
		};
	}
	return mine.value.nodes;
}
const tree_box = ref(null);
function moved(info) {
	if (!info) return;
	const nodes = mine.value.nodes;
	const [n] = nodes.splice(info.oldIndex, 1);
	nodes.splice(info.newIndex, 0, n);
}
function mine_keys(e) {
	if (!e.altKey || (e.key !== "ArrowUp" && e.key !== "ArrowDown")) return;
	const rows = [...tree_box.value.querySelectorAll("[role=treeitem]")];
	const k = rows.indexOf(e.target.closest("[role=treeitem]"));
	const to = k + (e.key === "ArrowUp" ? -1 : 1);
	if (k < 0 || to < 0 || to >= rows.length) return;
	e.preventDefault();
	moved({ oldIndex: k, newIndex: to });
	nextTick(() => tree_box.value.querySelectorAll("[role=treeitem]")[to]?.focus());
}
const after_show = inject("after_show", null);
function closed() {
	const back = show.value && after_show?.value;
	open.value = null;
	show.value = null;
	mine.value = null;
	if (after_show) after_show.value = null;
	if (back) back();
}
</script>

<template>
	<Section
		:title="__('Order')"
		:can_add="false"
		:count="groups.length ? 2 : 0"
		:empty="time_only"
		data-section-order
	>
		<template v-if="groups.length">
			<Item
				icon="lucide-arrow-down-wide-narrow"
				:label="__('Order')"
				:value="order_value"
				:removable="false"
				:active="open?.what === 'order'"
				:focus_key="`order:${ex.at.value}`"
				data-row="order"
				@open="open_order"
			/>
			<Item
				icon="lucide-list-filter"
				:label="__('Show')"
				:value="show_value"
				:removable="false"
				:active="open?.what === 'show'"
				:focus_key="`show:${ex.at.value}`"
				data-row="show"
				@open="open_show"
			/>
		</template>
	</Section>
	<PickerPopover
		v-if="open"
		:anchor="open.anchor"
		:opener="open.opener"
		width="anchor"
		:root="open.root"
		:current="open.current"
		@pick="picked"
		@close="closed"
	>
		<template #editor="{ level, done }">
			<EditorStep
				v-if="level.editor === 'show'"
				:apply_label="__('Apply')"
				:why_not="show_why"
				@apply="apply_show(done)"
			>
				<div class="flex items-center gap-1.5">
					<TabButtons
						fluid
						class="min-w-0 flex-1"
						:model-value="show_draft().some ? 'some' : 'all'"
						:options="SHOW"
						:aria-label="__('Show')"
						data-step-focus
						@update:model-value="(v) => (show_draft().some = v === 'some')"
					/>
					<TextInput
						v-if="show_draft().some"
						v-model="show_draft().limit"
						size="sm"
						type="number"
						min="1"
						class="w-20"
						:aria-label="__('How many')"
						data-show-limit
					/>
				</div>
				<div v-if="show_draft().some" class="flex flex-col gap-1">
					<Switch
						v-model="show_draft().other"
						size="sm"
						:label="__('The rest as one row, Other')"
						:disabled="Boolean(other_why)"
						data-show-other
					/>
					<p v-if="other_why" class="text-sm text-ink-gray-5">{{ other_why }}</p>
				</div>
			</EditorStep>
			<EditorStep
				v-else-if="level.editor === 'mine'"
				:apply_label="__('Apply')"
				:why_not="
					mine_nodes(level.column).length
						? ''
						: __('Its values show once the result has rows')
				"
				@apply="done(mine_nodes(level.column).map((n) => n.value))"
			>
				<div
					ref="tree_box"
					class="max-h-56 overflow-y-auto"
					:aria-label="__('My order')"
					data-mine
					@keydown.capture="mine_keys"
					@keydown.enter.exact.capture.prevent.stop="
						done(mine_nodes(level.column).map((n) => n.value))
					"
				>
					<Tree
						:nodes="mine_nodes(level.column)"
						node-key="key"
						draggable
						guides="none"
						:move="(c) => c.position !== 'inside'"
						@drag-end="moved"
					/>
				</div>
				<p class="text-sm text-ink-gray-5">
					{{ __("Drag, or Alt+↑ and Alt+↓. A value not listed comes after, A to Z.") }}
				</p>
			</EditorStep>
		</template>
	</PickerPopover>
</template>
