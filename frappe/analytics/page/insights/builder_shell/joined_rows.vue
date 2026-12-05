<script setup>
// A section's rows joined by "and" or "or" (grammar F2). Between two rows a small word says how
// they join: "and", plain text; "or", which a filter's "Or…" makes (S3), a button that turns it
// back to "and". The rows a run of "or" joins are one group, bracketed by a line in the gutter at
// their left, so "A or B and C" reads (A or B) and C.
// This is the one place the joins are drawn: a later design replaces this file and keeps its props.
//   rows: what each row is drawn from (the `row` slot draws it); joins[k]: how row k joins row
//   k - 1 ("or", else "and"); `toggle` asks for row k's "or" to turn to "and".
import { translate as __ } from "@framework/ui/utils";

const props = defineProps({
	rows: { type: Array, required: true },
	joins: { type: Array, default: () => [] },
	row_key: { type: Function, default: (row, k) => k },
	readonly: { type: Boolean, default: false },
});
const emit = defineEmits(["toggle"]);

const is_or = (k) => k > 0 && k < props.rows.length && props.joins[k] === "or";
// a row inside a run of "or", and the word between two of its rows, sit on the run's line
const in_run = (k) => is_or(k) || is_or(k + 1);
const word = (k) => (is_or(k) ? __("or") : __("and"));
// the run's line sits in the gutter, so its rows are as wide as the others
const RUN =
	"relative before:absolute before:inset-y-0 before:-left-2.5 before:w-0.5 before:rounded-full before:bg-outline-gray-3";
</script>

<template>
	<template v-for="(row, k) in rows" :key="row_key(row, k)">
		<div v-if="k" class="-my-1 flex py-1" :class="is_or(k) ? RUN : ''" data-join-row>
			<button
				v-if="is_or(k) && !readonly"
				type="button"
				class="h-5 rounded-3 bg-surface-gray-3 px-1.5 text-xs font-medium text-ink-gray-8 outline-none hover:bg-surface-gray-4 focus-visible:ring-2 focus-visible:ring-outline-gray-3"
				:title="__('Either holds. Click for and')"
				:aria-label="__('Joined by or: either holds. Click for and')"
				data-join="or"
				@click="emit('toggle', k)"
			>
				{{ word(k) }}
			</button>
			<span
				v-else
				class="h-5 px-1.5 text-xs leading-5 text-ink-gray-6"
				:class="is_or(k) ? 'font-medium text-ink-gray-8' : ''"
				:data-join="is_or(k) ? 'or' : 'and'"
				>{{ word(k) }}</span
			>
		</div>
		<div class="-my-1 min-w-0 py-1" :class="in_run(k) ? RUN : ''">
			<slot name="row" :row="row" :k="k" />
		</div>
	</template>
</template>
