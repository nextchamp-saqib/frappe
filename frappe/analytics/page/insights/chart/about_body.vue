<script setup>
// A chart's description, one label and its words a line (about_lines.js): what the ⓘ by a chart's
// title opens on the chart page, in Explore and on a dashboard's card. What is wrong now leads,
// its label in amber. The saved Metrics it counts by say their own filters, asked when it opens.
import { computed, onMounted, ref } from "vue";
import { call } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import { about_lines } from "./about_lines.js";

const props = defineProps({
	// the chart's own description, in the person's words
	description: { type: String, default: "" },
	// about_lines' parts but `metrics`
	parts: { type: Object, default: () => ({}) },
	// the saved Metrics it counts by
	metric_names: { type: Array, default: () => [] },
	// lines of the caller's own after the description's, `{key, label, words}`
	more: { type: Array, default: () => [] },
});

const metric_words = ref([]);
onMounted(async () => {
	const names = [...new Set(props.metric_names.filter(Boolean))];
	if (!names.length) return;
	const found = await call("frappe.analytics.page.insights.api.search_metrics", {
		names,
	}).catch(() => []);
	metric_words.value = (found || [])
		.filter((m) => m.filter_words?.length)
		.map((m) => [m.metric_name || m.name, m.filter_words.join(` ${__("and")} `)]);
});
const lines = computed(() => [
	...about_lines({ ...props.parts, metrics: metric_words.value }, __),
	...props.more,
]);
</script>

<template>
	<div class="flex flex-col gap-2" data-about-body>
		<p v-if="description.trim()" class="text-p-sm text-ink-gray-8" data-about-description>
			{{ description.trim() }}
		</p>
		<dl
			v-if="lines.length"
			class="grid grid-cols-[4.5rem_1fr] gap-x-3 gap-y-1.5 text-p-sm"
			data-about-lines
		>
			<template v-for="l in lines" :key="l.key">
				<dt
					:class="l.wrong ? 'text-ink-amber-6' : 'text-ink-gray-5'"
					:data-about-wrong="l.wrong ? '' : null"
				>
					{{ l.label }}
				</dt>
				<dd class="min-w-0 break-words text-ink-gray-8">{{ l.words }}</dd>
			</template>
		</dl>
	</div>
</template>
