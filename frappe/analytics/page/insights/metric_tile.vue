<script setup>
// One certified metric on the home page ("Numbers your team tracks"): this month's value, the change
// against last month and the last twelve months as a line. It asks the query engine itself, as the
// session user, and tells the page when the user may not compute it, so the page leaves it out.
// The number is drawn as every Number chart is (chart.vue), one reading per currency.
import { onMounted, ref, shallowRef } from "vue";
import { call } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import AnalyticsChart from "./chart/chart.vue";
import { metric_href } from "./explore_link.js";

const props = defineProps({
	metric: { type: Object, required: true },
});
const emit = defineEmits(["denied", "open"]);

const loading = ref(true);
const result = shallowRef(null);

onMounted(load);

async function load() {
	try {
		result.value = await call("frappe.analytics.api.query", {
			spec: {
				version: 1,
				metrics: [{ metric: props.metric.name }],
				time: { interval: "month", range: { last: 1, unit: "year" } },
			},
			compare_to_date: 1,
		});
	} catch {
		// a source the user may not read, or anything else the engine refuses: not shown
		emit("denied", props.metric.name);
	} finally {
		loading.value = false;
	}
}

// a real link, so Ctrl+click and middle-click open a new tab: the metric's page
const href = metric_href(props.metric.name);
function on_click(event) {
	if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
	event.preventDefault();
	emit("open", props.metric);
}
</script>

<template>
	<a
		:href="href"
		class="block min-w-0 rounded-4 text-left transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:outline-outline-gray-4 [&_[data-slot=chart-card]]:hover:border-outline-gray-3"
		:title="metric.description || metric.metric_name || metric.name"
		data-metric-tile
		@click="on_click"
	>
		<AnalyticsChart
			chart_type="Number"
			:columns="result?.columns || []"
			:rows="result?.rows || []"
			:partial="result?.partial || null"
			:title="__(metric.metric_name || metric.name)"
			:loading="loading"
		>
			<template v-if="metric.certified" #title_suffix>
				<span
					class="lucide-badge-check size-3.5 text-ink-gray-4"
					:aria-label="__('Certified')"
				/>
			</template>
		</AnalyticsChart>
	</a>
</template>
