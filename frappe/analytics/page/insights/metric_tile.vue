<script setup>
// One certified metric on the home page (Metrics): this month's value and its change against last
// month, on frappe-ui's own NumberCard, as it looks everywhere (choice 35): only what it draws, so no
// period line and one figure. It asks the query engine itself, as the session user, and tells the
// page when the user may not compute it, so the page leaves it out. A Metric that converts its
// amounts is one figure already; one in several currencies shows its first, the others on hover
// (the engine converts only a Metric saved to convert: `spec.Convert`).
import { computed, onMounted, ref, shallowRef } from "vue";
import { call, Tooltip } from "frappe-ui";
import { NumberCard } from "frappe-ui/charts";
import { useHost } from "@framework/ui/island";
import { translate as __ } from "@framework/ui/utils";

import { has_values, number_figures } from "./builder_shell/number_figures.js";
import { number_empty } from "./empty_words.js";
import { metric_href } from "./explore_link.js";
import { plural } from "./explore/state.js";
import { tile_card } from "./metric_tile.js";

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
// why there is no value, on hover over the card's dash (quiet screens, rule 2)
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
const card = computed(() =>
	tile_card(number.value, {
		locale: host.locale,
		formats: host.number_formats,
		empty: empty.value,
		empty_message: empty_message.value,
	})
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
	<Tooltip :text="card.tooltip" :disabled="!card.tooltip">
		<a
			:href="href"
			class="block h-full min-w-0 rounded-4 text-left transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:outline-outline-gray-4 [&_[data-slot=chart-card]]:hover:border-outline-gray-3"
			:title="card.tooltip ? undefined : metric.description || undefined"
			data-metric-tile
			@click="on_click"
		>
			<!-- as tall as its row's others: a card with no change keeps the grid's line -->
			<NumberCard
				class="h-full"
				:title="__(metric.metric_name || metric.name)"
				:value="card.value"
				:format="card.format"
				:delta="card.delta"
				:delta-suffix="card.deltaSuffix"
				:delta-format="card.deltaFormat"
				:delta-caption="card.deltaCaption"
				:negative-is-better="card.negativeIsBetter"
				:loading="loading"
				:error="result?.refused?.says || ''"
			>
				<template v-if="metric.certified" #title-suffix>
					<span
						class="lucide-badge-check size-3.5 text-ink-gray-4"
						role="img"
						:aria-label="__('Certified')"
					/>
				</template>
				<template #error="{ error }">
					<div class="line-clamp-2 text-p-sm text-ink-gray-7" role="alert">
						{{ error }}
					</div>
				</template>
			</NumberCard>
		</a>
	</Tooltip>
</template>
