<script setup>
// Choice 33 (ticket 229): the home page's Explore cards. Today each card repeats a table icon and
// a grey line ("1,000+ rows", "Dataset") and the list runs to every Dataset. In every idea the
// section shows the eight the person opens most, and its heading opens the rest (as 34 A draws it).
//   A  names only: one quiet tile per name; a Dataset's own icon after its name, the one kind that
//      differs; how many rows on hover
//   B  a list as Desk draws one: name, kind, rows, in columns, said once in the head
//   C  by kind: "DocTypes" and "Datasets" said once as small headings, the names as buttons
import { computed, ref, watch } from "vue";
import { Button, TabButtons, Tooltip } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import Home8 from "./home8.vue";
import { HOMES, HOME_TABS } from "./sample8.js";

const props = defineProps({ idea: { type: String, required: true } });

const site = ref("shop");
const H = computed(() => HOMES[site.value]);
const shown = computed(() => [...H.value.sources].sort((a, b) => b.used - a.used).slice(0, 8));
const opened = ref("");
watch(site, () => (opened.value = ""));
const open = (name) => (opened.value = __("Explore opens on {0}.", [name]));
const all = () => (opened.value = __("The list of every DocType and Dataset you can read opens."));
const kinds = computed(() => [
	{ label: __("DocTypes"), items: shown.value.filter((s) => !s.dataset) },
	{ label: __("Datasets"), items: shown.value.filter((s) => s.dataset) },
]);
</script>

<template>
	<div class="flex flex-col gap-2">
		<div class="flex flex-wrap items-center gap-x-4 gap-y-2">
			<div class="flex items-center gap-2">
				<span class="text-sm text-ink-gray-5">{{ __("Example") }}</span>
				<TabButtons v-model="site" :options="HOME_TABS" data-cases />
			</div>
			<span class="text-sm text-ink-gray-5" data-said>{{ opened }}</span>
		</div>
		<Home8 :height="idea === 'B' ? 560 : 420">
			<section class="flex flex-col gap-3" data-explore>
				<!-- the way to all of them as 34 A draws it: the heading is the link -->
				<div class="flex h-7 items-center gap-2">
					<button
						type="button"
						class="group flex items-center gap-1 rounded-3 text-lg font-semibold text-ink-gray-8 hover:text-ink-gray-9"
						data-all
						@click="all"
					>
						<span
							class="group-hover:underline group-hover:decoration-outline-gray-3 group-hover:underline-offset-4"
							>{{ __("Explore") }}</span
						>
						<span
							class="lucide-chevron-right size-4 text-ink-gray-5"
							aria-hidden="true"
						/>
					</button>
				</div>

				<!-- A: names only -->
				<div v-if="idea === 'A'" class="grid grid-cols-4 gap-3">
					<Tooltip
						v-for="s in shown"
						:key="s.name"
						:text="
							s.dataset
								? __('Dataset · {0} rows', [s.rows])
								: __('{0} rows', [s.rows])
						"
					>
						<button
							type="button"
							class="flex h-11 min-w-0 items-center gap-2 rounded-4 border border-outline-gray-1 bg-surface-elevation-2 px-4 text-left text-base-medium text-ink-gray-8 transition-colors hover:border-outline-gray-3"
							data-card
							@click="open(s.name)"
						>
							<span class="truncate">{{ s.name }}</span>
							<span
								v-if="s.dataset"
								class="lucide-database size-3.5 shrink-0 text-ink-gray-4"
								:aria-label="__('Dataset')"
							/>
						</button>
					</Tooltip>
				</div>

				<!-- B: a list, as Desk draws one -->
				<div v-else-if="idea === 'B'" class="flex flex-col">
					<div
						class="grid h-8 grid-cols-[1fr_8rem_8rem] items-center border-b border-outline-gray-1 px-3 text-sm text-ink-gray-5"
					>
						<span>{{ __("Name") }}</span>
						<span>{{ __("Kind") }}</span>
						<span class="text-right">{{ __("Rows") }}</span>
					</div>
					<button
						v-for="s in shown"
						:key="s.name"
						type="button"
						class="grid h-10 grid-cols-[1fr_8rem_8rem] items-center rounded-3 border-b border-outline-gray-1 px-3 text-left text-base hover:bg-surface-gray-1"
						data-card
						@click="open(s.name)"
					>
						<span class="truncate text-ink-gray-8">{{ s.name }}</span>
						<span class="text-ink-gray-6">{{
							s.dataset ? __("Dataset") : __("DocType")
						}}</span>
						<span class="text-right tabular-nums text-ink-gray-6">{{ s.rows }}</span>
					</button>
				</div>

				<!-- C: by kind -->
				<div v-else class="flex flex-col gap-4">
					<div
						v-for="k in kinds.filter((x) => x.items.length)"
						:key="k.label"
						class="flex flex-col gap-2"
					>
						<span class="text-sm text-ink-gray-5">{{ k.label }}</span>
						<div class="flex flex-wrap gap-2">
							<Button
								v-for="s in k.items"
								:key="s.name"
								size="md"
								:label="s.name"
								data-card
								@click="open(s.name)"
							/>
						</div>
					</div>
				</div>
			</section>
			<section class="flex flex-col gap-3">
				<div class="flex h-7 items-center">
					<h2 class="text-lg font-semibold text-ink-gray-8">{{ __("Dashboards") }}</h2>
				</div>
				<div class="grid grid-cols-4 gap-3">
					<div
						v-for="d in H.dashboards"
						:key="d[0]"
						class="flex h-11 items-center rounded-4 border border-outline-gray-1 px-4 text-base-medium text-ink-gray-8"
					>
						{{ d[0] }}
					</div>
				</div>
			</section>
		</Home8>
	</div>
</template>
