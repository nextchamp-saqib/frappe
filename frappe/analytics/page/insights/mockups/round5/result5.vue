<script setup>
// What a run of a Dataset's query shows (ticket 179), where Explore shows its result: nothing run
// yet, a refusal in the backend's words (builder_shell/result_state.vue, as every refusal is
// drawn), or the first rows in the island's one table with how many there are and how long the
// read took. `head_label` and `head_menu` let an idea say a column's type in its head and set it
// there (choice 24 C).
import { computed } from "vue";
import { translate as __ } from "@framework/ui/utils";

import ResultState from "../../builder_shell/result_state.vue";
import ListTable from "../../list_table.vue";
import { REFUSALS, cell } from "./sample5.js";

const props = defineProps({
	// what run() gave, or null before the first run
	outcome: { type: Object, default: null },
	dataset: { type: Object, default: null },
	head_label: { type: Function, default: (c) => c.fieldname },
	head_menu: { type: Function, default: null },
});

const columns = computed(() =>
	(props.dataset?.columns || []).map((c) => ({
		key: c.fieldname,
		label: props.head_label(c),
		align: ["Int", "Float", "Currency"].includes(c.fieldtype) ? "end" : undefined,
		figure: ["Int", "Float", "Currency", "Date"].includes(c.fieldtype) || undefined,
		format: (_, row) => cell(c, row),
		col: c,
	}))
);
const refusal = computed(() => REFUSALS[props.outcome?.refused] || null);
const menu = computed(() => (props.head_menu ? (c) => props.head_menu(c.col) : null));
</script>

<template>
	<div class="flex min-h-0 flex-1 flex-col" data-run-result>
		<ResultState
			v-if="!outcome"
			kind="empty"
			icon="lucide-play"
			:message="__('Run the query to see its rows')"
			:detail="__('Its columns are found from what it gives, and you confirm their types.')"
			:actions="[]"
		/>
		<ResultState
			v-else-if="outcome.empty"
			kind="empty"
			icon="lucide-square-pen"
			:message="__('Write a SELECT first')"
			:actions="[]"
		/>
		<ResultState
			v-else-if="refusal"
			kind="refused"
			:message="refusal.message"
			:detail="refusal.detail"
			:actions="[]"
		/>
		<ResultState
			v-else-if="outcome.unknown"
			kind="refused"
			icon="lucide-flask-conical"
			:message="__('This mockup knows only its sample queries')"
			:detail="__('A query on ToDo, Sales Invoice or Activity Log shows rows here.')"
			:actions="[]"
		/>
		<ListTable
			v-else
			class="min-h-0 flex-1"
			:columns="columns"
			:rows="dataset.rows"
			:head_menu="menu"
			scroll
		/>
	</div>
</template>
