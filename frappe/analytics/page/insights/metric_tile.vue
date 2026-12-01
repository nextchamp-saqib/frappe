<script setup>
// One certified metric on the home page ("Numbers your team tracks"): this month's value and its
// change against last month, on the number card a dashboard draws (number_card.vue), one figure
// per currency. It asks the query engine itself, as the session user, and tells the page when the
// user may not compute it, so the page leaves it out. A metric whose amounts are in several
// currencies shows the engine's ways on the tile; the one pressed is kept for that person
// (metric_ways.js) and read on every later visit, here and on the metric's page.
import { computed, onMounted, ref, shallowRef } from "vue";
import { call } from "frappe-ui";
import { useHost } from "@framework/ui/island";
import { translate as __ } from "@framework/ui/utils";

import CurrencyRefusal from "./builder_shell/currency_refusal.vue";
import NumberCard from "./builder_shell/number_card.vue";
import { has_values, number_figures } from "./builder_shell/number_figures.js";
import { number_empty } from "./dashboard/card_filters.js";
import { metric_href } from "./explore_link.js";
import { plural } from "./explore/state.js";
import { keep_way, way_of } from "./metric/metric_ways.js";

const props = defineProps({
	metric: { type: Object, required: true },
});
const emit = defineEmits(["denied", "open"]);

const host = useHost();
const loading = ref(true);
const result = shallowRef(null);
// the engine's refusal of currencies, and the way shown in its place
const refusal = shallowRef(null);
const way = shallowRef(null);
const taking = ref("");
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

const ask = (spec) => call("frappe.analytics.api.query", { spec, compare_to_date: 1 });

async function load() {
	try {
		const answer = await ask({
			version: 1,
			metrics: [{ metric: props.metric.name }],
			time: { interval: "month", range: { last: 1, unit: "year" } },
		});
		if (answer.refused?.ways?.length) {
			refusal.value = answer.refused;
			const kept = await way_of(props.metric.name, answer.refused);
			if (kept) {
				result.value = await ask(kept.spec);
				way.value = kept;
				return;
			}
		}
		result.value = answer;
	} catch {
		// a source the user may not read, or anything else the engine refuses: not shown
		emit("denied", props.metric.name);
	} finally {
		loading.value = false;
	}
}

async function take(w) {
	taking.value = w.way;
	try {
		result.value = await ask(w.spec);
		way.value = w;
		// shown either way; one that could not be kept is asked again on the next visit
		keep_way(props.metric.name, w.way).catch(() => {});
	} catch {
		emit("denied", props.metric.name);
	} finally {
		taking.value = "";
	}
}
const asks_a_way = computed(() => Boolean(refusal.value && !way.value));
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
const subtitle = computed(() =>
	[number.value?.period, way.value?.label].filter(Boolean).join(" · ")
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
	<!-- a link, but not while its ways are buttons: those cannot sit in a link -->
	<component
		:is="asks_a_way ? 'div' : 'a'"
		:href="asks_a_way ? undefined : href"
		class="block min-w-0 rounded-4 text-left transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:outline-outline-gray-4 [&_[data-slot=chart-card]]:hover:border-outline-gray-3"
		:title="metric.description || metric.metric_name || metric.name"
		data-metric-tile
		@click="!asks_a_way && on_click($event)"
	>
		<NumberCard
			:title="__(metric.metric_name || metric.name)"
			:subtitle="subtitle"
			:figures="number?.figures || []"
			:delta="number?.delta || null"
			:loading="loading"
			:error="asks_a_way ? '' : result?.refused?.says || ''"
			:retry="!result?.refused"
			:empty="empty"
			:empty_message="empty_message"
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
			<template v-if="asks_a_way" #body>
				<CurrencyRefusal :refused="refusal" shape="card" :taking="taking" @take="take" />
			</template>
		</NumberCard>
	</component>
</template>
