<script setup>
// The datasets list, /desk/insights/datasets: every Dataset the user may read, in the metrics
// list's shape (record_list.vue). A writer's rows also say what it reads (DocTypes, or a Data
// Source) and who reads it; its ⋯ copies its link. New Dataset is the head's, for whoever may make one (a System
// Manager).
import { computed, ref } from "vue";
import { call } from "frappe-ui";
import { useHost } from "@framework/ui/island";
import { translate as __ } from "@framework/ui/utils";
import { error_text } from "./errors.js";

import { relative_time } from "./dates.js";
import { dataset_href, go } from "./explore_link.js";
import RecordList from "./record_list.vue";
import { and_list } from "./dataset/columns.js";

defineProps({
	route: { type: Array, default: () => [] },
	query: { type: Object, default: () => ({}) },
});
const emit = defineEmits(["title", "actions"]);
const host = useHost();

const all = ref(null);
const error = ref("");
const search = ref("");
const writer = ref(false);
async function load() {
	error.value = "";
	try {
		const rows = await call("frappe.analytics.page.insights.api.get_datasets");
		writer.value = rows.some((r) => r.roles);
		all.value = rows.map((r) => ({
			name: r.name,
			title: r.name,
			// another database's, by its Data Source; else the DocTypes its query reads
			reads: r.data_source
				? __("Data Source {0}", [r.data_source])
				: r.reads_datasets?.length
				? r.reads_datasets.length === 1
					? __("Dataset {0}", [r.reads_datasets[0]])
					: __("Datasets {0}", [and_list(r.reads_datasets, __)])
				: r.reads
				? and_list(r.reads, __)
				: "",
			readers: r.roles
				? r.roles.length
					? r.roles.join(", ")
					: __("System Manager only")
				: "",
			description: r.description || "",
			modified: r.modified,
			modified_by: r.modified_by_name || r.modified_by,
		}));
	} catch (e) {
		all.value = all.value || [];
		error.value = error_text(e, __);
	}
}
load();
// a few at most, read whole: searched here
const datasets = computed(() => {
	const q = search.value.trim().toLowerCase();
	if (!all.value) return null;
	return q ? all.value.filter((d) => d.title.toLowerCase().includes(q)) : all.value;
});

const when = (value) => relative_time(value, host.locale, host.timezone);
const changed = (d) => `${d.modified_by} · ${when(d.modified)}`;
const COLUMNS = computed(() => [
	{ key: "title", label: __("Title"), sort: (d) => d.title.toLowerCase() },
	...(writer.value
		? [
				{ key: "reads", label: __("Reads"), sort: (d) => d.reads.toLowerCase() },
				{ key: "readers", label: __("Readers") },
		  ]
		: [{ key: "description", label: __("Description") }]),
	{ key: "modified", label: __("Changed"), first: "desc", measure: (d) => changed(d) },
]);

const open = (d) => go(host, dataset_href(d.name));
function menu_for(d) {
	return [
		{
			group: __("Share"),
			hideLabel: true,
			options: [
				{ label: __("Copy Link"), icon: "lucide-link", onClick: () => copy_link(d) },
			],
		},
	];
}
async function copy_link(d) {
	const link = `${host.base_url || window.location.origin}${dataset_href(d.name)}`;
	try {
		await navigator.clipboard.writeText(link);
		host.notify?.(__("Link copied"), "green");
	} catch {
		host.notify?.(link, "blue");
	}
}

emit("title", __("Datasets"));
// a desk user saves a result as a Dataset from Explore; a new one here is SQL, a System Manager's
call("frappe.analytics.page.insights.api.can_make_dataset")
	.then((may) =>
		emit(
			"actions",
			may
				? [
						{
							label: __("New Dataset"),
							icon: "plus",
							kind: "primary",
							onClick: () => go(host, "/desk/insights/datasets/new"),
						},
				  ]
				: []
		)
	)
	.catch(() => null);

const count_words = computed(() => {
	const n = datasets.value?.length || 0;
	return n === 1 ? __("1 dataset") : __("{0} datasets", [n]);
});
const empty_words = computed(() =>
	search.value.trim()
		? __('No dataset named "{0}"', [search.value.trim()])
		: writer.value
		? __(
				"No datasets yet. A Dataset is a SELECT on this site's database, read like a DocType."
		  )
		: __("No dataset is shared with you yet.")
);
</script>

<template>
	<RecordList
		v-model:search="search"
		name="datasets"
		:rows="datasets"
		:columns="COLUMNS"
		:href="(d) => dataset_href(d.name)"
		:icon="() => 'lucide-database'"
		:menu="menu_for"
		:count_words="count_words"
		:empty_words="empty_words"
		:failed_words="__('The datasets could not be read')"
		:error="error"
		:search_label="__('Search datasets by name')"
		@open="open"
		@retry="load"
	>
		<template #cell-modified="{ row, cut }">
			<span class="truncate" :title="changed(row)">{{ cut(changed(row)) }}</span>
		</template>
	</RecordList>
</template>
