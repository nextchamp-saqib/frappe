<script setup>
// A number that would add amounts of several currencies, refused (grammar U1, the design's §5):
// what it would add, in the engine's words (`refused.says`), and a button per way it offers, with
// what that way leads to under it and what it changes as its tooltip, so each button shows where
// it goes before it is pressed. The only place a refusal of currencies is drawn.
//   shape "page"  where a result would be: Explore, the chart page, the metric page
//   shape "card"  a dashboard card or a metric tile: one line and small buttons
// With `taken` (a way shown for the visit), it is the line over that way's result instead: which
// way is shown, Back, and Keep for a person who may change what is saved.
import { computed } from "vue";
import { Button, Tooltip } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

const props = defineProps({
	// the engine's refusal: { says, currencies?, ways: [{ way, label, leads_to, changes, spec }] }
	refused: { type: Object, required: true },
	shape: { type: String, default: "page" },
	// the way being run, while it runs
	taking: { type: String, default: "" },
	// the way shown now, for the visit
	taken: { type: String, default: "" },
	// what the person can do with a way shown: "keep" (save it, an editor), else nothing
	can_keep: { type: Boolean, default: false },
	// what Keep says it changes ("Changes Net Sales on 2 dashboards")
	keep_detail: { type: String, default: "" },
	// the line under a way shown: whose it is
	taken_detail: { type: String, default: "" },
	keeping: { type: Boolean, default: false },
	// what going back to the ways is called: "Change" where the way is kept for the person
	back_label: { type: String, default: "" },
});
const emit = defineEmits(["take", "keep", "back"]);

const ways = computed(() => props.refused?.ways || []);
const heading = computed(() =>
	(props.refused?.currencies || []).length === 2
		? __("These amounts are in two currencies")
		: __("These amounts are in several currencies")
);
const shown = computed(() => ways.value.find((w) => w.way === props.taken) || null);
// the way that keeps each record's own books reads first as the one to take
const variant = (w) => (w.way === "per_company" ? "solid" : "subtle");
// no way to offer because the person may not read which currency each amount is in: who can help
const no_way = computed(() =>
	!ways.value.length && !(props.refused?.currencies || []).length
		? __("Ask your System Manager to let you read the currency of these amounts.")
		: ""
);
</script>

<template>
	<!-- a way shown: one line over its result -->
	<div
		v-if="shown"
		class="flex min-w-0 flex-wrap items-center gap-x-2 gap-y-1 text-sm"
		role="status"
		data-currency-taken
		:data-way="shown.way"
	>
		<span class="lucide-coins size-4 shrink-0 text-ink-gray-5" aria-hidden="true" />
		<span class="min-w-0 text-ink-gray-8">{{ shown.label }}</span>
		<span v-if="taken_detail" class="min-w-0 text-ink-gray-5">{{ taken_detail }}</span>
		<span class="ms-auto flex shrink-0 gap-1.5">
			<Button
				size="sm"
				variant="ghost"
				icon-left="lucide-undo-2"
				:label="back_label || __('Back')"
				data-currency-back
				@click="emit('back')"
			/>
			<Tooltip v-if="can_keep" :text="keep_detail || __('Save this way to the chart')">
				<Button
					size="sm"
					variant="solid"
					:label="__('Keep')"
					:loading="keeping"
					data-currency-keep
					@click="emit('keep')"
				/>
			</Tooltip>
		</span>
	</div>

	<!-- a card: one line and small buttons -->
	<div
		v-else-if="shape === 'card'"
		class="flex min-w-0 flex-col gap-2"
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
		<span v-if="no_way" class="text-p-sm text-ink-gray-5">{{ no_way }}</span>
		<div v-if="ways.length" class="flex min-w-0 flex-wrap gap-x-3 gap-y-2">
			<div v-for="w in ways" :key="w.way" class="flex min-w-0 max-w-full flex-col gap-0.5">
				<Tooltip :text="w.changes">
					<Button
						size="sm"
						:variant="variant(w)"
						:label="w.label"
						:loading="taking === w.way"
						:disabled="Boolean(taking) && taking !== w.way"
						:data-way="w.way"
						@click="emit('take', w)"
					/>
				</Tooltip>
				<span class="truncate text-xs text-ink-gray-5" :title="w.leads_to">{{
					w.leads_to
				}}</span>
			</div>
		</div>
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
			<template v-if="ways.length">{{ __("Choose how to show them:") }}</template>
		</p>
		<p v-if="no_way" class="mt-1 max-w-md text-p-sm text-ink-gray-5">{{ no_way }}</p>
		<div v-if="ways.length" class="mt-4 flex flex-wrap justify-center gap-x-4 gap-y-3">
			<div
				v-for="w in ways"
				:key="w.way"
				class="flex max-w-[16rem] flex-col items-center gap-1"
			>
				<Tooltip :text="w.changes">
					<Button
						:variant="variant(w)"
						:label="w.label"
						:loading="taking === w.way"
						:disabled="Boolean(taking) && taking !== w.way"
						:data-way="w.way"
						@click="emit('take', w)"
					/>
				</Tooltip>
				<span class="text-p-sm text-ink-gray-5">{{ w.leads_to }}</span>
			</div>
		</div>
	</div>
</template>
