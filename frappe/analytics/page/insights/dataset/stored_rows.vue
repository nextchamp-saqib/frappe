<script setup>
// The panel's Rows section (ticket 196): read live, or stored and refreshed hourly, daily or
// weekly, as a select a System Manager sets and saves with the Dataset. Under it the last refresh:
// when, how long, the file's size and, when the table counts another number, the rows stored, or why it failed, and Refresh now.
import { computed } from "vue";
import { Button, Select } from "frappe-ui";
import { useHost } from "@framework/ui/island";
import { translate as __ } from "@framework/ui/utils";

import Section from "../builder_shell/section.vue";
import { today } from "../dates.js";
import { as_of_words } from "./stored_words.js";

const props = defineProps({
	// {refresh, refresh_every}: what the page holds now
	doc: { type: Object, required: true },
	can_write: { type: Boolean, default: false },
	// `stored_state` as saved: the last refresh, and whether one is queued or running
	state: { type: Object, default: null },
	// the saved Dataset's refresh is not the one the page holds
	changed: { type: Boolean, default: false },
	asking: { type: Boolean, default: false },
	// a Query Dataset (ticket 210): always stored, refreshed after its inputs too, its rows as of
	// its oldest input's (`state.as_of`)
	query_kind: { type: Boolean, default: false },
	// the rows the table's footer counts: the refresh says its own count only when it differs
	shown_total: { type: Number, default: null },
});
const emit = defineEmits(["refresh"]);
const host = useHost();

const OPTIONS = [
	{ label: __("Live: read on every view"), value: "Live" },
	{ label: __("Stored, refreshed hourly"), value: "Hourly" },
	{ label: __("Stored, refreshed daily"), value: "Daily" },
	{ label: __("Stored, refreshed weekly"), value: "Weekly" },
];
const picked = computed({
	get: () => (props.doc.refresh === "Stored" ? props.doc.refresh_every || "Daily" : "Live"),
	set: (v) => {
		props.doc.refresh = v === "Live" ? "Live" : "Stored";
		if (v !== "Live") props.doc.refresh_every = v;
	},
});
const options = computed(() =>
	props.query_kind ? OPTIONS.filter((o) => o.value !== "Live") : OPTIONS
);
const shown = computed(() => OPTIONS.find((o) => o.value === picked.value)?.label || "");

const number = (n) => Number(n || 0).toLocaleString(host.locale || undefined);
function size_words(bytes) {
	if (bytes == null) return "";
	if (bytes < 1e6) return __("{0}\u00a0KB", [Math.max(1, Math.round(bytes / 1e3))]);
	return __("{0}\u00a0MB", [(bytes / 1e6).toFixed(1)]);
}
const stored = computed(() => props.state?.refresh === "Stored");
const busy = computed(() => props.asking || Boolean(props.state?.refreshing));
// what the saved Dataset does now, in one line
const line = computed(() => {
	if (props.changed && props.query_kind)
		return __("Its rows are read from its Datasets until the first refresh after you save.");
	if (props.changed)
		return props.doc.refresh === "Stored"
			? __("Its rows are read live until the first refresh after you save.")
			: __("Its stored rows are dropped when you save.");
	// a live one: the picker says "Live: read on every view" already
	if (!stored.value) return "";
	const s = props.state;
	if (busy.value && !s.last_refreshed) return __("Refreshing. Until it is done, it reads live.");
	if (!s.last_refreshed) return __("Not refreshed yet: it reads live until then.");
	const words = { today: today(host.timezone), locale: host.locale };
	const when = as_of_words(s.last_refreshed, words);
	const rows =
		props.shown_total === s.refreshed_rows
			? ""
			: s.refreshed_rows === 1
			? __("1 row stored")
			: __("{0} rows stored", [number(s.refreshed_rows)]);
	return [
		__("Refreshed {0}, in {1} s", [when, number(s.refresh_seconds)]),
		rows,
		size_words(s.size),
		// a Query Dataset's rows are as fresh as its oldest input's
		s.as_of && s.as_of !== s.last_refreshed
			? __("rows as of {0}", [as_of_words(s.as_of, words)])
			: "",
	]
		.filter(Boolean)
		.join(" · ");
});
</script>

<template>
	<Section :title="__('Rows')" :can_add="false" :count="1" data-section="rows">
		<template v-if="stored && !changed" #actions>
			<Button
				size="sm"
				variant="ghost"
				icon-left="lucide-refresh-cw"
				:label="busy ? __('Refreshing…') : __('Refresh now')"
				:loading="busy"
				:disabled="busy"
				data-dataset="refresh-now"
				@click="emit('refresh')"
			/>
		</template>
		<Select
			side="bottom"
			v-if="can_write"
			v-model="picked"
			:options="options"
			:aria-label="__('Rows')"
			data-dataset="refresh"
		/>
		<p v-else class="text-base text-ink-gray-7" data-dataset="refresh">{{ shown }}</p>
		<p v-if="line" class="text-p-sm text-ink-gray-5" data-dataset="refresh-line">{{ line }}</p>
		<p
			v-if="stored && !changed && state.last_error"
			class="flex items-start gap-1.5 text-p-sm text-ink-gray-7"
			role="alert"
			data-dataset="refresh-failed"
		>
			<span
				class="lucide-triangle-alert mt-0.5 size-3.5 shrink-0 text-ink-amber-6"
				aria-hidden="true"
			/>
			<span class="min-w-0 break-words">
				{{
					state.last_refreshed
						? __("The last refresh failed, so these are the rows before it: {0}", [
								state.last_error,
						  ])
						: __("The last refresh failed, so it reads live: {0}", [state.last_error])
				}}
			</span>
		</p>
	</Section>
</template>
