<script setup>
// Where the result would be, when there is none to show (grammar T1, T3 to T6). One shape per
// place: `page` fills the builder's result area, `card` is frappe-ui's chart card with its own
// loading, error and empty states, so a dashboard card and a page say the same thing.
//   first    Explore with nothing chosen: a heading, a line, and the source picker (the slot)
//   empty    no rows: which filter left nothing, and a button that opens it
//   loading  frappe-ui's placeholder; nothing it does not have yet
//   failed   what failed in the person's words, and Retry
//   refused  what is refused, and the ways out: one refusal for a chart, a metric, a dashboard and
//            a card (grammar T6, critic 6 #9). With no `detail` and no `actions` of the caller's,
//            it says what to do and offers Home and Explore, and goes there itself.
import { computed } from "vue";
import { Button, Skeleton } from "frappe-ui";
import { ChartCard, ChartContainer } from "frappe-ui/charts";
import { useHost } from "@framework/ui/island";
import { translate as __ } from "@framework/ui/utils";

import { refusal_parts, refused_go } from "../explore_link.js";

const props = defineProps({
	kind: { type: String, required: true },
	shape: { type: String, default: "page" },
	// a card's title and its period (U4)
	title: { type: String, default: "" },
	subtitle: { type: String, default: "" },
	// the main line: "No invoices are Overdue this month", "You cannot read Sales Invoice"
	message: { type: String, default: "" },
	// the line under it: what to do next
	detail: { type: String, default: "" },
	// [{ label, icon?, variant?, key }]; failed defaults to Retry
	actions: { type: Array, default: null },
	// false for a host that draws its own frame around the card
	card: { type: Boolean, default: true },
	// a page's icon, in place of its kind's: an empty dashboard is not "filters left nothing"
	icon: { type: String, default: "" },
});
const emit = defineEmits(["action"]);
const host = useHost();

const ICONS = {
	empty: "lucide-filter-x",
	failed: "lucide-cloud-alert",
	// a source the user may not read, or a step that asks what cannot be answered as it stands
	refused: "lucide-circle-slash",
	first: "lucide-telescope",
};
const buttons = computed(() => {
	if (props.actions) return props.actions;
	if (props.kind === "failed")
		return [{ key: "retry", label: __("Retry"), icon: "lucide-rotate-cw" }];
	if (props.kind === "refused") return refusal.value.actions;
	return [];
});
const refusal = computed(() => refusal_parts(props, __));
const detail_text = computed(() =>
	props.kind === "refused" ? refusal.value.detail : props.detail
);
// a refusal's own ways go where they say; a caller's buttons are the caller's
function act(key) {
	if (props.kind === "refused" && refusal.value.own) refused_go(host, key);
	else emit("action", key);
}
// a failure says that the result could not be shown, in red, and what failed under it in grey, as
// frappe-ui's chartcard-error and numbercard-error do: one failed state everywhere (critic 6 #28)
const headline = computed(() =>
	props.kind === "failed" ? props.message || __("Could not show the result") : props.message
);
const role = computed(() =>
	props.kind === "failed" || props.kind === "refused" ? "alert" : "status"
);
</script>

<template>
	<!-- a card: frappe-ui's own chart states, with our words and buttons in their slots -->
	<ChartCard v-if="shape === 'card'" :card="card" class="h-full" :data-result-state="kind">
		<ChartContainer
			:title="title"
			:subtitle="subtitle"
			:loading="kind === 'loading'"
			:error="kind === 'failed' || kind === 'refused' ? headline || ' ' : undefined"
			:empty="kind === 'empty' || kind === 'first'"
		>
			<template v-if="$slots['title-suffix']" #title-suffix
				><slot name="title-suffix"
			/></template>
			<template v-if="$slots.actions" #actions><slot name="actions" /></template>
			<template #error>
				<div class="flex max-w-xs flex-col items-center gap-1 px-2" :role="role">
					<span
						class="text-sm-medium"
						:class="kind === 'refused' ? 'text-ink-gray-8' : 'text-ink-red-7'"
						>{{ headline }}</span
					>
					<!-- a long reason is cut, whole on hover: the title and the buttons stay in a
					narrow card -->
					<span
						v-if="detail_text"
						class="line-clamp-3 text-p-sm text-ink-gray-5"
						:title="detail_text"
						>{{ detail_text }}</span
					>
					<div v-if="buttons.length" class="mt-1 flex flex-wrap justify-center gap-2">
						<Button
							v-for="b in buttons"
							:key="b.key"
							size="sm"
							:variant="b.variant || 'subtle'"
							:icon-left="b.icon"
							:label="b.label"
							@click="act(b.key)"
						/>
					</div>
				</div>
			</template>
			<template #empty>
				<div class="flex max-w-xs flex-col items-center gap-1 px-2" role="status">
					<span class="text-p-sm text-ink-gray-7">{{ message }}</span>
					<span v-if="detail_text" class="text-p-sm text-ink-gray-5">{{
						detail_text
					}}</span>
					<div v-if="buttons.length" class="mt-1 flex gap-2">
						<Button
							v-for="b in buttons"
							:key="b.key"
							size="sm"
							:variant="b.variant || 'subtle'"
							:icon-left="b.icon"
							:label="b.label"
							@click="act(b.key)"
						/>
					</div>
				</div>
			</template>
		</ChartContainer>
	</ChartCard>

	<!-- a page: where the result would be. Loading and failed take the card's own shapes (T4, T5):
	frappe-ui's block the size of the result, and its centred red line with the reason under it -->
	<div
		v-else-if="kind === 'loading'"
		class="flex h-full min-h-[12rem] flex-col p-3"
		role="status"
		:aria-label="__('Loading the result')"
		:data-result-state="kind"
	>
		<Skeleton class="min-h-[12rem] w-full flex-1 rounded-4" />
	</div>
	<div
		v-else-if="kind === 'failed'"
		class="flex h-full min-h-[12rem] flex-col items-center justify-center gap-1 px-6 py-12 text-center"
		role="alert"
		:data-result-state="kind"
	>
		<span class="text-sm-medium text-ink-red-7">{{ headline }}</span>
		<span v-if="detail_text" class="max-w-md text-p-sm text-ink-gray-5">{{
			detail_text
		}}</span>
		<div v-if="buttons.length" class="mt-1 flex gap-2">
			<Button
				v-for="b in buttons"
				:key="b.key"
				size="sm"
				:variant="b.variant || 'subtle'"
				:icon-left="b.icon"
				:label="b.label"
				@click="act(b.key)"
			/>
		</div>
	</div>
	<div
		v-else
		class="flex h-full min-h-0 flex-col items-center justify-center px-6 py-12 text-center"
		:role="kind === 'first' ? undefined : role"
		:data-result-state="kind"
	>
		<div class="grid size-10 place-items-center rounded-4 bg-surface-gray-2">
			<span
				:class="[
					icon || ICONS[kind],
					kind === 'failed' ? 'text-ink-red-7' : 'text-ink-gray-5',
				]"
				class="size-5"
				aria-hidden="true"
			/>
		</div>
		<component
			:is="kind === 'first' ? 'h2' : 'div'"
			class="mt-3 text-base-medium"
			:class="kind === 'failed' ? 'text-ink-red-7' : 'text-ink-gray-8'"
		>
			{{ message }}
		</component>
		<p v-if="detail_text" class="mt-1 max-w-md text-p-base text-ink-gray-5">
			{{ detail_text }}
		</p>
		<div v-if="$slots.default" class="mt-4 w-full max-w-sm text-left">
			<slot />
		</div>
		<div v-if="buttons.length" class="mt-4 flex gap-2">
			<Button
				v-for="b in buttons"
				:key="b.key"
				:variant="b.variant || 'subtle'"
				:icon-left="b.icon"
				:label="b.label"
				@click="act(b.key)"
			/>
		</div>
	</div>
</template>
