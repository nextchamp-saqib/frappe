<script setup>
// The result as a table, on the island's table (list_table.vue). Text at the left, numbers at the
// right under a header at the right. Counts and amounts carry separators, an amount its own
// currency's sign. A long text is cut, whole on hover. No rows, a load and a failure are said where
// the rows would be. Below its columns' width the table scrolls sideways instead of crushing them;
// an amount's column is as wide as its longest value.
import { computed } from "vue";
import { translate as __ } from "@framework/ui/utils";

import ListTable from "../list_table.vue";
import ResultState from "./result_state.vue";
import {
	cell_text,
	fit_numbers,
	fit_texts,
	is_numeric,
	min_width,
	track,
} from "./result_format.js";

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
	// (column) => the head's menu: frappe-ui Dropdown options, by the result's column
	head_menu: { type: Function, default: null },
	// a row opens its document
	open_rows: { type: Boolean, default: false },
	locale: { type: String, default: undefined },
	// the site's number formats: { number_format, currencies: { code: number_format } }
	formats: { type: Object, default: null },
	row_key: { type: String, default: "name" },
	// the surface it sits on: "base", or "card" (list_table.vue)
	surface: { type: String, default: "base" },
});
const emit = defineEmits(["sort", "open", "action"]);

const text = (r, c) => cell_text(r[c.key], c, r, props.locale, props.formats);
const fitted = computed(() =>
	fit_texts(fit_numbers(props.columns, props.rows, text), props.rows, text)
);
const columns = computed(() =>
	fitted.value.map((c) => ({
		key: c.key,
		label: c.label,
		width: track(c),
		align: is_numeric(c) ? "end" : undefined,
		format: (_, row) => text(row, c),
		blank: c.blank || __("empty"),
	}))
);
const width = computed(() => min_width(fitted.value));
</script>

<template>
	<ListTable
		scroll
		:columns="columns"
		:rows="state === 'rows' ? rows : []"
		:row_key="(r, i) => r[row_key] ?? i"
		:loading="state === 'loading'"
		:sort="sort"
		:sortable="sortable && state === 'rows'"
		:head_menu="
			head_menu && state === 'rows'
				? (c) => head_menu(fitted.find((f) => f.key === c.key))
				: null
		"
		:clickable="open_rows"
		:min_width="width"
		:surface="surface"
		data-result-list
		:data-state="state"
		@sort="(s) => emit('sort', s)"
		@open="(row) => emit('open', row)"
	>
		<template #after>
			<div v-if="state === 'loading'" class="sr-only" role="status">
				{{ __("Loading the result") }}
			</div>
			<div v-else-if="state !== 'rows'" class="sticky left-0 max-w-full">
				<ResultState
					:kind="state"
					:message="message"
					:detail="detail"
					:actions="actions"
					@action="emit('action', $event)"
				/>
			</div>
		</template>
	</ListTable>
</template>
