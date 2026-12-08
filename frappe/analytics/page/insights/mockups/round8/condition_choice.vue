<script setup>
// Choice 41 (ticket 229): a condition on a value, such as "customers whose revenue is above
// 1,00,000". Today it is added from Filters, in one list with the filters on rows ("Status is
// Paid"), and people do not expect it there.
//   A  kept in Filters, told apart: the + lists rows and totals in two groups; a condition on a
//      total sits under a hairline, after the row filters, with the value's own icon
//   B  on the value itself: the value's list ends with "Keep only… above / below"; the value's
//      row then says "> 1,00,000"
//   C  on the result, as a spreadsheet's column filter: the value's column head opens "Keep
//      above / below"; a chip over the result says it and takes it off
import { computed, ref, watch } from "vue";
import { Button, Dropdown, TabButtons } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import Item from "../../builder_shell/item.vue";
import PickerPopover from "../../builder_shell/picker_popover.vue";
import Section from "../../builder_shell/section.vue";
import Builder8 from "./builder8.vue";
import Table8 from "./table8.vue";
import { fmt, keep_rows, order_rows } from "./run8.js";
import { GROUPED, GROUPED_TABS } from "./sample8.js";

const props = defineProps({ idea: { type: String, required: true } });

const site = ref("shop");
const G = computed(() => GROUPED[site.value]);
const col = (key) => G.value.columns.find((c) => c.key === key);
const value = computed(() => col(G.value.value));
const STEPS = { shop: [50000, 100000, 250000], desk: [50, 100, 150] };
const cond = ref(null);
const start = () => (cond.value = null);
watch(site, start);

const columns = computed(() => [col(G.value.label_key), value.value]);
const rows = computed(() =>
	order_rows(keep_rows(G.value.rows, cond.value), [{ key: G.value.value, desc: true }])
);
const money = computed(() => (value.value.money ? value.value.money + " " : ""));
const said = (c) =>
	c ? `${c.op === "above" ? ">" : "<"} ${money.value}${fmt(c.value, "en-IN")}` : "";
const OPS = [
	["above", __("Above"), "lucide-chevron-right"],
	["below", __("Below"), "lucide-chevron-left"],
];
// a condition's steps: above or below, then the number
const op_items = () =>
	OPS.map(([op, label, icon]) => ({
		key: `op:${op}`,
		label,
		icon,
		next: () => ({
			title: label,
			groups: [
				{
					label: "",
					items: STEPS[site.value].map((n) => ({
						key: `cond:${op}:${n}`,
						label: `${money.value}${fmt(n, "en-IN")}`,
						icon: "lucide-hash",
						cond: { key: G.value.value, op, value: n },
					})),
				},
			],
		}),
	}));

const open = ref(null);
function open_at(what, el, root, current = []) {
	open.value = {
		what,
		anchor: el?.closest?.("section")?.querySelector("[data-section-head]") || el,
		opener: el,
		root,
		current,
	};
}
const value_label = computed(() => __("Sum of {0}", [value.value.label]));
// A: the Filters + lists rows, then totals
const open_filters = (el) =>
	open_at("filters", el, {
		title: __("Filter"),
		placeholder: __("Search"),
		groups: [
			{
				label: __("Rows"),
				items: G.value.columns
					.filter((c) => c.kind === "text")
					.map((c) => ({
						key: c.key,
						label: c.label,
						icon: "lucide-type",
						disabled: true,
						title: __("Not drawn in this mockup"),
					})),
			},
			{
				label: __("Totals"),
				items: [
					{
						key: "total",
						label: value_label.value,
						icon: "lucide-sigma",
						next: () => ({
							title: value_label.value,
							groups: [{ label: "", items: op_items() }],
						}),
					},
				],
			},
		],
	});
// B: the value's own list
const open_value = (el) =>
	open_at(
		"value",
		el,
		{
			title: value_label.value,
			groups: [
				{
					label: "",
					items: [
						{ key: "sum", label: value_label.value, icon: "lucide-sigma" },
						{
							key: "count",
							label: __("Count"),
							icon: "lucide-sigma",
							disabled: true,
							title: __("Not drawn in this mockup"),
						},
					],
				},
				{
					label: __("Keep only"),
					items: [
						...op_items(),
						...(cond.value
							? [{ key: "all", label: __("Keep all"), icon: "lucide-x" }]
							: []),
					],
				},
			],
		},
		["sum"]
	);
function picked({ item }) {
	if (item.cond) cond.value = item.cond;
	else if (item.key === "all") cond.value = null;
}
// C: the column head's menu
const head_menu = computed(() => [
	{
		group: "",
		options: [
			{ label: __("High to low"), icon: "lucide-arrow-down-wide-narrow" },
			{ label: __("Low to high"), icon: "lucide-arrow-up-narrow-wide" },
		],
	},
	...OPS.map(([op, label]) => ({
		group: __("Keep {0}", [label.toLowerCase()]),
		options: STEPS[site.value].map((n) => ({
			label: `${money.value}${fmt(n, "en-IN")}`,
			icon: cond.value?.op === op && cond.value.value === n ? "lucide-check" : "",
			onClick: () => (cond.value = { key: G.value.value, op, value: n }),
		})),
	})),
]);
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
		<Builder8 :title="__('{0} by {1}', [value.label, col(G.label_key).label])" :height="560">
			<template #result>
				<!-- C: the condition said over the result, with its × -->
				<div v-if="idea === 'C' && cond" class="flex">
					<span
						class="flex h-7 items-center gap-1.5 rounded-4 bg-surface-gray-2 pl-2.5 text-base text-ink-gray-8"
						data-chip
					>
						{{ value.label }} {{ said(cond) }}
						<button
							type="button"
							class="grid h-7 w-7 place-items-center rounded-r-4 text-ink-gray-5 hover:bg-surface-gray-3"
							:aria-label="__('Remove')"
							@click="cond = null"
						>
							<span class="lucide-x size-3.5" aria-hidden="true" />
						</button>
					</span>
				</div>
				<Table8 :columns="columns" :rows="rows">
					<template #head="{ column }">
						<Dropdown
							v-if="idea === 'C' && column.key === value.key"
							:options="head_menu"
							align="end"
						>
							<button
								type="button"
								class="inline-flex items-center gap-1 rounded-3 px-1 hover:bg-surface-gray-2 hover:text-ink-gray-8"
								data-value-head
							>
								{{ column.label }}
								<span class="lucide-chevron-down size-3.5" aria-hidden="true" />
							</button>
						</Dropdown>
						<span v-else>{{ column.label }}</span>
					</template>
				</Table8>
			</template>

			<Section :title="__('Source')" :can_add="false" :count="1">
				<Item :icon="G.source[1]" :label="G.source[0]" :removable="false" />
			</Section>
			<Section
				:title="__('Filters')"
				:count="1"
				:adding="open?.what === 'filters'"
				@add="({ opener }) => (idea === 'A' ? open_filters(opener) : null)"
			>
				<Item
					icon="lucide-calendar"
					:label="__('Posting Date')"
					:value="__('This year')"
				/>
				<!-- A: a condition on a total, after the row filters, under a hairline -->
				<template v-if="idea === 'A' && cond">
					<div class="my-0.5 border-t border-outline-gray-1" />
					<Item
						icon="lucide-sigma"
						:label="value_label"
						:value="said(cond)"
						data-cond-item
						@remove="cond = null"
					/>
				</template>
			</Section>
			<Section :title="__('Group By')" :count="1">
				<Item icon="lucide-type" :label="col(G.label_key).label" />
			</Section>
			<Section :title="__('Values')" :count="1" :divider="false">
				<Item
					icon="lucide-sigma"
					:label="value_label"
					:value="idea === 'B' ? said(cond) : ''"
					:active="open?.what === 'value'"
					data-value-item
					@open="(el) => (idea === 'B' ? open_value(el) : null)"
				/>
			</Section>
		</Builder8>
		<PickerPopover
			v-if="open"
			:anchor="open.anchor"
			:opener="open.opener"
			width="anchor"
			:root="open.root"
			:current="open.current"
			@pick="picked"
			@close="open = null"
		/>
	</div>
</template>
