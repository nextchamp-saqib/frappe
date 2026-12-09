<script setup>
// Choice 49 (ticket 238): a link between two sites. Support's HD Customer names ERP's customers;
// a chart of tickets by customer group needs a link from one to the other, checked on their keys.
//   A  on the Dataset's column (today): Customer is a Link to Customer (ERP), "362 of 380 match"
//      under it, the ones that do not on hover
//   B  on the Data Source page: a section "Links to other sources", one row per link, its match
//      as a short bar
//   C  asked when a chart needs it: Explore says the two do not meet, and "Link them" shows the
//      match before it is saved
import { ref } from "vue";
import { Button } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import Page6 from "../round6/page6.vue";
import { MATCH, SITES } from "./sample9.js";
import { match_words } from "./run9.js";

defineProps({ idea: { type: String, required: true } });

const share = Math.round((MATCH.met / MATCH.of) * 100);
const COLUMNS = [
	["Ticket", "lucide-type", ""],
	["Customer", "lucide-link", "Customer (ERP)"],
	["Team", "lucide-link", "HD Team (Support)"],
	["Opened On", "lucide-calendar", ""],
	["Status", "lucide-list", ""],
];
const asked = ref(false);
const linked = ref(false);
</script>

<template>
	<div class="flex flex-col gap-2">
		<!-- A: on the Dataset's column -->
		<Page6
			v-if="idea === 'A'"
			title="HD Ticket (Support)"
			:parent="__('Datasets')"
			nav="Datasets"
			sources_item
			:height="460"
		>
			<div class="flex min-w-0 flex-1">
				<div class="flex flex-1 flex-col gap-2 p-4" aria-hidden="true">
					<span v-for="i in 6" :key="i" class="h-5 rounded-3 bg-surface-gray-2" />
				</div>
				<aside class="flex w-80 flex-col gap-1.5 border-l border-outline-gray-1 p-3">
					<h3 class="mb-1 text-sm font-semibold text-ink-gray-8">{{ __("Columns") }}</h3>
					<div
						v-for="[name, icon, to] in COLUMNS"
						:key="name"
						class="flex flex-col rounded-4 bg-surface-gray-2 px-2 py-1.5"
					>
						<div class="flex items-center gap-2 text-base">
							<span :class="icon" class="size-4 text-ink-gray-5" />
							<span class="flex-1 text-ink-gray-8">{{ name }}</span>
							<span v-if="to" class="truncate text-sm text-ink-gray-5">{{
								to
							}}</span>
						</div>
						<span
							v-if="name === 'Customer'"
							class="pl-6 text-sm text-ink-gray-5"
							:title="__('Not met: {0}', [MATCH.unmet.join(', ')])"
							data-match
							>{{ __("{0} match", [match_words(MATCH)]) }}</span
						>
					</div>
				</aside>
			</div>
		</Page6>

		<!-- B: on the Data Source page -->
		<Page6
			v-else-if="idea === 'B'"
			:title="SITES.desk.title"
			:parent="__('Data Sources')"
			nav="Data Sources"
			sources_item
			:height="460"
		>
			<template #actions><Button :label="__('Save')" disabled /></template>
			<div class="flex min-w-0 flex-1 flex-col gap-4 overflow-y-auto p-4">
				<section class="flex flex-col gap-2" data-links>
					<div class="flex items-center">
						<h3 class="flex-1 text-base font-semibold text-ink-gray-8">
							{{ __("Links to other sources") }}
						</h3>
						<Button variant="ghost" :aria-label="__('Add')"
							><template #icon><span class="lucide-plus size-4" /></template
						></Button>
					</div>
					<div
						class="flex items-center gap-3 rounded-4 bg-surface-gray-2 px-3 py-2 text-base"
					>
						<span class="text-ink-gray-8">HD Customer</span>
						<span class="lucide-arrow-right size-4 text-ink-gray-5" />
						<span class="text-ink-gray-8">Customer (ERP)</span>
						<span class="flex-1" />
						<span
							class="h-1.5 w-24 overflow-hidden rounded-full bg-surface-gray-4"
							:title="__('Not met: {0}', [MATCH.unmet.join(', ')])"
						>
							<span
								class="block h-full bg-surface-gray-7"
								:style="{ width: share + '%' }"
							/>
						</span>
						<span class="w-20 text-right text-sm tabular-nums text-ink-gray-6">{{
							match_words(MATCH)
						}}</span>
					</div>
				</section>
				<div class="flex flex-col gap-2" aria-hidden="true">
					<span v-for="i in 6" :key="i" class="h-5 rounded-3 bg-surface-gray-2" />
				</div>
			</div>
		</Page6>

		<!-- C: asked in Explore when a chart needs it -->
		<Page6 v-else :title="__('Explore')" nav="Explore" sources_item :height="460">
			<div class="flex min-w-0 flex-1">
				<div class="flex flex-1 flex-col gap-3 p-4">
					<div
						v-if="!linked"
						class="flex items-center gap-2 rounded-4 bg-surface-amber-1 px-3 py-2 text-base text-ink-gray-8"
						data-ask
					>
						<span class="lucide-triangle-alert size-4 text-ink-amber-3" />
						<span class="flex-1">{{
							__("Customer of HD Ticket (Support) is no link to Customer (ERP)")
						}}</span>
						<Button :label="__('Link them')" @click="asked = true" />
					</div>
					<div
						v-if="asked && !linked"
						class="flex w-80 flex-col gap-2 self-end rounded-5 border border-outline-gray-2 bg-surface-elevation-2 p-3 shadow-lg"
					>
						<span class="text-base text-ink-gray-8"
							>HD Ticket › Customer → Customer (ERP)</span
						>
						<span class="text-sm text-ink-gray-6">{{
							__("{0} match", [match_words(MATCH)])
						}}</span>
						<span class="text-sm text-ink-gray-5">{{
							__("Not met: {0}", [MATCH.unmet.join(", ")])
						}}</span>
						<div class="flex justify-end gap-2">
							<Button :label="__('Cancel')" @click="asked = false" />
							<Button variant="solid" :label="__('Link')" @click="linked = true" />
						</div>
					</div>
					<div v-if="linked" class="flex h-48 items-end gap-6 px-4" aria-hidden="true">
						<span
							v-for="h in [90, 55, 30, 20]"
							:key="h"
							class="w-10 rounded-t-3 bg-surface-gray-5"
							:style="{ height: h + '%' }"
						/>
					</div>
				</div>
				<aside
					class="flex w-72 flex-col gap-2 border-l border-outline-gray-1 p-3 text-base"
				>
					<span class="text-sm font-semibold text-ink-gray-8">{{ __("Group By") }}</span>
					<span class="rounded-4 bg-surface-gray-2 px-2 py-1 text-ink-gray-8"
						>Customer › Customer Group</span
					>
					<span class="text-sm font-semibold text-ink-gray-8">{{ __("Values") }}</span>
					<span class="rounded-4 bg-surface-gray-2 px-2 py-1 text-ink-gray-8">{{
						__("Count")
					}}</span>
					<span class="rounded-4 bg-surface-gray-2 px-2 py-1 text-ink-gray-8"
						>Net Sales</span
					>
				</aside>
			</div>
		</Page6>
	</div>
</template>
