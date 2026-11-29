<script setup>
// A number on a card, as compact as frappe-ui's NumberCard and built on its ChartCard: the title,
// the figure, and the period under it (grammar U4, which NumberCard has no line for). A sum over
// two currencies is one figure per currency, never one added figure (U1), each written as Desk
// writes it when the site's formats are given. A long figure steps down a size instead of running
// out of the card; its whole text is on hover. No value, a load and a failure are NumberCard's own
// three states, with Retry on a failure. A refusal is not a failure: it is said in plain ink with
// a lock, as the page and the chart card say it (T6).
import { computed } from "vue";
import { Button, Skeleton } from "frappe-ui";
import { ChartCard } from "frappe-ui/charts";
import { translate as __ } from "@framework/ui/utils";

import { cell_text } from "./result_format.js";

const props = defineProps({
	title: { type: String, required: true },
	// the period the figure covers, and any filter of the card's own
	subtitle: { type: String, default: "" },
	// [{ value, currency? }]: one per currency
	figures: { type: Array, default: () => [] },
	loading: { type: Boolean, default: false },
	// what failed, in the person's words
	error: { type: String, default: "" },
	retry: { type: Boolean, default: true },
	// what the person may not read ("You cannot read Sales Invoice")
	refused: { type: String, default: "" },
	locale: { type: String, default: undefined },
	// the site's number formats, as the result table takes them
	formats: { type: Object, default: null },
});
const emit = defineEmits(["retry"]);

const present = (v) => v !== null && v !== undefined && !Number.isNaN(v);
const shown = computed(() => props.figures.filter((f) => present(f.value)));
function text(f) {
	const column = f.currency ? { type: "currency", currency: f.currency } : { type: "number" };
	return cell_text(f.value, column, {}, props.locale, props.formats);
}
const texts = computed(() => shown.value.map((f) => ({ ...f, text: text(f) })));
// one figure at NumberCard's size; more, or a long one, a size down so they fit the card
const size = computed(() => {
	const longest = Math.max(0, ...texts.value.map((t) => t.text.length));
	if (texts.value.length === 1 && longest <= 14) return "text-3xl-semibold";
	if (longest <= 18) return "text-2xl-semibold";
	return "text-xl-semibold";
});
const spoken = computed(() => texts.value.map((t) => t.text).join(__(" and ")));
</script>

<template>
	<ChartCard
		data-number-card
		:data-state="
			refused
				? 'refused'
				: error
				? 'error'
				: loading
				? 'loading'
				: shown.length
				? 'ready'
				: 'empty'
		"
	>
		<div class="relative flex min-w-0 flex-col gap-1.5">
			<div
				class="flex min-w-0 items-center gap-1.5 text-sm text-ink-gray-5"
				data-slot="chart-header"
			>
				<span class="min-w-0 truncate" :title="title">{{ title }}</span>
			</div>

			<template v-if="refused">
				<div
					class="flex min-w-0 items-center gap-1.5 text-sm-medium text-ink-gray-8"
					role="alert"
				>
					<span
						class="lucide-lock size-3.5 shrink-0 text-ink-gray-5"
						aria-hidden="true"
					/>
					<span class="min-w-0 truncate" :title="refused">{{ refused }}</span>
				</div>
				<div class="truncate text-sm text-ink-gray-5">
					{{ __("Ask your System Manager for access") }}
				</div>
			</template>

			<template v-else-if="error">
				<div class="text-sm-medium text-ink-red-7" role="alert">
					{{ __("Could not show this number") }}
				</div>
				<div class="flex min-w-0 items-center gap-2">
					<span
						class="min-w-0 flex-1 truncate text-p-sm text-ink-gray-5"
						:title="error"
						>{{ error }}</span
					>
					<Button
						v-if="retry"
						size="sm"
						variant="ghost"
						icon-left="lucide-rotate-cw"
						:label="__('Retry')"
						@click="emit('retry')"
					/>
				</div>
			</template>

			<template v-else-if="loading">
				<div
					class="relative truncate text-3xl-semibold tabular-nums"
					role="status"
					:aria-label="__('Loading')"
				>
					<Skeleton class="absolute inset-y-1 start-0 w-28 rounded-4" />
					<span class="invisible">0</span>
				</div>
				<Skeleton class="my-0.5 h-4 w-32 rounded-4" />
			</template>

			<template v-else-if="!shown.length">
				<div class="text-3xl-semibold tabular-nums text-ink-gray-4">—</div>
				<div class="truncate text-sm text-ink-gray-5">
					{{ subtitle ? __("No data · {0}", [subtitle]) : __("No data") }}
				</div>
			</template>

			<template v-else>
				<div
					class="flex min-w-0 flex-wrap items-baseline gap-x-3 gap-y-0.5 tabular-nums text-ink-gray-9"
					:class="size"
					:aria-label="spoken"
				>
					<span
						v-for="(t, k) in texts"
						:key="t.currency || k"
						class="max-w-full truncate"
						:title="t.text"
						>{{ t.text }}</span
					>
				</div>
				<div v-if="subtitle" class="truncate text-sm text-ink-gray-5" :title="subtitle">
					{{ subtitle }}
				</div>
			</template>
		</div>
	</ChartCard>
</template>
