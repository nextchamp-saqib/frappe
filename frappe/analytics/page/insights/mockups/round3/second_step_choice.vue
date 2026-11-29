<script setup>
// Choice 18 (ticket 100): the way to a second step. Saqib on choice 7: "A is fine but 'then of
// N customers' would need extra query, a split is fine, but i don't like the '+ group again'
// because it would be a rarely done action shown always". So the divider names the step by what
// it works on, without a count, and nothing for a second step is shown until it is asked for.
// UR30 on fixed sample data: invoices by customer and month this year; then only the months
// over ₹ 10 L; then those counted per customer.
//   A  in the pickers a person already opens: Filters' + ends with the result's values, Group
//      By's + with "Group the result again"
//   B  a ⋯ menu on the Values heading: "Filter the result", "Group the result again"
//   C  on the result's column heads: each head is a menu that sorts, filters by it, or groups
//      the rows again
import { computed, ref } from "vue";
import { Button } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import Item from "../../builder_shell/item.vue";
import PickerPopover from "../../builder_shell/picker_popover.vue";
import ResultList from "../../builder_shell/result_list.vue";
import Section from "../../builder_shell/section.vue";
import { filter_summary } from "../../builder_shell/item_summary.js";
import { inr } from "../sample.js";
import ShellFrame from "./shell_frame.vue";

const props = defineProps({ idea: { type: String, required: true } });

// six customers, April to November: their net sales a month, in lakh
const CUSTOMERS = [
	"Agra Builders",
	"Konark Facility Services",
	"Orchid Hospitality Group",
	"Jaipur Timber Works",
	"Sunrise Cables",
	"Metro Build Supplies",
];
const MONTHS = [
	"Apr 2026",
	"May 2026",
	"Jun 2026",
	"Jul 2026",
	"Aug 2026",
	"Sep 2026",
	"Oct 2026",
	"Nov 2026",
];
const ROWS = CUSTOMERS.flatMap((customer, i) =>
	MONTHS.map((month, j) => ({
		name: `${i}-${j}`,
		customer,
		month,
		net: Math.round((((i * 7 + j * 5) % 13) * 1.15 + 3.2 + (5 - i) * 0.9) * 1e5),
	}))
);
const COLS = {
	customer: { key: "customer", label: __("Customer"), type: "text" },
	month: { key: "month", label: __("Month"), type: "text" },
	net: { key: "net", label: __("Sum of Net Total"), type: "currency", currency: "INR" },
	count: { key: "count", label: __("Count"), type: "count" },
};

// the second step: null until it is asked for
const after = ref(null); // { filter: {op, value} | null, group: key | null }
const sort = ref(null); // { by, order }, written by a head (C)

const first = computed(() => {
	const rows = [...ROWS];
	if (sort.value) {
		const { by, order } = sort.value;
		rows.sort(
			(a, b) =>
				(typeof a[by] === "number" ? a[by] - b[by] : String(a[by]).localeCompare(b[by])) *
				(order === "desc" ? -1 : 1)
		);
	}
	return rows;
});
const passes = (r) => {
	const f = after.value?.filter;
	if (!f) return true;
	const v = r.net;
	return {
		">": v > f.value,
		">=": v >= f.value,
		"<": v < f.value,
		"<=": v <= f.value,
		"=": v === f.value,
		"!=": v !== f.value,
		between: v >= f.value && v <= f.to,
	}[f.op];
};
const result = computed(() => {
	const rows = first.value.filter(passes);
	const g = after.value?.group;
	if (!g) return { columns: [COLS.customer, COLS.month, COLS.net], rows };
	const by = new Map();
	for (const r of rows) by.set(r[g], (by.get(r[g]) || 0) + 1);
	return {
		columns: [COLS[g], { ...COLS.count, label: count_label.value }],
		rows: [...by.entries()]
			.map(([k, n]) => ({ name: k, [g]: k, count: n }))
			.sort((a, b) => b.count - a.count),
	};
});
// what the count counts: the rows of the result left in each group
const count_label = computed(() =>
	after.value?.group === "month" ? __("Count of customers") : __("Count of months")
);
const filter_words = computed(() =>
	after.value?.filter
		? filter_summary(after.value.filter, { kind: "number", fmt: (v) => inr(v, false), __ })
		: ""
);

// ---- the levels a second step is reached by
const result_value = () => ({
	key: "net",
	label: __("Sum of Net Total"),
	icon: "lucide-sigma",
	hint: __("of the result"),
	next: () => ({
		kind: "condition",
		title: __("Sum of Net Total"),
		field: { label: __("Sum of Net Total"), fieldtype: "Currency" },
	}),
});
const regroup = (label = __("Group the result again…")) => ({
	key: "regroup",
	label,
	icon: "lucide-corner-down-right",
	next: () => ({
		title: __("Group the result by…"),
		placeholder: __("Group the result by…"),
		groups: [
			{
				label: __("The result's columns"),
				items: [COLS.customer, COLS.month].map((c) => ({
					key: c.key,
					label: c.label,
					icon: "lucide-columns-3",
				})),
			},
		],
	}),
});
const NOT_DRAWN = __("this mockup draws the second step only");
const own_fields = (kinds) => ({
	label: __("Fields of Sales Invoice: not drawn in this mockup"),
	items: [
		{ key: "status", label: __("Status"), icon: "lucide-list" },
		{ key: "customer", label: __("Customer"), icon: "lucide-link" },
		{ key: "territory", label: __("Territory"), icon: "lucide-link" },
		...(kinds === "group"
			? [{ key: "posting_date", label: __("Posting Date"), icon: "lucide-calendar" }]
			: []),
	].map((i) => ({ ...i, disabled: true, hint: NOT_DRAWN })),
});
function root_for(where) {
	// only A ends the first step's pickers with the way to a second step
	const a = props.idea === "A";
	if (where === "filters1")
		return {
			title: __("Filters"),
			placeholder: __("Filter by…"),
			groups: [
				own_fields("filter"),
				...(a ? [{ label: __("The result's values"), items: [result_value()] }] : []),
			],
		};
	if (where === "group1")
		return {
			title: __("Group By"),
			placeholder: __("Group by…"),
			groups: [
				own_fields("group"),
				...(a ? [{ label: __("The result"), items: [regroup()] }] : []),
			],
		};
	if (where === "more")
		return {
			title: __("Work on the result"),
			placeholder: __("Work on the result…"),
			groups: [
				{
					label: __("Work on the result"),
					items: [
						{
							...result_value(),
							key: "filter_more",
							label: __("Filter the result…"),
							icon: "lucide-filter",
							hint: "",
							next: () => ({
								title: __("Filter the result by…"),
								placeholder: __("Filter the result by…"),
								groups: [
									{ label: __("The result's values"), items: [result_value()] },
								],
							}),
						},
						regroup(),
					],
				},
			],
		};
	if (where === "head:net")
		return {
			title: __("Sum of Net Total"),
			placeholder: __("Sum of Net Total…"),
			groups: [
				{
					label: __("Sort"),
					items: [
						{
							key: "sort:net:desc",
							label: __("Largest first"),
							icon: "lucide-arrow-down-wide-narrow",
						},
						{
							key: "sort:net:asc",
							label: __("Smallest first"),
							icon: "lucide-arrow-up-narrow-wide",
						},
					],
				},
				{
					label: __("Work on the result"),
					items: [
						{
							...result_value(),
							label: __("Filter by this value…"),
							icon: "lucide-filter",
							hint: "",
						},
						regroup(__("Group these rows again…")),
					],
				},
			],
		};
	if (where === "head:customer" || where === "head:month")
		return {
			title: COLS[where.slice(5)].label,
			placeholder: __("{0}…", [COLS[where.slice(5)].label]),
			groups: [
				{
					label: __("Sort"),
					items: [
						{
							key: `sort:${where.slice(5)}:asc`,
							label: __("A to Z"),
							icon: "lucide-arrow-down-a-z",
						},
						{
							key: `sort:${where.slice(5)}:desc`,
							label: __("Z to A"),
							icon: "lucide-arrow-down-z-a",
						},
					],
				},
				{
					label: __("Work on the result"),
					items: [regroup(__("Group these rows again…"))],
				},
			],
		};
	// a section of the second step adds to it
	if (where === "filters2")
		return {
			title: __("Filter the result by…"),
			placeholder: __("Filter the result by…"),
			groups: [{ label: __("The result's values"), items: [result_value()] }],
		};
	if (where === "group2") return regroup().next();
	return null;
}
const open = ref(null); // { anchor, opener, where, current, depth, value }
function open_at(el, where, extra = {}) {
	const anchor = where.startsWith("head")
		? el
		: el.closest("section")?.querySelector("[data-section-head]") || el;
	open.value = { anchor, opener: el, where, current: [], depth: 0, ...extra };
}
function picked({ item, value, path }) {
	const keys = path.map((p) => p.key);
	if (item?.key?.startsWith("sort:")) {
		const [, by, order] = item.key.split(":");
		sort.value = { by, order };
		return;
	}
	const next = { filter: after.value?.filter || null, group: after.value?.group || null };
	if (value !== undefined && keys.includes("net")) next.filter = value;
	else if (
		(keys.includes("regroup") || open.value?.where === "group2") &&
		item?.key &&
		item.key !== "regroup"
	)
		next.group = item.key;
	else return;
	after.value = next;
}
function edit_filter(el) {
	open_at(el, "filters2", { current: ["net"], depth: 1, value: after.value.filter });
}
function edit_group(el) {
	open_at(el, "group2", { current: [after.value.group] });
}
// the last part of the second step taken off takes the step with it
function drop(part) {
	const next = { ...after.value, [part]: null };
	after.value = next.filter || next.group ? next : null;
}
const line = __("Then, of the result by Customer, Month");
</script>

<template>
	<ShellFrame :height="640">
		<template #result>
			<div
				v-if="idea === 'C'"
				class="flex h-9 shrink-0 items-center gap-1 border-b border-outline-gray-1 px-2"
				data-heads
			>
				<Button
					v-for="c in result.columns"
					:key="c.key"
					size="sm"
					variant="ghost"
					:icon-right="after?.group ? undefined : 'lucide-chevron-down'"
					:label="c.label"
					:class="c.type === 'text' ? 'flex-1 !justify-start' : ''"
					:disabled="!!after?.group"
					:tooltip="
						after?.group
							? __('A chart has at most two steps.')
							: __('Sort, filter or group by {0}', [c.label])
					"
					:data-head="c.key"
					@click="(e) => open_at(e.currentTarget, 'head:' + c.key)"
				/>
			</div>
			<ResultList
				class="min-h-0 flex-1"
				:class="idea === 'C' ? 'analytics-heads-above' : ''"
				:columns="result.columns"
				:rows="result.rows"
				:state="result.rows.length ? 'rows' : 'empty'"
				:message="__('No month of a customer is {0}', [filter_words.text || ''])"
				locale="en-IN"
			/>
		</template>

		<Section :title="__('Source')" :can_add="false" :count="1">
			<Item
				icon="lucide-file-text"
				:label="__('Sales Invoice')"
				:value="__('1,688 rows')"
				:removable="false"
			/>
		</Section>
		<Section
			:title="__('Filters')"
			:count="1"
			:adding="open?.where === 'filters1'"
			@add="(e) => open_at(e.opener, 'filters1')"
		>
			<Item
				icon="lucide-calendar"
				:label="__('Posting Date')"
				:value="__('This year')"
				:removable="false"
			/>
		</Section>
		<Section
			:title="__('Group By')"
			:count="2"
			:adding="open?.where === 'group1'"
			@add="(e) => open_at(e.opener, 'group1')"
		>
			<Item icon="lucide-link" :label="__('Customer')" :removable="false" />
			<Item
				icon="lucide-calendar"
				:label="__('Posting Date')"
				:value="__('Month')"
				:removable="false"
			/>
		</Section>
		<Section :title="__('Values')" :count="1" :divider="!after" :can_add="false">
			<template v-if="idea === 'B'" #actions>
				<Button
					variant="ghost"
					size="sm"
					icon="lucide-ellipsis"
					:aria-label="__('Work on the result')"
					:tooltip="__('Work on the result: filter it, group it again')"
					:class="open?.where === 'more' ? '!bg-surface-gray-3' : ''"
					data-more
					@click="(e) => open_at(e.currentTarget, 'more')"
				/>
			</template>
			<Item
				icon="lucide-sigma"
				:label="__('Sum of Net Total')"
				:value="__('company currency')"
				:removable="false"
			/>
		</Section>

		<!-- the second step, once asked for: the divider names what it works on, no count -->
		<template v-if="after">
			<div class="flex items-center gap-2 pb-1 pt-4" data-then>
				<span class="flex-1 border-t border-outline-gray-3" />
				<span class="text-sm font-medium text-ink-gray-7">{{ line }}</span>
				<span class="flex-1 border-t border-outline-gray-3" />
			</div>
			<Section
				:title="__('Filters')"
				:count="after.filter ? 1 : 0"
				:empty="__('Every row of the result')"
				:adding="open?.where === 'filters2' && !open.depth"
				@add="(e) => open_at(e.opener, 'filters2')"
			>
				<Item
					v-if="after.filter"
					icon="lucide-sigma"
					:label="__('Sum of Net Total')"
					:value="filter_words"
					:active="open?.where === 'filters2' && !!open.depth"
					@open="edit_filter"
					@remove="drop('filter')"
				/>
			</Section>
			<Section
				:title="__('Group By')"
				:count="after.group ? 1 : 0"
				:empty="__('Not grouped again: the result\'s rows as they are')"
				:adding="open?.where === 'group2' && !open.current.length"
				@add="(e) => open_at(e.opener, 'group2')"
			>
				<Item
					v-if="after.group"
					icon="lucide-columns-3"
					:label="COLS[after.group].label"
					:active="open?.where === 'group2' && !!open.current.length"
					@open="edit_group"
					@remove="drop('group')"
				/>
			</Section>
			<Section
				:title="__('Values')"
				:can_add="false"
				:count="after.group ? 1 : 0"
				:empty="__('The result\'s own values')"
			>
				<Item
					v-if="after.group"
					icon="lucide-sigma"
					:label="count_label"
					:removable="false"
				/>
			</Section>
		</template>

		<template #chart_tab>
			<p class="py-3 text-sm text-ink-gray-5">{{ __("The chart's own settings.") }}</p>
		</template>
	</ShellFrame>
	<PickerPopover
		v-if="open"
		:key="open.where + open.depth"
		:anchor="open.anchor"
		:opener="open.opener"
		:width="open.where.startsWith('head') || open.where === 'more' ? 272 : 'anchor'"
		:root="root_for(open.where)"
		:current="open.current"
		:open_depth="open.depth"
		:value="open.value"
		@pick="picked"
		@close="open = null"
	/>
</template>

<style>
/* C: the menu heads above stand for the list's own header row, so it is not drawn twice */
.analytics-heads-above [data-slot="list-header"] {
	display: none;
}
</style>
