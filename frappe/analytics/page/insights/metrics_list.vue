<script setup>
// The metrics list, /desk/insights/metrics: every metric the user may read, in the charts list's
// shape (record_list.vue). Each row says how it counts, what it reads and who changed it last; its
// ⋯ copies its link. New Metric is the head's, for whoever may make one (a System Manager).
import { computed, onBeforeUnmount, ref, watch } from "vue";
import { call } from "frappe-ui";
import { useHost } from "@framework/ui/island";
import { translate as __ } from "@framework/ui/utils";
import { error_text } from "./errors.js";

import { relative_time } from "./dates.js";
import { go, metric_href } from "./explore_link.js";
import RecordList from "./record_list.vue";
import { AGGREGATES } from "./explore/state.js";
import { metric_fields } from "./metric/metric_spec.js";

defineProps({
	route: { type: Array, default: () => [] },
	query: { type: Object, default: () => ({}) },
});
const emit = defineEmits(["title", "actions"]);
const host = useHost();

// Explore's words for each way ("Unique Count", not the engine's "Count Distinct"; critic 5 #21)
const HOW = Object.fromEntries(AGGREGATES.map((a) => [a.value, __(a.label)]));
// an aggregate's way, in those words, as its spec says it
function fields_of(row) {
	try {
		return metric_fields(JSON.parse(row.spec || "{}"));
	} catch {
		return {};
	}
}
const PAGE = 200;
const metrics = ref(null);
const more = ref(false);
const error = ref("");
const search = ref("");
let asked = 0;

async function load() {
	const mine = ++asked;
	error.value = "";
	try {
		const q = search.value.trim();
		const rows = await call("frappe.analytics.page.insights.api.get_list", {
			doctype: "Metric",
			// what would refuse the reader is not offered; the page is full without it (critic 7 #3)
			leave_out_locked: 1,
			fields: [
				"name",
				"metric_name",
				"type",
				"spec",
				"document_type",
				"certified",
				"modified",
				"modified_by",
			],
			filters: q ? [["metric_name", "like", `%${q}%`]] : [],
			order_by: "modified desc",
			limit_page_length: PAGE + 1,
		});
		if (mine !== asked) return;
		more.value = rows.length > PAGE;
		metrics.value = rows.slice(0, PAGE).map((r) => {
			const formula = r.type === "Formula";
			const f = fields_of(r);
			// a Metric on a Dataset has no document_type: its spec names the Dataset
			const reads = r.document_type
				? __(r.document_type)
				: f.dataset
				? __("Dataset {0}", [f.dataset])
				: "";
			return {
				name: r.name,
				title: r.metric_name || r.name,
				how: formula ? __("Formula") : HOW[f.aggregate] || "",
				reads: formula ? __("Other metrics") : reads,
				certified: Boolean(r.certified),
				modified: r.modified,
				modified_by: r.modified_by_name || r.modified_by,
			};
		});
	} catch (e) {
		if (mine !== asked) return;
		metrics.value = metrics.value || [];
		error.value = error_text(e, __);
	}
}
let typed = null;
watch(search, () => {
	clearTimeout(typed);
	typed = setTimeout(load, 250);
});
onBeforeUnmount(() => clearTimeout(typed));
load();

const COLUMNS = [
	{
		key: "title",
		label: __("Title"),
		sort: (m) => m.title.toLowerCase(),
	},
	{ key: "how", label: __("Counts by") },
	{ key: "reads", label: __("Reads"), sort: (m) => m.reads.toLowerCase() },
	{ key: "modified", label: __("Changed"), first: "desc", measure: (m) => changed(m) },
];

const open = (m) => go(host, metric_href(m.name));
function menu_for(m) {
	return [
		{
			group: __("Share"),
			hideLabel: true,
			options: [
				{ label: __("Copy Link"), icon: "lucide-link", onClick: () => copy_link(m) },
			],
		},
	];
}
async function copy_link(m) {
	const link = `${host.base_url || window.location.origin}${metric_href(m.name)}`;
	try {
		await navigator.clipboard.writeText(link);
		host.notify?.(__("Link copied"), "green");
	} catch {
		host.notify?.(link, "blue");
	}
}

emit("title", __("Metrics"));
call("frappe.client.has_permission", { doctype: "Metric", docname: "", perm_type: "create" })
	.then((r) =>
		emit(
			"actions",
			r?.has_permission
				? [
						{
							label: __("New Metric"),
							icon: "plus",
							kind: "primary",
							onClick: () => go(host, "/desk/insights/metrics/new"),
						},
				  ]
				: []
		)
	)
	.catch(() => null);

const count_words = computed(() => {
	const n = metrics.value?.length || 0;
	if (more.value) return __("The {0} changed last", [n]);
	return n === 1 ? __("1 metric") : __("{0} metrics", [n]);
});
const empty_words = computed(() =>
	search.value.trim()
		? __('No metric named "{0}"', [search.value.trim()])
		: __("No metrics yet. In Explore, a value's ⋯ saves it as a metric.")
);
const when = (value) => relative_time(value, host.locale, host.timezone);
const changed = (m) => `${m.modified_by} · ${when(m.modified)}`;
</script>

<template>
	<RecordList
		v-model:search="search"
		name="metrics"
		:rows="metrics"
		:columns="COLUMNS"
		:href="(m) => metric_href(m.name)"
		:icon="(m) => (m.certified ? 'lucide-badge-check' : 'lucide-sigma')"
		:menu="menu_for"
		:count_words="count_words"
		:empty_words="empty_words"
		:failed_words="__('The metrics could not be read')"
		:error="error"
		:search_label="__('Search metrics by name')"
		@open="open"
		@retry="load"
	>
		<template #cell-modified="{ row, cut }">
			<span class="truncate" :title="changed(row)">{{ cut(changed(row)) }}</span>
		</template>
	</RecordList>
</template>
