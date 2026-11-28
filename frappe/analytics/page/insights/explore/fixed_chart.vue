<script setup>
// A saved chart Explore cannot show as steps: its first step reads more than one DocType. It is
// drawn from its stored spec, read only: the chart, and its result as a table. A person can still
// see it, add it to a dashboard, export its result, and read what it is made from in About.
import { computed, onMounted, ref, shallowRef } from "vue";
import { call } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import AnalyticsChart from "../chart/chart.vue";
import EmptyState from "../empty_state.vue";
import BuilderPage from "../builder_shell/builder_page.vue";
import ResultTable from "../builder_shell/result_table.vue";
import { made_from_spec } from "./made_from.js";

const props = defineProps({
	// the chart as frappe.analytics.api.get_chart gives it
	chart: { type: Object, required: true },
	title: { type: String, default: "" },
	panel_open: { type: Boolean, default: true },
});

const result = shallowRef(null);
const error = ref(null);
const loading = ref(false);

async function refresh() {
	loading.value = true;
	error.value = null;
	try {
		result.value = await call("frappe.analytics.api.query", {
			spec: props.chart.spec,
			// a Number card compares its last period with the one before
			compare_to_date: props.chart.chart_type === "Number" ? 1 : 0,
		});
	} catch (e) {
		error.value = e.messages?.join(" ") || e.message;
	} finally {
		loading.value = false;
	}
}
onMounted(refresh);

const options = computed(() => {
	const { title, description, explore, ...rest } = props.chart.options || {};
	return rest;
});
const show_chart = computed(
	() => props.chart.chart_type !== "Table" && Boolean(result.value?.rows?.length)
);
const made_from = computed(() => made_from_spec(props.chart.spec, __));

defineExpose({ refresh, result, made_from });
</script>

<template>
	<BuilderPage :panel_open="panel_open" :show_chart="show_chart" :tabs="['Data']">
		<template #chart>
			<div class="h-full" data-explore="chart">
				<AnalyticsChart
					:chart_type="chart.chart_type"
					:columns="result.columns"
					:rows="result.rows"
					:partial="result.partial"
					:currency_split="result.currency_split"
					:options="options"
					:title="title"
					:card="false"
				/>
			</div>
		</template>

		<EmptyState
			v-if="error"
			icon="lucide-circle-alert"
			:title="__('Could not show this')"
			:description="error"
		/>
		<ResultTable
			v-else
			:columns="result?.columns || []"
			:rows="result?.rows || []"
			:total="result ? result.rows.length : null"
			:loading="loading"
			data-explore="table"
		/>

		<template #data_tab>
			<div class="flex flex-col gap-3 py-3 text-base" data-explore="fixed-note">
				<p class="text-p-base text-ink-gray-7">
					{{
						__("This chart reads more than one DocType, so it cannot be changed here.")
					}}
				</p>
				<div class="flex flex-col gap-1">
					<div class="text-sm font-medium text-ink-gray-5">{{ __("Made from") }}</div>
					<div
						v-for="m in made_from"
						:key="m.kind + m.label"
						class="flex items-center gap-2 text-ink-gray-8"
					>
						<span :class="m.icon" class="size-4 shrink-0 text-ink-gray-5" />
						<span class="truncate">{{ m.label }}</span>
						<span class="ml-auto shrink-0 text-sm text-ink-gray-5">{{ m.kind }}</span>
					</div>
				</div>
			</div>
		</template>
	</BuilderPage>
</template>
