<script setup>
// A number that would add amounts of several currencies and that no way reads apart (grammar U1):
// what it would add, in the engine's words (`refused.says`). Every screen asks for the amounts
// apart (S1), so this shows only where the engine offers no way: a value beside them that cannot be
// read per currency, or a reader who may not read which currency each amount is in.
//   shape "page"  where a result would be: Explore, the chart page, the metric page
//   shape "card"  a dashboard card or a metric tile: one line
import { computed } from "vue";
import { translate as __ } from "@framework/ui/utils";

const props = defineProps({
	// the engine's refusal: { says, currencies? }
	refused: { type: Object, required: true },
	shape: { type: String, default: "page" },
});

const heading = computed(() =>
	(props.refused?.currencies || []).length === 2
		? __("These amounts are in two currencies")
		: __("These amounts are in several currencies")
);
// the person may not read which currency each amount is in: who can help
const no_currency = computed(() =>
	!(props.refused?.currencies || []).length
		? __("Ask your System Manager to let you read the currency of these amounts.")
		: ""
);
</script>

<template>
	<!-- a card: one line -->
	<div
		v-if="shape === 'card'"
		class="flex min-w-0 flex-col gap-1"
		role="alert"
		data-currency-refusal="card"
	>
		<div class="flex min-w-0 items-start gap-1.5">
			<span
				class="lucide-coins mt-0.5 size-3.5 shrink-0 text-ink-gray-5"
				aria-hidden="true"
			/>
			<span class="min-w-0 text-p-sm text-ink-gray-8" data-currency-says>{{
				refused.says
			}}</span>
		</div>
		<span v-if="no_currency" class="text-p-sm text-ink-gray-5">{{ no_currency }}</span>
	</div>

	<!-- a page: where the result would be -->
	<div
		v-else
		class="flex h-full min-h-0 flex-col items-center justify-center px-6 py-10 text-center"
		role="alert"
		data-currency-refusal="page"
	>
		<div class="grid size-10 place-items-center rounded-4 bg-surface-gray-2">
			<span class="lucide-coins size-5 text-ink-gray-5" aria-hidden="true" />
		</div>
		<h2 class="mt-3 text-base-medium text-ink-gray-8">{{ heading }}</h2>
		<p class="mt-1 max-w-md text-p-base text-ink-gray-6" data-currency-says>
			{{ refused.says }}
		</p>
		<p v-if="no_currency" class="mt-1 max-w-md text-p-sm text-ink-gray-5">
			{{ no_currency }}
		</p>
	</div>
</template>
