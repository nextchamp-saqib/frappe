<script setup>
// One certified metric on the home page ("Numbers your team tracks"): this month's value and its
// change against last month, on the number card a dashboard draws (number_card.vue), one figure
// per currency. It asks the query engine itself, as the session user, and tells the page when the
// user may not compute it, so the page leaves it out.
import { computed, onMounted, ref, shallowRef } from "vue";
import { call } from "frappe-ui";
import { useHost } from "@framework/ui/island";
import { translate as __ } from "@framework/ui/utils";

import NumberCard from "./builder_shell/number_card.vue";
import { number_figures } from "./builder_shell/number_figures.js";
import { metric_href } from "./explore_link.js";

const props = defineProps({
	metric: { type: Object, required: true },
});
const emit = defineEmits(["denied", "open"]);

const host = useHost();
const loading = ref(true);
const result = shallowRef(null);
const number = computed(() =>
	result.value
		? number_figures(result.value.columns, result.value.rows, {
				partial: result.value.partial,
				locale: host.locale,
				__,
		  })
		: null
);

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
		<NumberCard
			:title="__(metric.metric_name || metric.name)"
			:subtitle="number?.period || ''"
			:figures="number?.figures || []"
			:delta="number?.delta || null"
			:loading="loading"
			:error="result?.refused?.says || ''"
			:retry="!result?.refused"
			:locale="host.locale"
			:formats="host.number_formats"
		>
			<template v-if="metric.certified" #title-suffix>
				<span
					class="lucide-badge-check size-3.5 text-ink-gray-4"
					role="img"
					:aria-label="__('Certified')"
				/>
			</template>
		</NumberCard>
	</a>
</template>
