<script setup>
// The Columns list, /desk/insights/columns (decision 4 A): every column saved on a DocType or a
// Dataset (Analytics Column), in the Data Sources list's shape (record_list.vue): its source, what
// it does, and what uses it. A row opens Explore on its source with the column as the list's own:
// changed there and saved again ("Save on Workspaces"), every chart and Metric that uses it changes.
// One that no longer reads says why in red (R251, R252). Delete is refused while it is used (R253).
import { computed, ref } from "vue";
import { call } from "frappe-ui";
import { useHost } from "@framework/ui/island";
import { translate as __ } from "@framework/ui/utils";
import { error_text } from "./errors.js";

import { explore_href, go } from "./explore_link.js";
import { kind_of, summary } from "./explore/new_columns.js";
import { users_words } from "./explore/saved_columns.js";
import RecordList from "./record_list.vue";
import ResultState from "./builder_shell/result_state.vue";

defineProps({
	route: { type: Array, default: () => [] },
	query: { type: Object, default: () => ({}) },
});
const emit = defineEmits(["title", "actions"]);
const host = useHost();

const all = ref(null);
const error = ref("");
const search = ref("");
const note = ref(null);
async function load() {
	error.value = "";
	try {
		const rows = await call(
			"frappe.analytics.doctype.analytics_column.analytics_column.columns_list"
		);
		all.value = rows.map((r) => ({
			...r,
			title: r.label,
			does: r.words || does(r),
			used: users_words(r, __) || __("Not used"),
			used_count: r.charts.length + r.metrics.length + r.columns.length,
		}));
	} catch (e) {
		all.value = all.value || [];
		error.value = error_text(e, __);
	}
}
load();
emit("title", __("Columns"));
emit("actions", []);

// what a new column does, as Explore's Columns section says it: "Signed Up to First Paid"
function does(r) {
	const label = (n) => r.labels?.[n] || n;
	const kind = kind_of(r.column);
	const words = summary(r.column, label, __);
	const name = { days_between: __("Days between"), if: __("If"), first_set: __("First set") }[
		kind
	];
	return name ? `${name}: ${words}` : words;
}

const rows = computed(() => {
	const q = search.value.trim().toLowerCase();
	if (!all.value) return null;
	return q
		? all.value.filter((r) => `${r.title} ${r.source}`.toLowerCase().includes(q))
		: all.value;
});
const COLUMNS = [
	{ key: "title", label: __("Name"), sort: (r) => r.title.toLowerCase() },
	{ key: "source", label: __("Of"), sort: (r) => r.source.toLowerCase() },
	{ key: "does", label: __("What it does") },
	{ key: "used", label: __("Used by"), width: "11rem", sort: (r) => r.used_count },
];

// opened: Explore on its source, the column the list's own and shown, to change and save again
function href(r) {
	const source = r.source_type === "DocType" ? { doctype: r.source } : { dataset: r.source };
	const own = { key: r.fieldname, label: r.label };
	const spec = {
		version: 1,
		source,
		columns: [r.fieldname],
		...(r.column.related
			? { related: [{ ...r.column.related, ...own }] }
			: { calculated: [{ ...r.column, ...own }] }),
	};
	return explore_href({ spec });
}
const open = (r) => go(host, href(r));

function menu_for(r) {
	return [
		{
			group: __("Actions"),
			hideLabel: true,
			options: [
				{ label: __("Change in Explore"), icon: "lucide-pencil", onClick: () => open(r) },
				{
					label: __("Delete"),
					icon: "lucide-trash-2",
					theme: "red",
					onClick: () => remove(r),
				},
			],
		},
	];
}
async function remove(r) {
	note.value = null;
	try {
		await call("frappe.client.delete", { doctype: "Analytics Column", name: r.name });
		all.value = all.value.filter((x) => x.name !== r.name);
		note.value = { text: __("{0} deleted", [r.title]) };
	} catch (e) {
		note.value = { text: error_text(e, __) };
	}
}

const count_words = computed(() => {
	const n = rows.value?.length || 0;
	return n === 1 ? __("1 column") : __("{0} columns", [n]);
});
const empty_words = computed(() =>
	search.value.trim() ? __('No column named "{0}"', [search.value.trim()]) : ""
);
</script>

<template>
	<!-- none yet: what a saved column is, and where one is made -->
	<ResultState
		v-if="all && !all.length && !error"
		kind="empty"
		icon="lucide-square-function"
		:message="__('No saved columns yet')"
		:detail="
			__(
				'A new column made in Explore, such as Days to First Paid, is saved on its DocType or Dataset from the column: Save on Workspaces. Every chart and Metric on it can then use it.'
			)
		"
		:actions="[{ key: 'explore', label: __('Open Explore'), icon: 'lucide-compass' }]"
		data-columns="none"
		@action="go(host, explore_href())"
	/>
	<RecordList
		v-else
		v-model:search="search"
		name="columns"
		:rows="rows"
		:columns="COLUMNS"
		:initial_sort="{ by: 'title', order: 'asc' }"
		:href="href"
		:icon="
			(r) => (r.column?.related ? 'lucide-git-pull-request-arrow' : 'lucide-square-function')
		"
		:menu="menu_for"
		:count_words="count_words"
		:empty_words="empty_words"
		:failed_words="__('The columns could not be read')"
		:error="error"
		:note="note"
		:search_label="__('Search columns by name')"
		@open="open"
		@retry="load"
		@dismiss-note="note = null"
	>
		<template #cell-does="{ row, cut }">
			<span
				class="truncate"
				:class="row.problem ? 'text-ink-red-7' : 'text-ink-gray-7'"
				:title="row.problem || row.does"
				>{{ cut(row.problem || row.does) }}</span
			>
		</template>
		<template #cell-used="{ row, cut }">
			<span
				class="truncate text-ink-gray-7"
				:title="
					[...row.charts.map((c) => c.title), ...row.metrics, ...row.columns].join(', ')
				"
				>{{ cut(row.used) }}</span
			>
		</template>
	</RecordList>
</template>
