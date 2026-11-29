<script setup>
// A saved chart Explore cannot show as steps (several sources, a formula it cannot split). It is
// drawn from its stored spec, read only: the chart, its result as a list, and the panel's one
// section saying what it is made from and why it cannot be changed here (finding 10, still a
// choice). A person can still see it, add it to a dashboard, export it, and read About.
import { computed, onMounted, ref, shallowRef } from "vue";
import { call } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import AnalyticsChart from "../chart/chart.vue";
import Item from "../builder_shell/item.vue";
import PanelTabs from "../builder_shell/panel_tabs.vue";
import Section from "../builder_shell/section.vue";
import { can_retry, error_text } from "../errors.js";
import { made_from_spec, why_fixed } from "./made_from.js";
import ResultView from "./result_view.vue";

const props = defineProps({
	// the chart as frappe.analytics.api.get_chart gives it
	chart: { type: Object, required: true },
	title: { type: String, default: "" },
	panel_open: { type: Boolean, default: true },
});

const result = shallowRef(null);
const error = ref(null);
const retry = ref(false);
const loading = ref(false);

async function refresh() {
	loading.value = true;
	error.value = null;
	retry.value = false;
	try {
		result.value = await call("frappe.analytics.api.query", {
			spec: props.chart.spec,
			// a Number card compares its last period with the one before
			compare_to_date: props.chart.chart_type === "Number" ? 1 : 0,
		});
	} catch (e) {
		error.value = error_text(e, __);
		retry.value = can_retry(e);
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
const why = computed(() => why_fixed(props.chart.spec, __));

defineExpose({ refresh, result, made_from });
</script>

<template>
	<div
		class="flex h-full min-h-0 w-full flex-col overflow-y-auto bg-surface-base md:flex-row-reverse md:overflow-hidden"
		data-builder-page
	>
		<PanelTabs
			v-if="panel_open"
			:tabs="['Data']"
			class="max-md:order-last max-md:w-full max-md:border-l-0 max-md:border-t"
		>
			<template #Data>
				<Section
					:title="__('Made from')"
					:can_add="false"
					:count="made_from.length"
					readonly
					:readonly_note="
						__(
							'Explore cannot change this chart yet: {0}. You can view it, export it and add it to a dashboard.',
							[why]
						)
					"
					data-explore="fixed-note"
				>
					<Item
						v-for="m in made_from"
						:key="m.kind + m.label"
						:icon="m.icon"
						:label="m.label"
						:value="m.kind"
						readonly
					/>
				</Section>
			</template>
		</PanelTabs>
		<main
			class="flex min-w-0 flex-1 flex-col gap-3 px-4 pb-3 pt-3 md:min-h-0"
			:aria-label="__('Result')"
			data-builder-main
		>
			<div
				v-if="show_chart"
				class="min-h-[180px] shrink-0 basis-[58%] overflow-hidden rounded-5 border border-outline-gray-2 p-3"
				data-explore="chart"
			>
				<AnalyticsChart
					:chart_type="chart.chart_type"
					:columns="result.columns"
					:rows="result.rows"
					:partial="result.partial"
					:options="options"
					:title="title"
					:card="false"
				/>
			</div>
			<ResultView
				:columns="result?.columns || []"
				:rows="result?.rows || []"
				:state="
					error
						? 'failed'
						: loading && !result
						? 'loading'
						: result?.rows.length
						? 'rows'
						: 'empty'
				"
				:message="error || ''"
				:actions="
					error && retry
						? [{ key: 'retry', label: __('Retry'), icon: 'lucide-rotate-cw' }]
						: []
				"
				:total="result ? result.rows.length : null"
				@action="refresh()"
			/>
		</main>
	</div>
</template>
