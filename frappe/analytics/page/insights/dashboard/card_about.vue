<script setup>
// A card's ⓘ by its title (choice 39 A): its description (about_body.vue) and what the dashboard's
// bar did not reach, a click, a tap or Enter away, wrapped, since a one-line tooltip runs off a
// phone's screen. Amber while something is wrong now; the description says what, first.
import { Button, Popover } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import AboutBody from "../chart/about_body.vue";

defineProps({
	title: { type: String, default: "" },
	description: { type: String, default: "" },
	parts: { type: Object, default: () => ({}) },
	metric_names: { type: Array, default: () => [] },
	// what the bar did not reach: [{key, why}]
	notes: { type: Array, default: () => [] },
	wrong: { type: Boolean, default: false },
});
</script>

<template>
	<Popover align="start" @click.stop>
		<template #trigger>
			<Button
				variant="ghost"
				size="sm"
				icon="lucide-info"
				class="!size-5 !min-w-0"
				:class="wrong ? '!text-ink-amber-6' : '!text-ink-gray-5'"
				:aria-label="__('About {0}', [title])"
				:data-warn="wrong ? '' : null"
				data-card-about
				@click.stop
			/>
		</template>
		<div
			class="flex w-[min(22rem,calc(100vw-2rem))] flex-col gap-2 p-3"
			data-card-about-body
			@click.stop
		>
			<AboutBody
				:description="description"
				:parts="parts"
				:metric_names="metric_names"
				:more="notes.map((n) => ({ key: n.key, label: __('Dashboard'), words: n.why }))"
			/>
		</div>
	</Popover>
</template>
