<script setup>
// One certified metric on the home page (Metrics): this month's value and its change against last
// month, on the number card a dashboard draws (number_card.vue). It asks the query engine itself,
// as the session user, and tells the page when the user may not compute it, so the page leaves it
// out. One figure a tile (quiet screens, rule 3): a metric whose amounts are in several currencies
// shows its first, and "+1" beside its name says the others, whole on hover; its page shows all.
import { computed, onMounted, ref, shallowRef } from "vue";
import { call, Tooltip } from "frappe-ui";
import { useHost } from "@framework/ui/island";
import { translate as __ } from "@framework/ui/utils";

import NumberCard from "./builder_shell/number_card.vue";
import { figure_text, has_values, number_figures } from "./builder_shell/number_figures.js";
import { number_empty } from "./empty_words.js";
import { metric_href } from "./explore_link.js";
import { plural } from "./explore/state.js";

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
				covers: result.value.covers,
				locale: host.locale,
				__,
		  })
		: null
);

onMounted(load);

async function load() {
	try {
		result.value = await call("frappe.analytics.page.insights.api.query", {
			spec: {
				version: 1,
				metrics: [{ metric: props.metric.name }],
				time: { interval: "month", range: { last: 1, unit: "year" } },
			},
			compare_to_date: 1,
			// amounts of several currencies, one figure per currency (S1)
			apart: 1,
		});
	} catch {
		// a source the user may not read, or anything else the engine refuses: not shown
		emit("denied", props.metric.name);
	} finally {
		loading.value = false;
	}
}

// nothing in the twelve months it reads, or nothing yet this month: one empty state, said as
// that (T3, critic 5 #13), never "No data to show" beside "0 vs 1–1 Nov"
const nothing_yet = computed(() => number.value?.nothing_yet || "");
const empty = computed(
	() =>
		Boolean(result.value) &&
		!result.value.refused &&
		(Boolean(nothing_yet.value) || !has_values(result.value.columns, result.value.rows))
);
// a dashboard's number card's words, cut where the tile has no room, never others (critic 5 A-5)
const empty_message = computed(() => {
	if (!empty.value) return "";
	const doctype = props.metric.doctype || props.metric.document_type;
	return number_empty(
		{
			result: result.value,
			number: number.value,
			many: doctype ? plural(__(doctype)) : "",
			title: __(props.metric.metric_name || props.metric.name),
			own_period: __("Last 12 months"),
		},
		__
	).message;
});
const subtitle = computed(() => number.value?.period || "");
const figures = computed(() => number.value?.figures || []);
const others = computed(() =>
	figures.value
		.slice(1)
		.map((f) => figure_text(f, { locale: host.locale, formats: host.number_formats }))
		.join(" · ")
);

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
			:subtitle="subtitle"
			:figures="figures.slice(0, 1)"
			:delta="number?.delta || null"
			:loading="loading"
			:error="result?.refused?.says || ''"
			:retry="!result?.refused"
			:empty="empty"
			:empty_message="empty_message"
			:locale="host.locale"
			:formats="host.number_formats"
		>
			<template v-if="metric.certified || others" #title-suffix>
				<span
					v-if="metric.certified"
					class="lucide-badge-check size-3.5 text-ink-gray-4"
					role="img"
					:aria-label="__('Certified')"
				/>
				<Tooltip v-if="others" :text="others">
					<span class="text-sm tabular-nums text-ink-gray-5" data-tile-more
						>+{{ figures.length - 1 }}</span
					>
				</Tooltip>
			</template>
		</NumberCard>
	</a>
</template>
