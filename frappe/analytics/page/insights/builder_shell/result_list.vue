<script setup>
// The result as a table, on frappe-ui's List (Saqib: "datatable: let's use frappe-ui list").
// Each header sits over its column: text at the left, numbers at the right under a header at
// the right. Counts and amounts carry separators, an amount its own currency's sign. A long
// text is cut, whole on hover. No rows, a load and a failure are said where the rows would be.
// Below its columns' width the table scrolls sideways instead of crushing them, and a shade at
// the edge it scrolls toward says so; an amount's column is as wide as its longest value.
// The rows are one Tab stop: ↑ ↓ move between them, so Tab goes on to the panel (std 1, keys).
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { Skeleton } from "frappe-ui";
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

import ResultState from "./result_state.vue";
import { cell_text, fit_numbers, is_numeric, min_width, track } from "./result_format.js";

const props = defineProps({
	columns: { type: Array, required: true },
	rows: { type: Array, default: () => [] },
	// "rows" | "loading" | "empty" | "failed" | "refused"
	state: { type: String, default: "rows" },
	// the empty, failed or refused state's words and buttons (result_state.vue)
	message: { type: String, default: "" },
	detail: { type: String, default: "" },
	actions: { type: Array, default: null },
	// { key, direction: "asc" | "desc" }: a header click writes into the grouping's order (U2)
	sort: { type: Object, default: null },
	sortable: { type: Boolean, default: false },
	// a row opens its document
	open_rows: { type: Boolean, default: false },
	locale: { type: String, default: undefined },
	// the site's number formats: { number_format, currencies: { code: number_format } }
	formats: { type: Object, default: null },
	row_key: { type: String, default: "name" },
});
const emit = defineEmits(["sort", "open", "action"]);

const text = (r, c) => cell_text(r[c.key], c, r, props.locale, props.formats);
const fitted = computed(() => fit_numbers(props.columns, props.rows, text));
const template = computed(() => fitted.value.map(track));
const width = computed(() => min_width(fitted.value));
const dir = (c) => (props.sort?.key === c.key ? props.sort.direction : null);
function toggle(c) {
	const now = dir(c);
	emit("sort", { key: c.key, direction: now === "desc" ? "asc" : "desc" });
}

// one Tab stop for all rows: the row that has it moves with ↑ ↓
const roving = ref(0);
const body = ref(null);
function row_keys(e, k) {
	if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
	e.preventDefault();
	roving.value = Math.min(
		Math.max(k + (e.key === "ArrowDown" ? 1 : -1), 0),
		props.rows.length - 1
	);
	nextTick(() => body.value?.querySelector(`[data-row="${roving.value}"]`)?.focus());
}

// what lies past each side of a table wider than its box
const more_left = ref(false);
const more_right = ref(false);
function edges() {
	const el = body.value;
	if (!el) return;
	const start = Math.abs(el.scrollLeft);
	more_left.value = start > 1;
	more_right.value = start + el.clientWidth < el.scrollWidth - 1;
}
let resized = null;
onMounted(() => {
	edges();
	resized = new ResizeObserver(edges);
	resized.observe(body.value);
});
onBeforeUnmount(() => resized?.disconnect());
watch(width, () => nextTick(edges));
</script>

<template>
	<div class="relative flex min-h-0 flex-col overflow-hidden">
		<div
			ref="body"
			class="min-h-0 flex-1 overflow-auto"
			data-result-list
			:data-state="state"
			@scroll.passive="edges"
		>
			<List
				class="list-row-px-3"
				:style="{ minWidth: width }"
				:columns="template"
				:aria-busy="state === 'loading' || undefined"
			>
				<ListHeader>
					<template v-for="c in columns" :key="c.key">
						<ListHeaderCellSort
							v-if="sortable && state === 'rows'"
							:direction="dir(c)"
							:class="is_numeric(c) ? 'justify-end pr-4' : ''"
							@click="toggle(c)"
							>{{ c.label }}</ListHeaderCellSort
						>
						<ListHeaderCell v-else :class="is_numeric(c) ? 'justify-end pr-4' : ''">{{
							c.label
						}}</ListHeaderCell>
					</template>
				</ListHeader>

				<ListRows
					v-if="state === 'rows'"
					:items="rows.map((r, k) => ({ ...r, __k: k }))"
					:item-key="(r) => r[row_key] ?? r.__k"
					v-slot="{ item }"
				>
					<ListRow
						:data-row="item.__k"
						:tabindex="open_rows ? (item.__k === roving ? 0 : -1) : undefined"
						v-on="
							open_rows
								? {
										click: () => emit('open', item),
										keydown: (e) => row_keys(e, item.__k),
								  }
								: {}
						"
					>
						<ListCell
							v-for="c in columns"
							:key="c.key"
							:class="is_numeric(c) ? 'justify-end pr-4 tabular-nums' : ''"
						>
							<span v-if="text(item, c) === null" class="text-ink-gray-4">{{
								c.blank || __("empty")
							}}</span>
							<span
								v-else
								class="truncate text-ink-gray-8"
								:title="is_numeric(c) ? undefined : text(item, c)"
								>{{ text(item, c) }}</span
							>
						</ListCell>
					</ListRow>
				</ListRows>

				<!-- a load keeps the header and draws the rows' shape -->
				<ListRows
					v-else-if="state === 'loading'"
					:items="[0, 1, 2, 3, 4, 5]"
					v-slot="{ item }"
				>
					<ListRow :key="item" aria-hidden="true">
						<ListCell
							v-for="c in columns"
							:key="c.key"
							:class="is_numeric(c) ? 'justify-end pr-4' : ''"
						>
							<Skeleton
								class="h-3.5 rounded-4"
								:class="is_numeric(c) ? 'w-16' : 'w-3/4'"
							/>
						</ListCell>
					</ListRow>
				</ListRows>
			</List>
			<div v-if="state === 'loading'" class="sr-only" role="status">
				{{ __("Loading the result") }}
			</div>
			<div
				v-else-if="state !== 'rows'"
				class="sticky left-0 border-t border-outline-gray-1"
				:style="{ maxWidth: '100%' }"
			>
				<ResultState
					:kind="state"
					:message="message"
					:detail="detail"
					:actions="actions"
					class="!py-8"
					@action="emit('action', $event)"
				/>
			</div>
		</div>
		<div
			v-if="more_left"
			class="pointer-events-none absolute inset-y-0 left-0 w-10 bg-gradient-to-r from-surface-base to-transparent"
			aria-hidden="true"
			data-scroll-shade="left"
		/>
		<div
			v-if="more_right"
			class="pointer-events-none absolute inset-y-0 right-0 w-10 bg-gradient-to-l from-surface-base to-transparent"
			aria-hidden="true"
			data-scroll-shade="right"
		/>
	</div>
</template>
