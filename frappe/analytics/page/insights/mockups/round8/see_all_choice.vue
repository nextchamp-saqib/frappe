<script setup>
// Choice 34 (ticket 229): a home section's way to all of them, and its one action. Today the
// Dashboards heading has two unlike buttons, "All dashboards" and "New Dashboard". One pattern
// for every home section (Dashboards, Recent charts, Metrics):
//   A  the heading is the link ("Dashboards ›"); a + at the row's right makes a new one
//   B  a quiet "All 11" by the heading; a new one is the grid's last tile, "+ New"
//   C  no link on home: the sidebar is the way to all, the heading says "4 of 11" in grey; a new
//      one is the page's one button, top right
import { computed, ref, watch } from "vue";
import { Button, TabButtons } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import Home8 from "./home8.vue";
import { HOMES, HOME_TABS } from "./sample8.js";

const props = defineProps({ idea: { type: String, required: true } });

const site = ref("shop");
const H = computed(() => HOMES[site.value]);
const said = ref("");
watch(site, () => (said.value = ""));
const say = (s) => (said.value = s);

const SECTIONS = computed(() => [
	{
		key: "dashboards",
		title: __("Dashboards"),
		new_label: __("New dashboard"),
		shown: H.value.dashboards.length,
		all: H.value.all_dashboards,
	},
	{
		key: "charts",
		title: __("Recent charts"),
		new_label: __("New chart"),
		shown: H.value.charts.length,
		all: H.value.all_charts,
	},
	{
		key: "metrics",
		title: __("Metrics"),
		new_label: __("New metric"),
		shown: H.value.metrics.length,
		all: H.value.all_metrics,
	},
]);
const go_all = (s) => say(__("The list of all {0} opens.", [s.title.toLowerCase()]));
const go_new = (s) => say(__("{0} opens.", [s.new_label]));
const fmt = (m) =>
	m.value == null
		? "—"
		: (m.currency ? m.currency + " " : "") + Number(m.value).toLocaleString("en-IN");
</script>

<template>
	<div class="flex flex-col gap-2">
		<div class="flex flex-wrap items-center gap-x-4 gap-y-2">
			<div class="flex items-center gap-2">
				<span class="text-sm text-ink-gray-5">{{ __("Example") }}</span>
				<TabButtons v-model="site" :options="HOME_TABS" data-cases />
			</div>
			<span class="text-sm text-ink-gray-5" data-said>{{ said }}</span>
		</div>
		<Home8 :height="720">
			<template v-if="idea === 'C'" #actions>
				<Button
					variant="solid"
					icon-left="lucide-plus"
					:label="__('New dashboard')"
					data-page-new
					@click="go_new(SECTIONS[0])"
				/>
			</template>
			<section
				v-for="s in SECTIONS"
				:key="s.key"
				class="flex flex-col gap-3"
				:data-home-section="s.key"
			>
				<div class="flex h-7 items-center gap-2">
					<!-- A: the heading is the link -->
					<button
						v-if="idea === 'A'"
						type="button"
						class="group flex items-center gap-1 rounded-3 text-lg font-semibold text-ink-gray-8 hover:text-ink-gray-9"
						data-all
						@click="go_all(s)"
					>
						<span
							class="group-hover:underline group-hover:decoration-outline-gray-3 group-hover:underline-offset-4"
							>{{ s.title }}</span
						>
						<span
							class="lucide-chevron-right size-4 text-ink-gray-5"
							aria-hidden="true"
						/>
					</button>
					<h2 v-else class="text-lg font-semibold text-ink-gray-8">{{ s.title }}</h2>
					<!-- B: "All 11" by the heading -->
					<button
						v-if="idea === 'B' && s.all > s.shown"
						type="button"
						class="text-base text-ink-gray-5 underline decoration-outline-gray-2 underline-offset-4 hover:text-ink-gray-7"
						data-all
						@click="go_all(s)"
					>
						{{ __("All {0}", [s.all]) }}
					</button>
					<!-- C: how many of how many, nothing to click -->
					<span
						v-if="idea === 'C' && s.all > s.shown"
						class="text-base text-ink-gray-5"
						>{{ __("{0} of {1}", [s.shown, s.all]) }}</span
					>
					<span class="flex-1" />
					<Button
						v-if="idea === 'A'"
						variant="ghost"
						icon="lucide-plus"
						:tooltip="s.new_label"
						:aria-label="s.new_label"
						data-new
						@click="go_new(s)"
					/>
				</div>

				<div v-if="s.key === 'dashboards'" class="grid grid-cols-4 gap-3">
					<button
						v-for="d in H.dashboards"
						:key="d[0]"
						type="button"
						class="flex h-11 items-center rounded-4 border border-outline-gray-1 bg-surface-elevation-2 px-4 text-left text-base-medium text-ink-gray-8 hover:border-outline-gray-3"
					>
						{{ d[0] }}
					</button>
					<button
						v-if="idea === 'B'"
						type="button"
						class="flex h-11 items-center gap-2 rounded-4 border border-dashed border-outline-gray-2 px-4 text-left text-base text-ink-gray-6 hover:border-outline-gray-3 hover:text-ink-gray-8"
						data-new
						@click="go_new(s)"
					>
						<span class="lucide-plus size-4" aria-hidden="true" />{{ __("New") }}
					</button>
				</div>

				<div v-else-if="s.key === 'charts'" class="flex flex-col">
					<div
						v-for="c in H.charts"
						:key="c[0]"
						class="flex h-9 items-center gap-2 border-b border-outline-gray-1 px-3 text-base text-ink-gray-8"
					>
						<span :class="c[2]" class="size-4 text-ink-gray-5" aria-hidden="true" />
						<span class="flex-1 truncate">{{ c[0] }}</span>
						<span class="w-24 text-ink-gray-6">{{ c[1] }}</span>
					</div>
					<button
						v-if="idea === 'B'"
						type="button"
						class="flex h-9 items-center gap-2 px-3 text-left text-base text-ink-gray-6 hover:text-ink-gray-8"
						data-new
						@click="go_new(s)"
					>
						<span class="lucide-plus size-4" aria-hidden="true" />{{ __("New") }}
					</button>
				</div>

				<div v-else class="grid grid-cols-4 gap-3">
					<div
						v-for="m in H.metrics"
						:key="m.title"
						class="flex flex-col gap-1 rounded-4 border border-outline-gray-1 px-4 py-3"
					>
						<span class="text-sm text-ink-gray-5">{{ m.title }}</span>
						<span
							class="text-xl font-semibold"
							:class="m.value == null ? 'text-ink-gray-4' : 'text-ink-gray-9'"
							>{{ fmt(m) }}</span
						>
					</div>
				</div>
			</section>
		</Home8>
	</div>
</template>
