<script setup>
// The panel's Order and Show sections, under Values (ticket 230, picks 37 A and 38 A).
// Order: a row for each column the rows are ordered by, the first first. A row is its column
// (a click picks another), its direction as a button that flips it, and its ×; + adds the
// column that ranks the rows the ones before leave tied ("Then by"). Rows are dragged
// (frappe-ui's Tree, as My order is), or moved with Alt+↑ and Alt+↓, to change which comes
// first. A grouping's row also offers My order, its values as the person arranges them. A column
// head of the table writes the same orders (order.js `head_sorted`).
// A list (rows, not grouped) has its Order too, by its fields; a grouped step whose only grouping
// is a date by its grain keeps time's order, and has none.
// Show (a grouped step): a list of the usual ones, All, Top 5, 10 and 20, Bottom 5 and 10, the
// one the chart holds when it is another number, and "Rest as Other" at its foot.
// An empty Order is its heading and its + (pick 40 B).
import { computed, inject, nextTick, ref } from "vue";
import { Tree } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import EditorStep from "../builder_shell/editor_step.vue";
import Item from "../builder_shell/item.vue";
import PickerPopover from "../builder_shell/picker_popover.vue";
import Section from "../builder_shell/section.vue";
import { field_icon } from "../builder_shell/use_field_picker.js";
import { MAX_ORDERS, mode, other_after, other_fits, reads_groups } from "./state.js";
import {
	dir_words,
	flipped,
	list_order_columns,
	moved_order,
	order_columns,
	order_rows,
	orderable_groups,
	other_refusal,
	show_change,
	show_key,
	show_level,
	show_about,
	show_label,
	unused_columns,
	values_to_order,
	with_column,
	with_order,
	with_values,
	without_order,
} from "./order.js";

const ex = inject("explore");
const step = computed(() => ex.step.value);
const label_of = (f) => ex.group_label(ex.at.value, f);
// a step's field, so a status's order is said in its words (critic 7 #32)
const field_of = (f) => ex.fields.value.find((x) => x.fieldname === f);
const groups = computed(() =>
	step.value ? orderable_groups(step.value, label_of, field_of) : []
);
const labels = computed(() => ex.labels.value);
// a sort names a value by its label (the panel) or its key (a column head)
const names = computed(() => labels.value.map((l, k) => [l, ex.value_keys.value[k]]));
// the groupings a currency way added ("In each company"), which Show's reason names
// and the ones the product keeps amounts apart by, which no item shows
const hidden = (c) => Boolean(ex.hides_group?.(ex.at.value, c));
const added = computed(() =>
	groups.value
		.map((g) => g.column)
		.filter((c) => ex.by_way?.value.has(`${ex.at.value}:${c}`) || hidden(c))
);
const parts = computed(() => ({
	groups: groups.value,
	labels: labels.value,
	names: names.value,
	added: added.value,
}));

// -- what the step can be ordered by
const is_list = computed(
	() => step.value && mode(step.value) === "rows" && !reads_groups(ex.steps.value, ex.at.value)
);
const grouped = computed(() => Boolean(step.value?.group.length && groups.value.length));
const columns = computed(() =>
	is_list.value
		? list_order_columns(ex.fields.value)
		: grouped.value
		? order_columns({ ...parts.value, groups: groups.value.filter((g) => !hidden(g.column)) })
		: []
);
const shows_order = computed(() => is_list.value || grouped.value);
const rows = computed(() => (step.value ? order_rows(step.value, columns.value) : []));
const unused = computed(() => (step.value ? unused_columns(step.value, columns.value) : []));
const can_add = computed(() => unused.value.length > 0 && rows.value.length < MAX_ORDERS);
const column_icon = (c) =>
	!c
		? "lucide-circle-alert"
		: c.kind === "value"
		? "lucide-hash"
		: c.kind === "group"
		? field_icon(field_of(c.group.column) || { fieldname: c.key })
		: field_icon(c.field);
const DIR_ICONS = { desc: "lucide-arrow-down-wide-narrow", asc: "lucide-arrow-up-narrow-wide" };
const row_words = (r) =>
	r.order.values?.length ? __("My order") : dir_words(r.column, r.order.order || "asc", __);
const row_label = (r) => r.column?.label || r.order.by;
const set_sort = (sort) => (step.value.sort = sort);

// -- the picker: { anchor, opener, what: "add" | "column" | "mine" | "show", at?, root, current }
const open = ref(null);
const anchor_of = (el) =>
	el?.closest?.("[data-order-item]") || el?.closest?.("[data-section-head]") || el;
function column_items(list) {
	return list.map((c) => ({ key: c.key, label: c.label, icon: column_icon(c) }));
}
function mine_level(at) {
	const r = rows.value[at];
	return {
		kind: "editor",
		editor: "mine",
		title: __("{0} in my order", [row_label(r)]),
		column: r.column?.key || r.order.by,
	};
}
function open_add({ anchor, opener }) {
	open.value = {
		anchor,
		opener,
		what: "add",
		root: {
			title: rows.value.length ? __("Then by") : __("Order by"),
			placeholder: __("Search"),
			groups: [{ label: "", items: column_items(unused.value) }],
		},
		current: [],
	};
}
function open_column(el, at) {
	const r = rows.value[at];
	const list = r.column ? [r.column, ...unused.value] : unused.value;
	const groups = [{ label: "", items: column_items(list) }];
	// a grouping's values in the person's own order, on its row
	if (r.column?.kind === "group")
		groups.push({
			label: "",
			items: [
				{
					key: "\u0000mine",
					label: __("My order…"),
					icon: "lucide-grip-vertical",
					next: () => mine_level(at),
				},
			],
		});
	open.value = {
		anchor: anchor_of(el),
		opener: el,
		what: "column",
		at,
		root: { title: __("Order by"), placeholder: __("Search"), groups },
		current: [r.order.values?.length ? "\u0000mine" : r.column?.key || ""],
	};
}
// a row in My order: its direction button opens its values straight away
function open_mine(el, at) {
	open.value = {
		anchor: anchor_of(el),
		opener: el,
		what: "mine",
		at,
		root: mine_level(at),
		current: [],
	};
}
function direction(el, at) {
	if (rows.value[at].order.values?.length) return open_mine(el, at);
	set_sort(flipped(step.value, at));
}
function remove(at) {
	set_sort(without_order(step.value, at));
}

function picked({ item, value }) {
	const o = open.value;
	if (!o) return;
	if (o.what === "show") {
		Object.assign(step.value, show_change(step.value, item.key, parts.value));
		return;
	}
	if (o.what === "mine" || item?.key === "\u0000mine") {
		if (value) set_sort(with_values(step.value, o.at, value));
		return;
	}
	const column = columns.value.find((c) => c.key === item?.key);
	if (!column) return;
	if (o.what === "add") set_sort(with_order(step.value, column));
	else set_sort(with_column(step.value, o.at, column));
}

// -- moving a row: a drag on the Tree, or Alt+↑ / Alt+↓ on its column
const nodes = computed(() =>
	rows.value.map((r, k) => ({ key: `o${k}:${r.order.by}`, label: row_label(r), at: k }))
);
const list_el = ref(null);
function dragged(info) {
	if (!info || info.oldIndex === info.newIndex) return;
	set_sort(moved_order(step.value, info.oldIndex, info.newIndex));
}
function row_keys(e, at) {
	if (e.altKey && (e.key === "ArrowUp" || e.key === "ArrowDown")) {
		e.preventDefault();
		e.stopPropagation();
		const to = at + (e.key === "ArrowUp" ? -1 : 1);
		if (to < 0 || to >= rows.value.length) return;
		set_sort(moved_order(step.value, at, to));
		nextTick(() => list_el.value?.querySelectorAll("[data-order-column]")[to]?.focus());
	} else if (e.key === "Delete" || e.key === "Backspace") {
		e.preventDefault();
		remove(at);
		nextTick(() =>
			(
				list_el.value?.querySelectorAll("[data-order-column]")[at] ||
				list_el.value?.closest("section")?.querySelector("[data-add]")
			)?.focus()
		);
	} else if (e.key === "Enter" || e.key === " ") {
		// the Tree's own keys would take them: the button acts on them
		e.stopPropagation();
	}
}

// -- Show
// the engine gives no Other when the rest is in several currencies: Show says so, not "Other"
const other_refused = computed(() =>
	ex.result.value?.other_refused && step.value?.other ? ex.result.value.other_refused : ""
);
// a filter on the result comes before the first N: they are taken from the groups it keeps
// (critic 5 A-1), so Show says so, as the result is made; said only while a filter is there
const after = computed(
	() =>
		reads_groups(ex.steps.value, ex.at.value + 1) &&
		Boolean(ex.steps.value[ex.at.value + 1]?.filters.length) &&
		!step.value?.group.some((g) => g.interval)
);
const no_other = computed(
	() =>
		other_refused.value ||
		other_after(ex.steps.value, ex.at.value, labels.value, __) ||
		(other_fits(step.value) ? "" : other_refusal(step.value, parts.value, __))
);
// the row says what shows; how the first N are taken is on its hover (ticket 230 review)
const show_value = computed(() =>
	show_label(step.value, parts.value, { no_other: Boolean(no_other.value) }, __)
);
const show_hover = computed(() =>
	show_about(
		step.value,
		{
			after: after.value,
			each_currency: ex.ranks_each_currency.value,
			no_other: no_other.value,
		},
		__
	)
);
const other_why = computed(() =>
	step.value
		? other_refusal(step.value, parts.value, __) ||
		  other_after(ex.steps.value, ex.at.value, labels.value, __) ||
		  other_refused.value
		: ""
);
function open_show(el) {
	open.value = {
		anchor: el,
		opener: el,
		what: "show",
		root: show_level(step.value, parts.value, { other_why: other_why.value }, __),
		current: [show_key(step.value, parts.value)],
	};
}
defineExpose({ open_show });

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
	const list = mine.value.nodes;
	const [n] = list.splice(info.oldIndex, 1);
	list.splice(info.newIndex, 0, n);
}
function mine_keys(e) {
	if (!e.altKey || (e.key !== "ArrowUp" && e.key !== "ArrowDown")) return;
	const items = [...tree_box.value.querySelectorAll("[role=treeitem]")];
	const k = items.indexOf(e.target.closest("[role=treeitem]"));
	const to = k + (e.key === "ArrowUp" ? -1 : 1);
	if (k < 0 || to < 0 || to >= items.length) return;
	e.preventDefault();
	moved({ oldIndex: k, newIndex: to });
	nextTick(() => tree_box.value.querySelectorAll("[role=treeitem]")[to]?.focus());
}
function closed() {
	open.value = null;
	mine.value = null;
}
</script>

<template>
	<Section
		v-if="shows_order"
		:title="__('Order')"
		:add_label="rows.length ? __('Then by') : __('Order by')"
		:can_add="can_add"
		:adding="open?.what === 'add'"
		:count="rows.length"
		:divider="grouped"
		data-section-order
		@add="open_add"
	>
		<div ref="list_el" :aria-label="__('Order')">
			<Tree
				:nodes="nodes"
				node-key="key"
				:draggable="rows.length > 1"
				guides="none"
				class="[--tree-row-height:28px] [&_[data-slot=row]]:px-0 [&>li+li]:mt-1.5"
				:move="(c) => c.position !== 'inside'"
				@drag-end="dragged"
			>
				<template #item="{ node }">
					<div
						class="flex h-7 min-w-0 flex-1 items-stretch rounded-4 bg-surface-gray-2 text-base"
						:class="
							open &&
							open.what !== 'add' &&
							open.what !== 'show' &&
							open.at === node.at
								? 'ring-2 ring-outline-gray-3'
								: ''
						"
						data-order-item
						:data-order="rows[node.at].order.by"
					>
						<button
							type="button"
							class="flex min-w-0 flex-1 items-center gap-2 rounded-l-4 pl-2 pr-1.5 text-left text-ink-gray-8 outline-none hover:bg-surface-gray-3 focus-visible:ring-2 focus-visible:ring-outline-gray-3"
							:aria-label="
								__('{0}, {1}', [
									row_label(rows[node.at]),
									row_words(rows[node.at]),
								])
							"
							aria-haspopup="dialog"
							aria-keyshortcuts="Delete Alt+ArrowUp Alt+ArrowDown"
							data-order-column
							@click.stop="open_column($event.currentTarget, node.at)"
							@keydown="row_keys($event, node.at)"
						>
							<span
								v-if="rows.length > 1"
								class="w-3 shrink-0 text-sm text-ink-gray-5"
								aria-hidden="true"
								>{{ node.at + 1 }}</span
							>
							<span
								:class="column_icon(rows[node.at].column)"
								class="size-4 shrink-0 text-ink-gray-5"
								aria-hidden="true"
							/>
							<span class="truncate" :title="row_label(rows[node.at])">{{
								row_label(rows[node.at])
							}}</span>
						</button>
						<button
							type="button"
							class="flex shrink-0 items-center gap-1 border-l border-outline-gray-1 px-2 text-sm text-ink-gray-6 outline-none hover:bg-surface-gray-3 focus-visible:ring-2 focus-visible:ring-outline-gray-3"
							:aria-label="
								rows[node.at].order.values?.length
									? __('My order of {0}', [row_label(rows[node.at])])
									: __('Flip: now {0}', [row_words(rows[node.at])])
							"
							data-order-flip
							@click.stop="direction($event.currentTarget, node.at)"
							@keydown.enter.space.stop
						>
							<span
								:class="
									rows[node.at].order.values?.length
										? 'lucide-grip-vertical'
										: DIR_ICONS[rows[node.at].order.order || 'asc']
								"
								class="size-3.5"
								aria-hidden="true"
							/>
							{{ row_words(rows[node.at]) }}
						</button>
						<button
							type="button"
							class="grid w-7 shrink-0 place-items-center rounded-r-4 border-l border-outline-gray-1 text-ink-gray-5 outline-none hover:bg-surface-gray-3 hover:text-ink-gray-8 focus-visible:ring-2 focus-visible:ring-outline-gray-3"
							:aria-label="__('Remove {0}', [row_label(rows[node.at])])"
							:title="__('Remove {0}', [row_label(rows[node.at])])"
							data-order-remove
							@click.stop="remove(node.at)"
							@keydown.enter.space.stop
						>
							<span class="lucide-x size-3.5" aria-hidden="true" />
						</button>
					</div>
				</template>
			</Tree>
		</div>
	</Section>
	<Section
		v-if="grouped"
		:title="__('Show')"
		:can_add="false"
		:count="1"
		:divider="false"
		data-section-show
	>
		<Item
			icon="lucide-list-filter"
			:label="show_value"
			:about="show_hover"
			:removable="false"
			:active="open?.what === 'show'"
			:focus_key="`show:${ex.at.value}`"
			data-row="show"
			@open="open_show"
		/>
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
				v-if="level.editor === 'mine'"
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
