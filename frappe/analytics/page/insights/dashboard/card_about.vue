<script setup>
// A card's ⓘ by its title (choice 39 A): it opens the chart page's About under it, the same
// panel (explore/about.vue), with what the dashboard's bar did not reach after its description.
// Amber while something is wrong now; About says what, first.
import { ref } from "vue";
import { Button } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import About from "../explore/about.vue";

defineProps({
	title: { type: String, default: "" },
	// the saved chart; none for a card being made
	chart: { type: String, default: "" },
	description: { type: String, default: "" },
	parts: { type: Object, default: () => ({}) },
	metric_names: { type: Array, default: () => [] },
	made_from: { type: Array, default: () => [] },
	// what the bar did not reach: [{key, why}]
	notes: { type: Array, default: () => [] },
	wrong: { type: Boolean, default: false },
});

const at = ref(null);
// a click on the ⓘ that closed About does not open it again
let closed_at = 0;
function toggle(e) {
	if (performance.now() - closed_at < 300) return;
	at.value = at.value ? null : e.currentTarget;
}
function close() {
	at.value = null;
	closed_at = performance.now();
}
</script>

<template>
	<Button
		variant="ghost"
		size="sm"
		icon="lucide-info"
		class="!size-5 !min-w-0"
		:class="wrong ? '!text-ink-amber-6' : '!text-ink-gray-5'"
		:aria-label="__('About {0}', [title])"
		:aria-expanded="Boolean(at)"
		:data-warn="wrong ? '' : null"
		data-card-about
		@click.stop="toggle"
	/>
	<About
		v-if="at"
		:anchor="at"
		:chart="chart"
		:description="description"
		:parts="parts"
		:metric_names="metric_names"
		:made_from="made_from"
		:more="notes.map((n) => ({ key: n.key, label: __('Dashboard'), words: n.why }))"
		@close="close"
	/>
</template>
