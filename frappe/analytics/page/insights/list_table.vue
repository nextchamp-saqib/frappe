<script setup>
// The island's one table: frappe-ui's List drawn as its own stories draw a table (Columns,
// RowActions, Virtual): a header of sort buttons, full dividers, 44px rows, a rounded hover
// surface, text-base cells, `list-row-px-3`. Every list of records and every result uses it; no
// other file composes `frappe-ui/list` parts (list_table.test.mjs). Where it differs from the
// stories, the reason:
// - columns sit 1rem apart (`list-gap-4`, frappe-ui's hook), so a right-aligned number never touches the text after it;
// - a number column is right-aligned with tabular figures, its head too (`align: "end"`, frappe-ui's own prop);
// - a row that opens and holds a ⋯ is a static row with a stretched link, as RowActions does it;
// - a row that only opens is one Tab stop for all rows, ↑ ↓ move, so Tab reaches what follows a long result;
// - a load keeps the header and draws the rows' shape with frappe-ui's Skeleton (List draws no load);
// - `scroll`: a result wider than its box scrolls sideways under a sticky header, with a shade at the edge;
// - a column marked `phone: false` leaves the table below `sm`, as the Responsive story hides one;
// - `head_menu`: a head opens a menu of what can be done by its column (grammar S5, ticket 130);
// - `foot_row`: a sticky last row in medium weight (text-base-medium), the result's totals; one total a currency grows it.
import { computed, nextTick, ref, watch } from "vue";
import { Button, Dropdown, Skeleton } from "frappe-ui";
import {
	List,
	ListCell,
	ListHeader,
	ListHeaderCell,
	ListHeaderCellSort,
	ListRow,
	ListRows,
} from "frappe-ui/list";
import { translate as __ } from "@framework/ui/utils";

import ScrollShades from "./builder_shell/scroll_shades.vue";
import { use_scroll_edges } from "./builder_shell/scroll_edges.js";

const props = defineProps({
	// [{key, label, width (a grid track), align?: "end", format?: (value, row) => text,
	//   blank?: text for no value, first?: "asc"|"desc", phone?: false}]
	columns: { type: Array, required: true },
	rows: { type: Array, default: () => [] },
	row_key: { type: [String, Function], default: "name" },
	// {key, direction}; with `sortable`, a head click emits `sort` with the next one
	sort: { type: Object, default: null },
	sortable: { type: Boolean, default: false },
	// (column) => frappe-ui Dropdown options: the head is the trigger of a menu (sort, filter...),
	// frappe-ui's own sort cell inside frappe-ui's Dropdown, so it keeps its look and its arrow
	head_menu: { type: Function, default: null },
	// (row) => URL: the row is a link to it (`open` on a plain click)
	href: { type: Function, default: null },
	// the row is a button that emits `open` (row, the clicked column's key)
	clickable: { type: Boolean, default: false },
	// (row) => attributes for the row: what scripts and tests find it by
	row_attrs: { type: Function, default: null },
	// (row) => frappe-ui Dropdown options: a ⋯ at the row's end
	menu: { type: Function, default: null },
	menu_label: { type: Function, default: null },
	loading: { type: Boolean, default: false },
	header: { type: Boolean, default: true },
	// a row of the same columns under the rows: the totals
	foot_row: { type: Object, default: null },
	// the table scrolls in its own box, both ways
	scroll: { type: Boolean, default: false },
	min_width: { type: String, default: undefined },
	// (row, column) => a style for the cell: a colour scale's tint
	cell_style: { type: Function, default: null },
	// the surface under a sticky header and foot: "base", or "card" (a card is on elevation-2)
	surface: { type: String, default: "base" },
});
const emit = defineEmits(["sort", "open", "menu-open"]);

const key_of = (row, i) =>
	typeof props.row_key === "function" ? props.row_key(row, i) : row[props.row_key] ?? i;
const items = computed(() => props.rows.map((row, i) => ({ row, __k: key_of(row, i), __i: i })));

const tracks = (cols) => [...cols.map((c) => c.width), ...(props.menu ? ["2rem"] : [])];
const template = computed(() => {
	const all = tracks(props.columns);
	if (!props.columns.some((c) => c.phone === false)) return all;
	return { base: tracks(props.columns.filter((c) => c.phone !== false)), sm: all };
});
const SURFACES = {
	base: ["bg-surface-base", "from-surface-base", "max-sm:bg-surface-base"],
	card: ["bg-surface-elevation-2", "from-surface-elevation-2", "max-sm:bg-surface-elevation-2"],
};
const bg = computed(() => SURFACES[props.surface][0]);
const hide = (c) => (c.phone === false ? "max-sm:hidden" : "");
// a phone keeps the first column (the names) while a result scrolls sideways: frappe-ui's List
// has no pinned column, and lets a consumer's sticky class win, as the header is pinned. Not with
// `href`: its row's stretched link would take the pinned cell as its box. 1px off the row's divider
// (above a row, under the head) so the divider shows
const pin = (i, head = false) =>
	props.scroll && !props.href && i === 0
		? [
				"max-sm:sticky max-sm:left-0 max-sm:z-[1] max-sm:self-stretch",
				head ? "max-sm:mb-px" : "max-sm:mt-px",
				SURFACES[props.surface][2],
		  ]
		: "";
const end = (c) => c.align === "end";

// a head menu closed with nothing picked gives the focus back to its head's button: the menu's
// trigger is the cell, which cannot take it
function head_back(c) {
	setTimeout(() => {
		const root = box.value?.getRootNode();
		const now = root?.activeElement;
		if (now && now !== root.body && now !== document.body) return;
		box.value?.querySelector(`[data-head="${c.key}"] button`)?.focus();
	}, 50);
}
const dir = (c) => (props.sort?.key === c.key ? props.sort.direction : null);
function toggle(c) {
	const now = dir(c);
	const first = c.first || (end(c) ? "desc" : "asc");
	emit("sort", {
		key: c.key,
		direction: now ? (now === "asc" ? "desc" : "asc") : first,
	});
}

const text = (row, c) => {
	const v = c.format ? c.format(row[c.key], row) : row[c.key];
	return v === null || v === undefined || v === "" ? null : String(v);
};
const lines = (c) => {
	const v = props.foot_row?.[c.key];
	return v == null ? [] : Array.isArray(v) ? v : [String(v)];
};
// a total a currency is a line each: the row grows, with room above and below its lines so they
// never sit on the last row's divider
const tall_foot = computed(() => props.columns.some((c) => lines(c).length > 1));

// a click on a cell says which column it was on (a metric's cell opens that metric)
let clicked = null;
function open(row, e) {
	emit("open", row, clicked, e);
	clicked = null;
}
function follow(row, e) {
	if (e.metaKey || e.ctrlKey || e.shiftKey || e.button) return;
	e.preventDefault();
	open(row, e);
}

// one Tab stop for the rows that only open: the row that has it moves with ↑ ↓
const roving = ref(0);
const box = ref(null);
function keys(e, i) {
	if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
	e.preventDefault();
	roving.value = Math.min(
		Math.max(i + (e.key === "ArrowDown" ? 1 : -1), 0),
		items.value.length - 1
	);
	nextTick(() => box.value?.querySelector(`[data-row="${roving.value}"]`)?.focus());
}

const edges = use_scroll_edges(box);
watch(
	() => [props.min_width, props.rows.length],
	() => nextTick(edges.update)
);
const anchors = {};
defineExpose({ anchor: (row) => anchors[key_of(row)] || null, box });
</script>

<template>
	<div :class="scroll ? 'relative flex min-h-0 flex-col overflow-hidden' : ''" data-list-table>
		<div
			ref="box"
			:class="scroll ? 'min-h-0 flex-1 overflow-auto' : ''"
			@scroll.passive="scroll && edges.update()"
		>
			<List
				class="w-full list-gap-4 list-row-px-3"
				:style="{ minWidth: min_width }"
				:columns="template"
				:row-height="44"
				:aria-busy="loading || undefined"
			>
				<ListHeader v-if="header" :class="scroll ? ['sticky top-0 z-10', bg] : ''">
					<template v-for="(c, i) in columns" :key="c.key">
						<slot
							name="head"
							:column="c"
							:direction="dir(c)"
							:toggle="() => toggle(c)"
						>
							<Dropdown
								v-if="head_menu?.(c) && !loading"
								:options="head_menu(c)"
								align="start"
								@update:open="(o) => !o && head_back(c)"
							>
								<ListHeaderCellSort
									:class="[hide(c), pin(i, true)]"
									:align="c.align"
									:direction="dir(c)"
									data-list-head-menu
									:data-head="c.key"
									>{{ c.label }}</ListHeaderCellSort
								>
							</Dropdown>
							<ListHeaderCellSort
								v-else-if="sortable && !loading"
								:class="[hide(c), pin(i, true)]"
								:align="c.align"
								:direction="dir(c)"
								@click="toggle(c)"
								>{{ c.label }}</ListHeaderCellSort
							>
							<ListHeaderCell
								v-else
								:class="[hide(c), pin(i, true), end(c) && 'justify-end']"
								>{{ c.label }}</ListHeaderCell
							>
						</slot>
					</template>
					<ListHeaderCell v-if="menu"
						><span class="sr-only">{{ __("Actions") }}</span></ListHeaderCell
					>
				</ListHeader>

				<ListRows v-if="loading" :items="[0, 1, 2, 3, 4, 5]" v-slot="{ item }">
					<ListRow :key="item" aria-hidden="true">
						<ListCell
							v-for="c in columns"
							:key="c.key"
							:class="[hide(c), end(c) && 'justify-end']"
						>
							<Skeleton class="h-3.5 rounded-4" :class="end(c) ? 'w-16' : 'w-3/4'" />
						</ListCell>
						<ListCell v-if="menu" />
					</ListRow>
				</ListRows>

				<ListRows v-else :items="items" row-key="__k" v-slot="{ item }">
					<ListRow
						:data-row="item.__i"
						v-bind="row_attrs?.(item.row)"
						:class="
							href || menu
								? 'active:bg-surface-gray-2 sm:rounded-[10px] sm:hover:bg-surface-gray-1'
								: ''
						"
						:tabindex="clickable && !href ? (item.__i === roving ? 0 : -1) : undefined"
						v-on="
							clickable && !href
								? {
										click: (e) => open(item.row, e),
										keydown: (e) => keys(e, item.__i),
								  }
								: {}
						"
					>
						<ListCell
							v-for="(c, i) in columns"
							:key="c.key"
							:class="[
								hide(c),
								pin(i),
								end(c) && 'justify-end tabular-nums',
								i === 0 ? 'gap-2 text-ink-gray-8' : 'text-ink-gray-7',
								'text-base',
							]"
							:style="cell_style?.(item.row, c)"
							@click="clicked = c.key"
						>
							<a
								v-if="i === 0 && href"
								:href="href(item.row)"
								class="absolute inset-0 sm:rounded-[10px]"
								:aria-label="text(item.row, c) || undefined"
								@click="follow(item.row, $event)"
							/>
							<slot :name="`cell-${c.key}`" :row="item.row" :column="c">
								<span v-if="text(item.row, c) === null" class="text-ink-gray-4">{{
									c.blank ?? "–"
								}}</span>
								<span
									v-else
									class="truncate"
									:title="end(c) ? undefined : text(item.row, c)"
									>{{ text(item.row, c) }}</span
								>
							</slot>
						</ListCell>
						<ListCell v-if="menu" class="justify-end">
							<Dropdown
								:options="menu(item.row)"
								align="end"
								@update:open="(o) => o && emit('menu-open', item.row)"
							>
								<template #default="{ ...attrs }">
									<Button
										v-bind="attrs"
										class="relative"
										variant="ghost"
										icon="lucide-ellipsis"
										:aria-label="
											menu_label
												? menu_label(item.row)
												: __('Actions for {0}', [
														text(item.row, columns[0]),
												  ])
										"
										:ref="(b) => b && (anchors[item.__k] = b.$el || b)"
									/>
								</template>
							</Dropdown>
						</ListCell>
					</ListRow>
				</ListRows>

				<ListRow
					v-if="foot_row && !loading"
					:class="[scroll && ['sticky bottom-0 z-10', bg], tall_foot && 'py-2']"
					:style="tall_foot ? { height: 'auto' } : undefined"
					data-list-foot
				>
					<ListCell
						v-for="(c, i) in columns"
						:key="c.key"
						:class="[hide(c), pin(i), end(c) && 'justify-end tabular-nums']"
					>
						<span
							v-if="lines(c).length"
							class="flex min-w-0 flex-col text-base-medium text-ink-gray-8"
							:class="end(c) ? 'items-end' : ''"
						>
							<span v-for="line in lines(c)" :key="line" class="truncate">{{
								line
							}}</span>
						</span>
					</ListCell>
					<ListCell v-if="menu" />
				</ListRow>
			</List>
			<slot name="after" />
		</div>
		<ScrollShades
			v-if="scroll"
			:left="edges.left.value"
			:right="edges.right.value"
			:bottom="edges.bottom.value && !foot_row"
			:surface="SURFACES[surface][1]"
		/>
		<slot name="foot" />
	</div>
</template>
