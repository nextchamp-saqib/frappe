<script setup>
// The Data Sources list, /desk/insights/data-sources (choice 27 A): every Data Source, in the
// Datasets list's shape (record_list.vue): where it is, how many Datasets read it, and its last
// test. A System Manager's alone: anyone else meets a plain refusal.
import { computed, ref } from "vue";
import { Button, call } from "frappe-ui";
import { useHost } from "@framework/ui/island";
import { translate as __ } from "@framework/ui/utils";
import { error_text, is_permission_error } from "./errors.js";

import { relative_time } from "./dates.js";
import { file_name_of } from "./data_source/words.js";
import { go, refused_go, refused_ways } from "./explore_link.js";
import RecordList from "./record_list.vue";
import ResultState from "./builder_shell/result_state.vue";

defineProps({
	route: { type: Array, default: () => [] },
	query: { type: Object, default: () => ({}) },
});
const emit = defineEmits(["title", "actions"]);
const host = useHost();
const href = (name) => `/desk/insights/data-sources/${encodeURIComponent(name)}`;
const when = (value) => relative_time(value, host.locale, host.timezone);

const all = ref(null);
const error = ref("");
const refused = ref(false);
const search = ref("");
async function load() {
	error.value = "";
	try {
		const rows = await call("frappe.analytics.page.insights.api.get_data_sources");
		all.value = rows.map((r) => ({
			name: r.name,
			title: r.name,
			type: r.database_type,
			where:
				r.file_name ||
				file_name_of(r.duckdb_file) ||
				[r.host, r.database_name].filter(Boolean).join(" · "),
			datasets: r.datasets,
			enabled: r.enabled,
			last_error: r.last_error || "",
			last_checked: r.last_checked,
			modified: r.modified,
		}));
		for (const row of all.value) row.status = status(row);
	} catch (e) {
		all.value = all.value || [];
		if (is_permission_error(e)) refused.value = true;
		else error.value = error_text(e, __);
	}
	report();
}
load();
const sources = computed(() => {
	const q = search.value.trim().toLowerCase();
	if (!all.value) return null;
	return q ? all.value.filter((d) => d.title.toLowerCase().includes(q)) : all.value;
});

// its last test, in the words of its page's panel
function status(s) {
	if (!s.enabled) return __("Turned off");
	if (s.last_error) return __("Failed: {0}", [s.last_error]);
	if (s.last_checked) return __("Connected {0}", [when(s.last_checked)]);
	return __("Not tested yet");
}
const COLUMNS = [
	{ key: "title", label: __("Title"), sort: (d) => d.title.toLowerCase() },
	{ key: "type", label: __("Type") },
	{ key: "where", label: __("Where it is"), sort: (d) => d.where.toLowerCase() },
	{ key: "datasets", label: __("Datasets"), figure: true, sort: (d) => d.datasets },
	// "Connected 3 hours ago" whole: the host and database give way first
	{ key: "status", label: __("Last test"), width: "13rem", sort: (d) => d.status },
];

const open = (d) => go(host, href(d.name));
const start_new = () => go(host, "/desk/insights/data-sources/new");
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
	const link = `${host.base_url || window.location.origin}${href(d.name)}`;
	try {
		await navigator.clipboard.writeText(link);
		host.notify?.(__("Link copied"), "green");
	} catch {
		host.notify?.(link, "blue");
	}
}

function report() {
	emit("title", __("Data Sources"));
	emit(
		"actions",
		refused.value
			? []
			: [
					{
						label: __("New Data Source"),
						icon: "plus",
						kind: "primary",
						onClick: start_new,
					},
			  ]
	);
}
report();

const count_words = computed(() => {
	const n = sources.value?.length || 0;
	return n === 1 ? __("1 data source") : __("{0} data sources", [n]);
});
const empty_words = computed(() =>
	search.value.trim() ? __('No data source named "{0}"', [search.value.trim()]) : ""
);
</script>

<template>
	<ResultState
		v-if="refused"
		kind="refused"
		:message="__('You cannot open Data Sources')"
		:detail="
			__(
				'A Data Source holds another database\'s address and login, so only a System Manager sees one.'
			)
		"
		:actions="refused_ways(__)"
		data-data-sources="refused"
		@action="(k) => refused_go(host, k)"
	/>
	<!-- none yet: what a Data Source is, and the way to make one -->
	<ResultState
		v-else-if="all && !all.length && !error"
		kind="empty"
		icon="lucide-database-zap"
		:message="__('No Data Sources yet')"
		:detail="
			__(
				'A Data Source is another database this site reads, such as a support system\'s or a web shop\'s. Datasets read their rows from it; only System Managers see it.'
			)
		"
		:actions="[{ key: 'new', label: __('New Data Source'), icon: 'lucide-plus' }]"
		data-data-sources="none"
		@action="start_new"
	/>
	<RecordList
		v-else
		v-model:search="search"
		name="data-sources"
		:rows="sources"
		:columns="COLUMNS"
		:initial_sort="{ by: 'title', order: 'asc' }"
		:href="(d) => href(d.name)"
		:icon="() => 'lucide-database-zap'"
		:menu="menu_for"
		:count_words="count_words"
		:empty_words="empty_words"
		:failed_words="__('The Data Sources could not be read')"
		:error="error"
		:search_label="__('Search data sources by name')"
		@open="open"
		@retry="load"
	>
		<template #cell-status="{ row, cut }">
			<span
				class="truncate"
				:class="row.enabled && row.last_error ? 'text-ink-red-7' : 'text-ink-gray-7'"
				:title="row.status"
				>{{ cut(row.status) }}</span
			>
		</template>
	</RecordList>
</template>
