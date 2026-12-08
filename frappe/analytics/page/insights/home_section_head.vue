<script setup>
// A home section's heading (choice 34 A): the heading is the link to all of them ("Dashboards ›"),
// and a quiet + at the row's right makes a new one, its name on hover. One pattern for every
// section (quiet screens, rule 6).
import { Button } from "frappe-ui";

defineProps({
	title: { type: String, required: true },
	// the list of them all
	href: { type: String, required: true },
	// what + makes ("New dashboard"); none: no +
	new_label: { type: String, default: "" },
});
const emit = defineEmits(["all", "new"]);

// a real link: a plain click routes in place, Ctrl, Shift or middle click opens a tab
function on_click(event) {
	if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
	event.preventDefault();
	emit("all");
}
</script>

<template>
	<div class="flex h-7 items-center gap-2">
		<a
			:href="href"
			class="group flex items-center gap-1 rounded-3 text-lg font-semibold text-ink-gray-8 hover:text-ink-gray-9 focus-visible:outline focus-visible:outline-2 focus-visible:outline-outline-gray-4"
			data-home-all
			@click="on_click"
		>
			<h2
				class="group-hover:underline group-hover:decoration-outline-gray-3 group-hover:underline-offset-4"
			>
				{{ title }}
			</h2>
			<span class="lucide-chevron-right size-4 text-ink-gray-5" aria-hidden="true" />
		</a>
		<span class="flex-1" />
		<Button
			v-if="new_label"
			variant="ghost"
			icon="lucide-plus"
			:tooltip="new_label"
			:aria-label="new_label"
			data-home-new
			@click="emit('new')"
		/>
	</div>
</template>
