<script setup>
// The Insights page: Desk gives it every route under /desk/insights, and the first part of the
// route picks the screen. A screen reports its own title and actions (decision 0010); the page
// reports which DocType a screen of one record stands for (decision 0019).
// Each screen loads on demand, so one does not wait for another's code.
import { computed, defineAsyncComponent, watch } from "vue";
import { useHost } from "@framework/ui/island";
import { translate as __ } from "@framework/ui/utils";

import Home from "./home.vue";

const props = defineProps({
	// decoded, as `frappe.get_route` gives it: a screen reads "Paid in 30 Days %" as it is
	route: { type: Array, default: () => [] },
	query: { type: Object, default: () => ({}) },
});
const emit = defineEmits(["title", "actions", "doctype", "parent", "indicator"]);

// /desk/insights/<screen>/…: a new screen is one row here
const SCREENS = {
	explore: defineAsyncComponent(() => import("./explore/explore_screen.vue")),
	// "dashboards": Desk reads /desk/insights/dashboard/<name> as the Dashboard form in the Insights
	// sidebar (router.js, take_shell_from), since "dashboard" is a DocType slug
	dashboards: defineAsyncComponent(() => import("./dashboard/dashboard_screen.vue")),
	// "metrics", as "dashboards": /desk/insights/metric/<name> is the Metric form
	metrics: defineAsyncComponent(() => import("./metric/metric_screen.vue")),
	// "datasets", as "metrics"
	datasets: defineAsyncComponent(() => import("./dataset/dataset_screen.vue")),
	"data-sources": defineAsyncComponent(() => import("./data_source/data_source_screen.vue")),
};
// a plural address with no name is its list, which the sidebar opens
const LISTS = {
	charts: defineAsyncComponent(() => import("./charts_screen.vue")),
	dashboards: defineAsyncComponent(() => import("./dashboards_list.vue")),
	metrics: defineAsyncComponent(() => import("./metrics_list.vue")),
	datasets: defineAsyncComponent(() => import("./datasets_list.vue")),
	"data-sources": defineAsyncComponent(() => import("./data_sources_list.vue")),
	columns: defineAsyncComponent(() => import("./columns_list.vue")),
};

// frappe-ui's own components, the reference a critic compares a control with; its code loads only
// on this route, and the route is there only in developer mode
if (useHost().developer_mode)
	SCREENS.reference = defineAsyncComponent(() => import("./reference/reference_screen.vue"));
// the mockups the builder's grammar is picked from (ticket 79), under the same rule
if (useHost().developer_mode)
	SCREENS.mockups = defineAsyncComponent(() => import("./mockups/mockups_screen.vue"));
// the builder's primitives in each state (ticket 91), under the same rule
if (useHost().developer_mode)
	SCREENS.gallery = defineAsyncComponent(() => import("./gallery/gallery_screen.vue"));

// what the screen is given: the rest of the route, and the query. /desk/insights/charts/<name> is a
// saved chart, which Explore draws ("charts", as "dashboards" above: /desk/insights/chart/<name> is
// the Chart form).
const target = computed(() => {
	const [first, ...rest] = props.route;
	if (first === "charts" && rest[0])
		return { screen: SCREENS.explore, route: [], query: { ...props.query, chart: rest[0] } };
	if (LISTS[first] && !rest[0]) return { screen: LISTS[first], route: [], query: props.query };
	return { screen: SCREENS[first] || null, route: rest, query: props.query };
});

// the sidebar lights a saved chart, a dashboard or a metric as it lights that record's form
const DOCTYPES = {
	charts: "Chart",
	dashboards: "Dashboard",
	metrics: "Metric",
	datasets: "Dataset",
	"data-sources": "Data Source",
	columns: "Analytics Column",
};
watch(
	() => DOCTYPES[props.route[0]] || null,
	(doctype) => emit("doctype", doctype),
	{ immediate: true }
);

// a record's page has a crumb back to its list (decisions/0022); a list, Explore and home have none
const LIST_LABELS = {
	charts: __("Charts"),
	dashboards: __("Dashboards"),
	metrics: __("Metrics"),
	datasets: __("Datasets"),
	"data-sources": __("Data Sources"),
	columns: __("Columns"),
};
watch(
	() => {
		const [first, name] = props.route;
		return name && LIST_LABELS[first] ? first : null;
	},
	(list) =>
		emit("parent", list ? { label: LIST_LABELS[list], href: `/desk/insights/${list}` } : null),
	{ immediate: true }
);

// a screen reports its own head; the one it replaces leaves none behind while the next one loads
watch(
	() => props.route[0],
	(now, before) => {
		if (now !== before) {
			emit("actions", []);
			emit("indicator", null);
		}
	}
);
</script>

<template>
	<!-- the room the island has, which a screen's panel reads (panel_tabs.vue), not the window's -->
	<div class="h-full w-full" style="container: insights / inline-size">
		<component
			:is="target.screen"
			v-if="target.screen"
			:key="route[0]"
			:route="target.route"
			:query="target.query"
			@title="emit('title', $event)"
			@actions="emit('actions', $event)"
			@indicator="emit('indicator', $event)"
		/>
		<Home v-else @title="emit('title', $event)" @actions="emit('actions', $event)" />
	</div>
</template>
