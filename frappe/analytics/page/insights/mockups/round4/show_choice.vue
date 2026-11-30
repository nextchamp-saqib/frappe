<script setup>
// Choice 22c (ticket 138): the Show and Slices popovers. Show (the Order section) and Slices (a
// pie's Chart tab) are one setting, the step's `limit` and `other` (ticket 130); both open
// explore/show_editor.vue today, an editor with no head and no keys, a blank height above it at
// 390, and an Apply for "All". The ideas:
//   A  the picker's own list: All, the first 5, 10, 20, Another number…, and The rest as Other
//   B  the editor kept, with a head and keys, as tall as it is; All applies at a click
//   C  frappe-ui's Dropdown: the numbers as items, Other as its switch item
import { computed, ref } from "vue";
import { Dropdown, Switch, TabButtons, TextInput } from "frappe-ui";
import { ChartCard, DonutChart } from "frappe-ui/charts";
import { translate as __ } from "@framework/ui/utils";

import EditorStep from "../../builder_shell/editor_step.vue";
import Item from "../../builder_shell/item.vue";
import PickerPopover from "../../builder_shell/picker_popover.vue";
import Section from "../../builder_shell/section.vue";
import { TOP_CUSTOMERS, inr } from "../sample.js";
import Frame4 from "./frame4.vue";

const props = defineProps({ idea: { type: String, required: true } });

const CUSTOMERS = [
	...TOP_CUSTOMERS,
	...["Gulf Fasteners LLC", "Sharma Hardware Mart", "Coastal Paints", "Delta Tools"].map(
		(customer, k) => ({
			customer,
			net_sales: (8.2 - k * 0.7) * 1e5,
		})
	),
];
const show = ref({ limit: 10, other: true });
const data = computed(() => {
	const n = show.value.limit;
	if (!n || n >= CUSTOMERS.length) return CUSTOMERS;
	const rest = CUSTOMERS.slice(n).reduce((t, r) => t + r.net_sales, 0);
	return [
		...CUSTOMERS.slice(0, n),
		...(show.value.other ? [{ customer: __("Other"), net_sales: rest }] : []),
	];
});
const words = computed(() =>
	show.value.limit
		? __("The first {0}", [show.value.limit]) + (show.value.other ? __(", Other") : "")
		: __("All")
);
const PRESETS = [5, 10, 20];

const tab = ref("Data");
const open = ref(null);
const draft = ref(null);
function anchor_of(el) {
	return el.closest("section")?.querySelector("[data-section-head]") || el;
}
// A: a list level, as every picker's
function show_level(title) {
	return {
		title,
		hints: "always",
		placeholder: __("{0}…", [title]),
		groups: [
			{
				label: "",
				items: [
					{ key: "n:0", label: __("All"), icon: "lucide-list" },
					...PRESETS.map((n) => ({
						key: "n:" + n,
						label: __("The first {0}", [n]),
						icon: "lucide-list-filter",
					})),
					{
						key: "n:other",
						label: __("Another number…"),
						icon: "lucide-pencil",
						next: () => ({
							kind: "editor",
							title: __("How many show"),
							editor: "number",
							full: 180,
						}),
					},
				],
			},
			{
				label: __("The rest"),
				items: [
					{
						key: "other",
						label: __("The rest as one row, Other"),
						icon: show.value.other ? "lucide-square-check" : "lucide-square",
						hint: show.value.other ? __("on") : __("off"),
						...(show.value.limit
							? {}
							: { disabled: true, hint: __("with All there is no rest") }),
					},
				],
			},
		],
	};
}
function open_show(el, what) {
	const title = what === "slices" ? __("Slices") : __("Show");
	draft.value = {
		some: Boolean(show.value.limit),
		limit: show.value.limit || 10,
		other: show.value.other,
	};
	open.value = {
		what,
		anchor: anchor_of(el),
		opener: el,
		root: props.idea === "A" ? show_level(title) : { kind: "editor", title, editor: "show" },
		current: [
			PRESETS.includes(show.value.limit) || !show.value.limit
				? "n:" + show.value.limit
				: "n:other",
		],
		full: props.idea === "A" ? 260 : 190,
	};
}
function picked({ item, value }) {
	if (value) show.value = value;
	else if (item?.key === "other") show.value = { ...show.value, other: !show.value.other };
	else if (item?.key?.startsWith("n:"))
		show.value = { ...show.value, limit: Number(item.key.slice(2)) };
}
const SOME = [
	{ label: __("All"), value: "all" },
	{ label: __("The first"), value: "some" },
];
const why_not = computed(() => {
	const d = draft.value;
	if (!d?.some) return "";
	const n = Number(d.limit);
	return Number.isInteger(n) && n >= 1 ? "" : __("Type how many show: a whole number from 1");
});
// C: frappe-ui's Dropdown
const menu = computed(() => [
	{
		group: __("Show"),
		hideLabel: true,
		options: [
			{
				label: __("All"),
				icon: "lucide-list",
				selected: !show.value.limit,
				onClick: () => (show.value = { ...show.value, limit: 0 }),
			},
			...PRESETS.map((n) => ({
				label: __("The first {0}", [n]),
				icon: "lucide-list-filter",
				selected: show.value.limit === n,
				onClick: () => (show.value = { ...show.value, limit: n }),
			})),
			{
				label: __("Another number"),
				icon: "lucide-pencil",
				submenu: [3, 15, 25, 50].map((n) => ({
					label: __("The first {0}", [n]),
					selected: show.value.limit === n,
					onClick: () => (show.value = { ...show.value, limit: n }),
				})),
			},
		],
	},
	{
		group: __("The rest"),
		options: [
			{
				label: __("As one row, Other"),
				switch: true,
				switchValue: show.value.other,
				disabled: !show.value.limit,
				onClick: (v) => (show.value = { ...show.value, other: v }),
			},
		],
	},
]);
</script>

<template>
	<div class="flex flex-col gap-2">
		<Frame4 v-model:tab="tab" :height="480">
			<template #result>
				<div class="flex h-full min-h-0 flex-col p-3">
					<ChartCard class="min-h-[260px] flex-1 analytics-mock-chart">
						<DonutChart
							:key="words"
							class="h-full"
							:title="__('Net Sales by Customer')"
							:subtitle="__('This year')"
							:data="data"
							category="customer"
							value="net_sales"
							:format="(v) => inr(v)"
							:max-slices="data.length"
							:center-label="
								show.limit && !show.other
									? __('The first {0}', [show.limit])
									: __('Net Sales')
							"
						/>
					</ChartCard>
				</div>
			</template>

			<Section :title="__('Source')" :can_add="false" :count="1">
				<Item
					icon="lucide-file-text"
					:label="__('Sales Invoice')"
					:value="__('1,688 rows')"
					:removable="false"
				/>
			</Section>
			<Section :title="__('Group By')" :can_add="false" :count="1">
				<Item icon="lucide-link" :label="__('Customer')" :removable="false" />
			</Section>
			<Section :title="__('Values')" :can_add="false" :count="1">
				<Item
					icon="lucide-sigma"
					:label="__('Sum of Net Total')"
					:value="__('company currency')"
					:removable="false"
				/>
			</Section>
			<Section :title="__('Order')" :can_add="false" :count="2">
				<Item
					icon="lucide-arrow-down-wide-narrow"
					:label="__('Order')"
					:value="__('Largest first')"
					:removable="false"
				/>
				<Dropdown v-if="idea === 'C'" :options="menu" align="start" match-trigger-width>
					<template #default>
						<Item
							icon="lucide-list-filter"
							:label="__('Show')"
							:value="words"
							:removable="false"
							data-row="show"
						/>
					</template>
				</Dropdown>
				<Item
					v-else
					icon="lucide-list-filter"
					:label="__('Show')"
					:value="words"
					:removable="false"
					:active="open?.what === 'show'"
					data-row="show"
					@open="(el) => open_show(el, 'show')"
				/>
			</Section>

			<template #chart_tab>
				<Section :title="__('Type')" :can_add="false" :count="1">
					<Item icon="lucide-chart-pie" :label="__('Donut')" readonly />
				</Section>
				<Section :title="__('Slices')" :can_add="false" :count="1">
					<Dropdown
						v-if="idea === 'C'"
						:options="menu"
						align="start"
						match-trigger-width
					>
						<template #default>
							<Item
								icon="lucide-chart-pie"
								:label="__('Slices')"
								:value="words"
								:removable="false"
								data-row="slices"
							/>
						</template>
					</Dropdown>
					<Item
						v-else
						icon="lucide-chart-pie"
						:label="__('Slices')"
						:value="words"
						:removable="false"
						:active="open?.what === 'slices'"
						data-row="slices"
						@open="(el) => open_show(el, 'slices')"
					/>
					<p class="text-sm text-ink-gray-5">
						{{ __("The same as the Order section's Show.") }}
					</p>
				</Section>
			</template>
		</Frame4>

		<PickerPopover
			v-if="open"
			:key="open.what"
			:anchor="open.anchor"
			:opener="open.opener"
			width="anchor"
			:root="open.root"
			:current="open.current"
			:full="open.full"
			@pick="picked"
			@close="open = null"
		>
			<template #editor="{ level, done }">
				<!-- A: a number not in the list -->
				<EditorStep
					v-if="level.editor === 'number'"
					:apply_label="__('Apply')"
					:why_not="why_not"
					@apply="
						done({ limit: Number(draft.limit), other: show.limit ? show.other : true })
					"
				>
					<label class="flex flex-col gap-1.5">
						<span class="text-xs text-ink-gray-5">{{ __("The first") }}</span>
						<TextInput
							v-model="draft.limit"
							size="sm"
							type="number"
							min="1"
							data-step-focus
							@update:model-value="draft.some = true"
						/>
					</label>
				</EditorStep>
				<!-- B: today's editor, with a head and its keys; All applies at a click -->
				<div v-else class="flex flex-col" data-show-editor>
					<div
						class="flex h-8 shrink-0 items-center border-b border-outline-gray-1 px-3"
						data-step-head
					>
						<span class="text-sm font-medium text-ink-gray-8">{{ level.title }}</span>
					</div>
					<EditorStep
						:apply_label="__('Apply')"
						:why_not="why_not"
						@apply="
							done(
								draft.some
									? { limit: Number(draft.limit), other: draft.other }
									: { limit: 0, other: draft.other }
							)
						"
					>
						<div class="flex items-center gap-1.5">
							<TabButtons
								fluid
								class="min-w-0 flex-1"
								:model-value="draft.some ? 'some' : 'all'"
								:options="SOME"
								:aria-label="level.title"
								data-step-focus
								@update:model-value="
									(v) =>
										v === 'all'
											? done({ limit: 0, other: draft.other })
											: (draft.some = true)
								"
							/>
							<TextInput
								v-if="draft.some"
								v-model="draft.limit"
								size="sm"
								type="number"
								min="1"
								class="w-20"
								:aria-label="__('How many')"
							/>
						</div>
						<Switch
							v-if="draft.some"
							v-model="draft.other"
							size="sm"
							:label="__('The rest as one row, Other')"
						/>
					</EditorStep>
					<div
						class="flex h-7 shrink-0 items-center gap-3 border-t border-outline-gray-1 px-3 text-xs text-ink-gray-5"
						data-step-keys
					>
						<span><kbd class="font-sans">Enter</kbd> {{ __("Apply") }}</span>
						<span><kbd class="font-sans">Esc</kbd> {{ __("Close") }}</span>
					</div>
				</div>
			</template>
		</PickerPopover>
	</div>
</template>
