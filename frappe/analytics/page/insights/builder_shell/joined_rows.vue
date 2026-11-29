<script setup>
// A section's rows joined by "and" or "or" (grammar F2, choice 11 pick C). Between two rows a
// small word says how they join, "and" by default; a click turns it. The rows a run of "or" joins
// are one group, bracketed by a line in the gutter at their left, so "A or B and C" reads (A or B) and C.
// This is the one place the joins are drawn: a later design replaces this file and keeps its props.
//   rows: what each row is drawn from (the `row` slot draws it); joins[k]: how row k joins row
//   k - 1 ("or", else "and"); `toggle` asks for row k's join to turn.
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
			<span
				v-if="readonly"
				class="h-5 px-1.5 text-xs leading-5 text-ink-gray-6"
				:data-join="is_or(k) ? 'or' : 'and'"
				>{{ word(k) }}</span
			>
			<button
				v-else
				type="button"
				class="h-5 rounded-3 px-1.5 text-xs outline-none focus-visible:ring-2 focus-visible:ring-outline-gray-3"
				:class="
					is_or(k)
						? 'bg-surface-gray-3 font-medium text-ink-gray-8 hover:bg-surface-gray-4'
						: 'bg-surface-gray-2 text-ink-gray-6 hover:bg-surface-gray-3'
				"
				:aria-label="
					is_or(k)
						? __('Joined by or: either holds. Click for and')
						: __('Joined by and: both hold. Click for or')
				"
				:data-join="is_or(k) ? 'or' : 'and'"
				@click="emit('toggle', k)"
			>
				{{ word(k) }}
			</button>
		</div>
		<div class="-my-1 min-w-0 py-1" :class="in_run(k) ? RUN : ''">
			<slot name="row" :row="row" :k="k" />
		</div>
	</template>
</template>
