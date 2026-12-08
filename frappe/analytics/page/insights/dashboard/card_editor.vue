<script setup>
// The builder panel for one card of a dashboard in Edit: Explore's state
// for the card's chart, or for the Metric or DocType it was added from, with Explore's own panel
// sections on Data and the Chart tab. The dashboard keeps one per card it has opened, so a card
// keeps its changes while another is selected, and saves them all on Save. The Chart tab says the
// card's period line (choice 8).
import { markRaw, onMounted, provide, reactive, ref, watch } from "vue";
import { TabList, TabPanel, TabTrigger, Tabs } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import ChartTab from "../builder_shell/chart_tab.vue";
import { types_of, why_not_of } from "../builder_shell/chart_options.js";
import ResultState from "../builder_shell/result_state.vue";
import FiltersSection from "../explore/filters_section.vue";
import GroupBySection from "../explore/group_by_section.vue";
import SourceSection from "../explore/source_section.vue";
import ValuesSection from "../explore/values_section.vue";
import { new_step } from "../explore/state.js";
import { use_explore } from "../explore/use_explore.js";
import { card_title } from "./use_dashboard.js";

const props = defineProps({
	// the draft item: {chart} for a saved chart, {from: {doctype, spec} | {spec, chart_type}} for a
	// new card (a metric's is its Number, metric_card.js)
	item: { type: Object, required: true },
});
const emit = defineEmits(["ready", "title"]);

const from = props.item.from || {};
const opened = reactive({
	route: from.doctype ? [from.doctype] : [],
	query: props.item.chart
		? { chart: props.item.chart }
		: from.spec
		? { spec: JSON.stringify(from.spec), chart_type: from.chart_type }
		: {},
});
const ex = use_explore(opened, { embedded: true });

// a new Source starts the card again on it, where Explore would open it on its own page
provide("explore", {
	...ex,
	go_to_source(type, name) {
		ex.steps.value = [new_step({ type, name })];
		ex.at.value = 0;
	},
});

const tab = ref("Data");

// what the card was when it opened: Save saves a card that changed, or a new one
// (a ref, so the leave guard's watcher sees the card settle)
const opened_as = ref(null);
watch(
	() => ex.opening.value,
	(now) => {
		if (!now && opened_as.value === null) opened_as.value = JSON.stringify(ex.steps.value);
	}
);
function changed() {
	return (
		!props.item.chart ||
		opened_as.value === null ||
		JSON.stringify(ex.steps.value) !== opened_as.value
	);
}

function set_options(options) {
	const { title, ...rest } = options;
	if (title !== undefined && title !== props.item.title) emit("title", title);
	ex.chart_options.value = rest;
}

onMounted(() => emit("ready", markRaw({ ex, changed })));
</script>

<template>
	<div class="flex min-h-0 flex-1 flex-col" data-card-editor>
		<ResultState
			v-if="ex.load_error.value"
			kind="failed"
			:message="__('This card cannot be changed here')"
			:detail="ex.load_error.value"
			:actions="[]"
		/>
		<Tabs v-else v-model="tab" class="flex min-h-0 flex-1 flex-col">
			<TabList class="shrink-0 px-4">
				<TabTrigger
					v-for="t in ['Data', 'Chart']"
					:key="t"
					:value="t"
					:label="__(t)"
					:data-tab="t"
				/>
			</TabList>
			<TabPanel
				value="Data"
				class="min-h-0 flex-1 overflow-y-auto px-4"
				data-builder-panel-body
			>
				<SourceSection />
				<template v-if="ex.step.value">
					<FiltersSection />
					<GroupBySection />
					<ValuesSection />
				</template>
			</TabPanel>
			<TabPanel
				value="Chart"
				class="min-h-0 flex-1 overflow-y-auto px-4"
				data-builder-panel-body
			>
				<ChartTab
					v-if="ex.step.value"
					:chart_type="ex.current_mode.value === 'rows' ? 'Table' : ex.chart_type.value"
					:options="{ ...ex.chart_options.value, title: card_title(item) }"
					:title_placeholder="ex.save_title.value"
					:types="
						types_of(
							ex.current_mode.value === 'rows' ? 'grouped' : ex.current_mode.value
						)
					"
					:why_not="
						why_not_of(
							ex.current_mode.value === 'rows' ? 'grouped' : ex.current_mode.value,
							__
						)
					"
					:y_placeholder="ex.labels.value[0] || ''"
					@update:chart_type="(v) => (ex.chart_type.value = v)"
					@update:options="set_options"
				/>
			</TabPanel>
		</Tabs>
	</div>
</template>
