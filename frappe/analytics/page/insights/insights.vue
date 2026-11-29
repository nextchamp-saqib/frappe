<script setup>
// The Insights page: Desk gives it every route under /desk/insights, and the first part of the
// route picks the screen. A screen reports its own title and actions (decision 0010); the page
// reports which DocType a screen of one record stands for (decision 0019).
// Each screen loads on demand, so one does not wait for another's code.
import { computed, defineAsyncComponent, watch } from "vue";
import { useHost } from "@framework/ui/island";

import { go } from "./explore_link.js";
import Home from "./home.vue";

const props = defineProps({
	route: { type: Array, default: () => [] },
	query: { type: Object, default: () => ({}) },
});
const emit = defineEmits(["title", "actions", "doctype"]);

// /desk/insights/<screen>/…: a new screen is one row here
const SCREENS = {
	explore: defineAsyncComponent(() => import("./explore/explore_screen.vue")),
	// "dashboards": Desk reads /desk/insights/dashboard/<name> as the Dashboard form in the Insights
	// sidebar (router.js, take_shell_from), since "dashboard" is a DocType slug
	dashboards: defineAsyncComponent(() => import("./dashboard/dashboard_screen.vue")),
	// "metrics", as "dashboards": /desk/insights/metric/<name> is the Metric form
	metrics: defineAsyncComponent(() => import("./metric/metric_screen.vue")),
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
	return { screen: SCREENS[first] || null, route: rest, query: props.query };
});

// /desk/insights/charts with no name is no chart: the charts list, as the sidebar's Charts opens
const host = useHost();
watch(
	() => props.route[0] === "charts" && !props.route[1],
	(bare) => bare && go(host, "/desk/insights/chart", { replace: true }),
	{ immediate: true }
);

// the sidebar lights a saved chart, a dashboard or a metric as it lights that record's form
const DOCTYPES = { charts: "Chart", dashboards: "Dashboard", metrics: "Metric" };
watch(
	() => DOCTYPES[props.route[0]] || null,
	(doctype) => emit("doctype", doctype),
	{ immediate: true }
);

// a screen reports its own head; the one it replaces leaves none behind while the next one loads
watch(
	() => props.route[0],
	(now, before) => {
		if (now !== before) emit("actions", []);
	}
);
</script>

<template>
	<component
		:is="target.screen"
		v-if="target.screen"
		:key="route[0]"
		:route="target.route"
		:query="target.query"
		@title="emit('title', $event)"
		@actions="emit('actions', $event)"
	/>
	<Home
		v-else-if="route[0] !== 'charts'"
		@title="emit('title', $event)"
		@actions="emit('actions', $event)"
	/>
</template>
