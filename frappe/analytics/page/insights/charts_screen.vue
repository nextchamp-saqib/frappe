<script setup>
// The charts list, /desk/insights/charts: every chart the user may read, as frappe-ui's List draws
// one (grammar N2: the product's words, not Desk's raw list). Each row says its type, what it
// reads, who changed it and when, and the dashboards it is a card on; a click opens it; its ⋯ holds
// the chart page's own actions (chart_actions.js). Search asks the server; a column head sorts.
import { computed, onBeforeUnmount, ref, watch } from "vue";
import { call } from "frappe-ui";
import { useHost } from "@framework/ui/island";
import { translate as __ } from "@framework/ui/utils";
import { error_text } from "./errors.js";

import {
	chart_menu,
	chart_permissions,
	dropdown_groups,
	duplicate_chart,
} from "./chart_actions.js";
import ChartDialogs from "./chart_dialogs.vue";
import { CHART_ICONS, chart_type_word } from "./chart_kinds.js";
import { relative_time } from "./dates.js";
import { chart_href, dashboard_href, explore_href, go } from "./explore_link.js";
import AddToDashboard from "./explore/add_to_dashboard.vue";
import { card_width } from "./dashboard/grid_rows.js";
import { made_from_spec } from "./explore/made_from.js";
import RecordList from "./record_list.vue";

defineProps({
	route: { type: Array, default: () => [] },
	query: { type: Object, default: () => ({}) },
});
const emit = defineEmits(["title", "actions"]);
const host = useHost();

// a page of the newest first; a search reads the server, so a chart past the page is found
const PAGE = 200;
const charts = ref(null);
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
			doctype: "Chart",
			// what would refuse the reader is not offered; the page is full without it (critic 7 #3)
			leave_out_locked: 1,
			fields: ["name", "chart_name", "chart_type", "spec", "modified", "modified_by"],
			filters: q ? [["chart_name", "like", `%${q}%`]] : [],
			order_by: "modified desc",
			limit_page_length: PAGE + 1,
		});
		const used = rows.length
			? await call("frappe.client.get_list", {
					doctype: "Dashboard",
					fields: ["name", "dashboard_name", "`tabDashboard Item`.chart as chart"],
					filters: [["Dashboard Item", "chart", "in", rows.map((r) => r.name)]],
					limit_page_length: 0,
			  })
			: [];
		if (mine !== asked) return;
		const on = new Map();
		for (const d of used || []) {
			const list = on.get(d.chart) || [];
			if (!list.some((x) => x.name === d.name)) list.push(d);
			on.set(d.chart, list);
		}
		more.value = rows.length > PAGE;
		charts.value = rows.slice(0, PAGE).map((r) => ({
			name: r.name,
			title: r.chart_name || r.name,
			chart_type: r.chart_type,
			type: chart_type_word(r.chart_type),
			source: source_of(r.spec),
			modified: r.modified,
			modified_by: r.modified_by_name || r.modified_by,
			dashboards: on.get(r.name) || [],
		}));
	} catch (e) {
		if (mine !== asked) return;
		charts.value = charts.value || [];
		error.value = error_text(e, __);
	}
}
function source_of(spec) {
	try {
		return made_from_spec(JSON.parse(spec || "{}"), __)
			.map((m) => __(m.label))
			.join(", ");
	} catch {
		return "";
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
		sort: (c) => c.title.toLowerCase(),
	},
	{ key: "type", label: __("Type"), sort: (c) => c.type },
	{ key: "source", label: __("Reads"), sort: (c) => c.source.toLowerCase() },
	{ key: "modified", label: __("Changed"), first: "desc", measure: (c) => changed(c) },
	{
		key: "used",
		label: __("On dashboards"),
		measure: (c) => used_words(c),
		first: "desc",
		sort: (c) => c.dashboards.length,
	},
];

// -- a row: open it, and its menu

const open_chart = (c) => go(host, chart_href(c.name));
const may = ref({}); // chart name -> chart_permissions' answer, asked when its menu opens
function menu_for(c) {
	return dropdown_groups(
		chart_menu(
			{
				may: may.value[c.name] || null,
				on: {
					rename: () => dialogs.value?.rename(c_with_modified(c)),
					duplicate: () => duplicate(c),
					add: () => (adding.value = { chart: c, anchor: list.value?.anchor(c) }),
					copy_link: () => copy_link(c),
					remove: () => dialogs.value?.remove(c),
				},
			},
			__
		)
	);
}
const list = ref(null);
function opened(c) {
	if (!may.value[c.name])
		chart_permissions(c.name)
			.then((p) => (may.value = { ...may.value, [c.name]: p }))
			.catch(() => null);
}
const c_with_modified = (c) => ({ name: c.name, title: c.title, modified: c.modified });

const dialogs = ref(null);
const adding = ref(null);
async function duplicate(c) {
	try {
		const name = await duplicate_chart(c.name, __);
		go(host, chart_href(name));
	} catch (e) {
		host.notify?.(error_text(e, __), "red");
	}
}
async function copy_link(c) {
	const link = `${host.base_url || window.location.origin}${chart_href(c.name)}`;
	try {
		await navigator.clipboard.writeText(link);
		host.notify?.(__("Link copied"), "green");
	} catch {
		host.notify?.(link, "blue");
	}
}
// where a chart went, with a way there
const note = ref(null);
function added(c, dashboard) {
	const on = c.dashboards || [];
	if (!on.some((d) => d.name === dashboard))
		c.dashboards = [...on, { name: dashboard, dashboard_name: dashboard }];
	note.value = {
		text: __("{0} is on {1}", [c.title, dashboard]),
		action: {
			label: __("Open {0}", [dashboard]),
			onClick: () => go(host, dashboard_href(dashboard)),
		},
	};
}
function renamed({ name, title, modified }) {
	const c = charts.value?.find((x) => x.name === name);
	if (c) Object.assign(c, { title, modified });
}
function deleted(name) {
	charts.value = (charts.value || []).filter((c) => c.name !== name);
}

// -- the page head

emit("title", __("Charts"));
emit("actions", [
	{
		label: __("New Chart"),
		icon: "plus",
		kind: "primary",
		onClick: () => go(host, explore_href({})),
	},
]);

const count_words = computed(() => {
	const n = charts.value?.length || 0;
	if (more.value) return __("The {0} changed last", [n]);
	return n === 1 ? __("1 chart") : __("{0} charts", [n]);
});
const empty_words = computed(() =>
	search.value.trim()
		? __('No chart named "{0}"', [search.value.trim()])
		: __("No charts yet. Explore a DocType and save what you build as a chart.")
);
const used_words = (c) =>
	c.dashboards.length === 0
		? "–"
		: c.dashboards.length === 1
		? c.dashboards[0].dashboard_name || c.dashboards[0].name
		: __("{0} and {1} more", [
				c.dashboards[0].dashboard_name || c.dashboards[0].name,
				c.dashboards.length - 1,
		  ]);
const when = (value) => relative_time(value, host.locale, host.timezone);
const changed = (r) => `${r.modified_by} · ${when(r.modified)}`;
</script>

<template>
	<RecordList
		ref="list"
		v-model:search="search"
		name="charts"
		:rows="charts"
		:columns="COLUMNS"
		:href="(c) => chart_href(c.name)"
		:icon="(c) => CHART_ICONS[c.chart_type] || 'lucide-chart-column'"
		:menu="menu_for"
		:count_words="count_words"
		:empty_words="empty_words"
		:failed_words="__('The charts could not be read')"
		:error="error"
		:search_label="__('Search charts by name')"
		:note="note"
		@open="open_chart"
		@retry="load"
		@menu-open="opened"
		@dismiss-note="note = null"
	>
		<template #cell-used="{ row, cut }">
			<a
				v-if="row.dashboards.length === 1"
				:href="dashboard_href(row.dashboards[0].name)"
				class="relative truncate hover:underline"
				:title="used_words(row)"
				@click.prevent.stop="go(host, dashboard_href(row.dashboards[0].name))"
				>{{ cut(used_words(row)) }}</a
			>
			<span
				v-else
				class="truncate"
				:title="
					row.dashboards.length
						? row.dashboards.map((d) => d.dashboard_name || d.name).join(', ')
						: __('On no dashboard you can read')
				"
				>{{ cut(used_words(row)) }}</span
			>
		</template>
		<template #cell-modified="{ row, cut }">
			<span class="truncate" :title="changed(row)">{{ cut(changed(row)) }}</span>
		</template>
		<ChartDialogs ref="dialogs" @renamed="renamed" @deleted="deleted" />
		<AddToDashboard
			v-if="adding"
			:anchor="adding.anchor"
			:charts="[adding.chart.name]"
			:width="card_width(adding.chart.chart_type)"
			stay
			@added="(d) => added(adding.chart, d)"
			@close="adding = null"
		/>
	</RecordList>
</template>
