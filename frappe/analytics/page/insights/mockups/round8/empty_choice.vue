<script setup>
// Choice 40 (ticket 229): a builder section with nothing in it (Columns, Filters, Group By,
// Values, Order). Today each says a grey sentence ("No columns of this chart's own: Group By and
// Values pick what shows"). A new chart on a source, every section empty; + adds a sample item,
// × takes it away.
//   A  a dash under the heading, muted, as any absent value
//   B  nothing: the heading and its + only; the section is one line
//   C  a quiet row that is itself the way to add ("+ Filter"), in place of the heading's +
import { computed, reactive, ref, watch } from "vue";
import { Button, TabButtons } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import Item from "../../builder_shell/item.vue";
import Section from "../../builder_shell/section.vue";
import Builder8 from "./builder8.vue";
import Table8 from "./table8.vue";
import { GROUPED, GROUPED_TABS } from "./sample8.js";

const props = defineProps({ idea: { type: String, required: true } });

const site = ref("desk");
const G = computed(() => GROUPED[site.value]);
// a section's name, the word on C's row, and the item + adds in each example
const SECTIONS = [
	{
		key: "Columns",
		add: __("Column"),
		item: { desk: ["Subject", "lucide-type"], shop: ["Customer", "lucide-type"] },
	},
	{
		key: "Filters",
		add: __("Filter"),
		item: {
			desk: ["Status", "lucide-circle-dot", "Open"],
			shop: ["Status", "lucide-circle-dot", "Paid"],
		},
	},
	{
		key: "Group By",
		add: __("Group"),
		item: { desk: ["Team", "lucide-type"], shop: ["Region", "lucide-type"] },
	},
	{
		key: "Values",
		add: __("Value"),
		item: { desk: ["Count", "lucide-sigma"], shop: ["Sum of Revenue", "lucide-sigma"] },
	},
	{
		key: "Order",
		add: __("Order"),
		item: {
			desk: ["Count", "lucide-arrow-down-wide-narrow", "High to low"],
			shop: ["Revenue", "lucide-arrow-down-wide-narrow", "High to low"],
		},
	},
];
const has = reactive({});
const start = () => SECTIONS.forEach((s) => (has[s.key] = false));
start();
watch(site, start);
const item = (s) => s.item[site.value];
</script>

<template>
	<div class="flex flex-col gap-2">
		<div class="flex flex-wrap items-center gap-x-4 gap-y-2">
			<div class="flex items-center gap-2">
				<span class="text-sm text-ink-gray-5">{{ __("Example") }}</span>
				<TabButtons v-model="site" :options="GROUPED_TABS" data-cases />
			</div>
			<Button
				variant="ghost"
				icon-left="lucide-rotate-ccw"
				:label="__('Start again')"
				data-reset
				@click="start"
			/>
		</div>
		<Builder8 :title="__('New chart')" :height="540">
			<template #result>
				<Table8 :columns="G.columns" :rows="G.rows" :max_rows="10" />
			</template>
			<Section :title="__('Source')" :can_add="false" :count="1">
				<Item :icon="G.source[1]" :label="G.source[0]" :removable="false" />
			</Section>
			<template v-for="(s, k) in SECTIONS" :key="s.key">
				<!-- A and B: the section as it is, with a dash or nothing -->
				<Section
					v-if="idea !== 'C'"
					:title="__(s.key)"
					:count="has[s.key] ? 1 : 0"
					:empty="idea === 'A' ? '—' : ''"
					:divider="k < SECTIONS.length - 1"
					@add="has[s.key] = true"
				>
					<Item
						:icon="item(s)[1]"
						:label="item(s)[0]"
						:value="item(s)[2] || ''"
						@remove="has[s.key] = false"
					/>
				</Section>
				<!-- C: an empty section is its heading and a quiet row that adds -->
				<Section
					v-else
					:title="__(s.key)"
					:can_add="has[s.key]"
					:count="1"
					:divider="k < SECTIONS.length - 1"
					@add="() => {}"
				>
					<Item
						v-if="has[s.key]"
						:icon="item(s)[1]"
						:label="item(s)[0]"
						:value="item(s)[2] || ''"
						@remove="has[s.key] = false"
					/>
					<button
						v-else
						type="button"
						class="flex h-7 items-center gap-2 rounded-4 px-2 text-left text-base text-ink-gray-5 hover:bg-surface-gray-2 hover:text-ink-gray-7"
						:data-add-row="s.key"
						@click="has[s.key] = true"
					>
						<span class="lucide-plus size-4" aria-hidden="true" />{{ s.add }}
					</button>
				</Section>
			</template>
		</Builder8>
	</div>
</template>
