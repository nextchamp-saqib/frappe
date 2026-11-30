<script setup>
// Choice 20 (ticket 138): a pivot, rows by columns, and its totals. The largest display gap in the
// real charts (coverage.md, "Table: pivot", 82 charts, none covered). A step grouped by Customer
// and by Month is the same result in every idea; the ideas differ in where the person says that
// Month goes across, and where the totals are switched on:
//   A  Group By says Down and Across; the totals are the Chart tab's Totals
//   B  Group By as it is; the Chart tab of a Table says what goes across, and its totals
//   C  the result's heads: a head's menu spreads its grouping across, and adds a total
// Every idea draws the same table: the island's one table (list_table.vue), a column per month, a
// total column and a total row, one total row per currency when there are two (grammar U1).
import { computed, reactive, ref } from "vue";
import { TabButtons } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import CurrencyRefusal from "../../builder_shell/currency_refusal.vue";
import Item from "../../builder_shell/item.vue";
import PickerPopover from "../../builder_shell/picker_popover.vue";
import Section from "../../builder_shell/section.vue";
import ListTable from "../../list_table.vue";
import { inr, usd } from "../sample.js";
import Frame4 from "./frame4.vue";
import { pivot } from "./pivot.js";

const props = defineProps({ idea: { type: String, required: true } });

const MONTHS = ["Jun", "Jul", "Aug", "Sep", "Oct", "Nov"];
// net total in lakh a month; the last is billed in dollars (thousands), with its company's ₹
const CUSTOMERS = [
	["Agra Builders", [3.1, 2.8, 3.6, 2.9, 3.4, 2.6]],
	["Konark Facility Services", [2.4, 2.9, 2.2, 3.1, 2.7, 3.0]],
	["Orchid Hospitality Group", [2.6, 2.1, 2.5, 2.4, 2.8, 2.2]],
	["Jaipur Timber Works", [1.9, 2.6, 2.4, 2.2, 2.5, 2.7]],
	["Sunrise Cables", [1.4, 1.6, 1.9, 1.3, 1.8, 1.5]],
	["Gulf Fasteners LLC", [1.2, 1.5, 1.1, 1.6, 1.4, 1.3]],
];
const USD_CUSTOMER = "Gulf Fasteners LLC";
const RATE = 83.2; // ₹ a dollar, as the invoices' conversion rate
function rows_of(mode) {
	return CUSTOMERS.flatMap(([customer, lakh]) =>
		MONTHS.map((month, k) => {
			const in_usd = customer === USD_CUSTOMER;
			const base = lakh[k] * 1e5;
			return mode === "invoice" && in_usd
				? { customer, month, net: Math.round(base / RATE), currency: "USD" }
				: { customer, month, net: base, currency: "INR" };
		})
	);
}

const CASES = [
	{ value: "company", label: __("In the company's currency") },
	{ value: "invoice", label: __("In the invoice's currency") },
];
const which = ref("company");
// the way taken over a refusal of two currencies, for the visit
const way = ref("");
function set_case(v) {
	which.value = v;
	way.value = "";
}
const VALUE = computed(() =>
	which.value === "company"
		? { label: __("Sum of Net Total"), hint: __("company currency") }
		: way.value === "per_company"
		? { label: __("Sum of Net Total"), hint: __("company currency") }
		: { label: __("Sum of Net Total"), hint: __("invoice currency") }
);
const REFUSED = {
	says: __(
		"Net Total is in the invoice's currency: 35 invoices of Gulf Fasteners LLC are in $, the rest in ₹."
	),
	currencies: ["INR", "USD"],
	ways: [
		{
			way: "per_company",
			label: __("In each company's currency"),
			leads_to: __("Every invoice in ₹, Kaveri Traders' currency"),
			changes: __("Sums Net Total (Company Currency) instead"),
		},
		{
			way: "per_currency",
			label: __("One number per currency"),
			leads_to: __("A row per customer and currency; a total row per currency"),
			changes: __("Adds Currency to the rows"),
		},
	],
};
const refused = computed(() => which.value === "invoice" && !way.value);
const two = computed(() => which.value === "invoice" && way.value === "per_currency");
const rows = computed(() =>
	rows_of(which.value === "invoice" && two.value ? "invoice" : "company")
);

// ---- the layout: what goes across, and the totals (the same state in every idea)
const layout = reactive({ across: "month", row_total: true, col_total: true });
const GROUPS = {
	customer: { label: __("Customer"), icon: "lucide-link" },
	month: { label: __("Posting Date"), value: __("Month"), icon: "lucide-calendar" },
};
const down = computed(() => (layout.across === "customer" ? "month" : "customer"));

const SIGN = (v) => (v === "USD" ? "$" : "₹");
const money = (v, cur) => (cur === "USD" ? usd(v) : inr(v));
const table = computed(() => {
	const r = rows.value;
	if (!layout.across) {
		// one row each: as the table draws two groupings today
		return {
			columns: [
				{ key: "customer", label: __("Customer"), width: "minmax(11rem,2fr)" },
				...(two.value
					? [{ key: "currency", label: __("Currency"), width: "4.5rem", format: SIGN }]
					: []),
				{ key: "month", label: __("Month of Posting Date"), width: "8rem" },
				{
					key: "net",
					label: VALUE.value.label,
					width: "8rem",
					align: "end",
					format: (v, row) => money(v, row.currency),
				},
			],
			rows: r.map((x, k) => ({ ...x, name: k })),
			foot: layout.col_total
				? {
						customer: __("Total"),
						net: [...new Set(r.map((x) => x.currency))].map((cur) =>
							money(
								r.filter((x) => x.currency === cur).reduce((t, x) => t + x.net, 0),
								cur
							)
						),
				  }
				: null,
		};
	}
	const p = pivot(r, {
		down: down.value,
		across: layout.across,
		value: "net",
		currency: "currency",
	});
	const head_of = (g) => GROUPS[g].label;
	const columns = [
		{ key: "label", label: head_of(down.value), width: "minmax(8rem,2fr)" },
		...(two.value
			? [{ key: "currency", label: __("Currency"), width: "4.5rem", format: SIGN }]
			: []),
		...p.columns.map((c) => ({
			key: "c:" + c,
			label: c,
			width: "minmax(4.5rem,1fr)",
			align: "end",
			format: (v, row) => (v == null ? "" : money(v, row.currency)),
		})),
		...(layout.row_total
			? [
					{
						key: "total",
						label: __("Total"),
						width: "minmax(5.5rem,1fr)",
						align: "end",
						format: (v, row) => money(v, row.currency),
					},
			  ]
			: []),
	];
	const out = p.rows.map((x) => ({
		name: x.key,
		label: x.label,
		currency: x.currency,
		...Object.fromEntries(p.columns.map((c) => ["c:" + c, x.cells[c] ?? null])),
		total: x.total,
	}));
	const foot = layout.col_total
		? {
				label:
					p.totals.length > 1
						? p.totals.map((t) => __("Total {0}", [SIGN(t.currency)]))
						: __("Total"),
				...Object.fromEntries(
					p.columns.map((c) => [
						"c:" + c,
						p.totals.map((t) =>
							t.cells[c] == null ? "–" : money(t.cells[c], t.currency)
						),
					])
				),
				...(layout.row_total
					? { total: p.totals.map((t) => money(t.total, t.currency)) }
					: {}),
		  }
		: null;
	return { columns, rows: out, foot };
});
const min_width = computed(() => (layout.across ? "42rem" : undefined));

// what the panel says the layout is, in each idea
const across_words = computed(() =>
	layout.across ? GROUPS[layout.across].value || GROUPS[layout.across].label : __("Nothing")
);
const totals_words = computed(
	() =>
		[
			layout.col_total && __("Total row"),
			layout.across && layout.row_total && __("Total column"),
		]
			.filter(Boolean)
			.join(", ") || __("None")
);

// ---- the pickers
const open = ref(null);
const tab = ref("Data");
function anchor_of(el) {
	return el.closest("section")?.querySelector("[data-section-head]") || el;
}
function open_list(el, what, root, current) {
	open.value = { anchor: anchor_of(el), opener: el, what, root, current };
}
// A: a group opens its field list, and ends with where it reads
function open_group(el, g) {
	open_list(
		el,
		"group:" + g,
		{
			title: GROUPS[g].label,
			hints: "always",
			placeholder: __("Group by…"),
			groups: [
				{
					label: __("Often used"),
					items: [
						{ key: "f:" + g, label: GROUPS[g].label, icon: GROUPS[g].icon },
						{
							key: "f:territory",
							label: __("Territory"),
							icon: "lucide-link",
							disabled: true,
							hint: __("not in this mockup"),
						},
					],
				},
				{
					label: __("Where it reads, in a table"),
					items: [
						{
							key: "down:" + g,
							label: __("Down, a row each"),
							icon: "lucide-rows-3",
						},
						{
							key: "across:" + g,
							label: __("Across, a column each"),
							icon: "lucide-columns-3",
						},
					],
				},
			],
		},
		[layout.across === g ? "across:" + g : "down:" + g]
	);
}
// B: what goes across, on the Chart tab
function open_across(el) {
	open_list(
		el,
		"across",
		{
			title: __("Across"),
			hints: "always",
			placeholder: __("Across…"),
			groups: [
				{
					label: __("A column for each"),
					items: [
						{
							key: "x:month",
							label: __("Month of Posting Date"),
							icon: "lucide-calendar",
						},
						{ key: "x:customer", label: __("Customer"), icon: "lucide-link" },
					],
				},
				{
					label: "",
					items: [
						{
							key: "x:",
							label: __("Nothing: a row for each customer and month"),
							icon: "lucide-rows-3",
						},
					],
				},
			],
		},
		["x:" + (layout.across || "")]
	);
}
const YES_NO = (yes, no, key) => ({
	title: "",
	hints: "always",
	placeholder: __("Search"),
	groups: [
		{
			label: "",
			items: [
				{ key: key + ":yes", label: yes, icon: "lucide-check" },
				{ key: key + ":no", label: no, icon: "lucide-x" },
			],
		},
	],
});
function open_total(el, key) {
	const words =
		key === "col_total"
			? [__("A total row: each column added down"), __("No total row")]
			: [__("A total column: each row added across"), __("No total column")];
	open_list(el, key, YES_NO(words[0], words[1], key), [key + (layout[key] ? ":yes" : ":no")]);
}
// B: one item for both totals
function open_totals(el) {
	open_list(
		el,
		"totals",
		{
			title: __("Totals"),
			hints: "always",
			placeholder: __("Totals…"),
			groups: [
				{
					label: "",
					items: [
						{
							key: "t:both",
							label: __("A total row and a total column"),
							icon: "lucide-sigma",
						},
						{ key: "t:row", label: __("A total row"), icon: "lucide-sigma" },
						{
							key: "t:col",
							label: __("A total column"),
							icon: "lucide-sigma",
							...(layout.across
								? {}
								: { disabled: true, hint: __("needs a grouping across") }),
						},
						{ key: "t:none", label: __("No totals"), icon: "lucide-x" },
					],
				},
			],
		},
		[
			"t:" +
				(layout.col_total && layout.row_total
					? "both"
					: layout.col_total
					? "row"
					: layout.row_total
					? "col"
					: "none"),
		]
	);
}
function picked({ item }) {
	const k = item?.key || "";
	if (k.startsWith("down:")) {
		if (layout.across === k.slice(5)) layout.across = "";
	} else if (k.startsWith("across:")) layout.across = k.slice(7);
	else if (k.startsWith("x:")) layout.across = k.slice(2);
	else if (k.startsWith("t:")) {
		const t = k.slice(2);
		layout.col_total = t === "both" || t === "row";
		layout.row_total = t === "both" || t === "col";
	} else if (k.endsWith(":yes") || k.endsWith(":no")) {
		layout[k.split(":")[0]] = k.endsWith(":yes");
	}
}

// C: the result's heads, each a menu (grammar S5's shortcut, built by ticket 130)
function head_menu(c) {
	if (props.idea !== "C") return null;
	const sort = [
		{
			label: __("Sort largest first"),
			icon: "lucide-arrow-down-wide-narrow",
			onClick: () => {},
		},
	];
	if (!layout.across) {
		if (c.key === "customer" || c.key === "month")
			return [
				{
					group: __("Lay it out"),
					options: [
						{
							label: __("Spread across, a column each"),
							icon: "lucide-columns-3",
							onClick: () => (layout.across = c.key),
						},
					],
				},
			];
		if (c.key === "net")
			return [
				{
					group: __("Totals"),
					options: [
						{
							label: layout.col_total
								? __("Remove the total row")
								: __("Add a total row"),
							icon: "lucide-sigma",
							onClick: () => (layout.col_total = !layout.col_total),
						},
					],
				},
			];
		return null;
	}
	if (c.key === "label")
		return [
			{
				group: __("Lay it out"),
				options: [
					{
						label: __("Spread {0} across instead", [
							GROUPS[down.value].value || GROUPS[down.value].label,
						]),
						icon: "lucide-arrow-left-right",
						onClick: () => (layout.across = down.value),
					},
					{
						label: __("Back to a row each"),
						icon: "lucide-rows-3",
						onClick: () => (layout.across = ""),
					},
				],
			},
		];
	if (c.key.startsWith("c:") || c.key === "total")
		return [
			{ group: __("Sort"), options: sort },
			{
				group: __("Totals"),
				options: [
					{
						label: layout.row_total
							? __("Remove the total column")
							: __("Add a total column"),
						icon: "lucide-sigma",
						onClick: () => (layout.row_total = !layout.row_total),
					},
					{
						label: layout.col_total
							? __("Remove the total row")
							: __("Add a total row"),
						icon: "lucide-sigma",
						onClick: () => (layout.col_total = !layout.col_total),
					},
				],
			},
		];
	return null;
}
</script>

<template>
	<div class="flex flex-col gap-2">
		<TabButtons
			:model-value="which"
			class="self-start"
			:options="CASES"
			data-case
			@update:model-value="set_case"
		/>
		<Frame4 v-model:tab="tab" :height="600">
			<template #result>
				<div class="flex h-full min-h-0 flex-col gap-2 p-3">
					<div class="flex min-w-0 flex-col">
						<span class="text-base font-medium text-ink-gray-8">{{
							__("Net Sales by Customer by Month")
						}}</span>
						<span class="text-p-xs text-ink-gray-5">{{ __("Last 6 months") }}</span>
					</div>
					<CurrencyRefusal
						v-if="refused"
						:refused="REFUSED"
						@take="(w) => (way = w.way)"
					/>
					<template v-else>
						<CurrencyRefusal
							v-if="which === 'invoice'"
							:refused="REFUSED"
							:taken="way"
							@back="way = ''"
						/>
						<ListTable
							class="min-h-0 flex-1"
							:columns="table.columns"
							:rows="table.rows"
							:foot_row="table.foot"
							:head_menu="idea === 'C' ? head_menu : null"
							scroll
							:min_width="min_width"
							data-pivot
						/>
						<p v-if="idea === 'C'" class="text-sm text-ink-gray-5">
							{{
								layout.across
									? __("Each head is a menu: lay it out, sort, totals.")
									: __("Each head is a menu: a grouping's spreads it across.")
							}}
						</p>
					</template>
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
			<Section :title="__('Filters')" :can_add="false" :count="1">
				<Item
					icon="lucide-calendar"
					:label="__('Posting Date')"
					:value="__('Last 6 months')"
					:removable="false"
				/>
			</Section>
			<!-- A: Group By says what reads down and what reads across -->
			<Section v-if="idea === 'A'" :title="__('Group By')" :can_add="false" :count="2">
				<span class="text-xs text-ink-gray-5" data-group-part="down">{{
					__("Down")
				}}</span>
				<Item
					v-for="g in ['customer', 'month'].filter((x) => x !== layout.across)"
					:key="g"
					:icon="GROUPS[g].icon"
					:label="GROUPS[g].label"
					:value="GROUPS[g].value || ''"
					:removable="false"
					:active="open?.what === 'group:' + g"
					:data-row="'group-' + g"
					@open="(el) => open_group(el, g)"
				/>
				<Item
					v-if="two"
					icon="lucide-coins"
					:label="__('Currency')"
					:value="__('one number per currency')"
					:removable="false"
				/>
				<span class="mt-1 text-xs text-ink-gray-5" data-group-part="across">{{
					__("Across")
				}}</span>
				<Item
					v-if="layout.across"
					:icon="GROUPS[layout.across].icon"
					:label="GROUPS[layout.across].label"
					:value="GROUPS[layout.across].value || ''"
					:removable="false"
					:active="open?.what === 'group:' + layout.across"
					:data-row="'group-' + layout.across"
					@open="(el) => open_group(el, layout.across)"
				/>
				<p v-else class="text-sm text-ink-gray-5">
					{{ __("Nothing: a row for each. Open a grouping to read it across.") }}
				</p>
			</Section>
			<Section v-else :title="__('Group By')" :can_add="false" :count="2">
				<Item icon="lucide-link" :label="__('Customer')" :removable="false" />
				<Item
					icon="lucide-calendar"
					:label="__('Posting Date')"
					:value="__('Month')"
					:removable="false"
				/>
				<Item
					v-if="two"
					icon="lucide-coins"
					:label="__('Currency')"
					:value="__('one number per currency')"
					:removable="false"
				/>
			</Section>
			<Section :title="__('Values')" :can_add="false" :count="1">
				<Item
					icon="lucide-sigma"
					:label="VALUE.label"
					:value="VALUE.hint"
					:removable="false"
				/>
			</Section>

			<template #chart_tab>
				<Section :title="__('Type')" :can_add="false" :count="1">
					<Item icon="lucide-table" :label="__('Table')" readonly />
				</Section>
				<!-- B: a table of two groupings says what goes across -->
				<Section v-if="idea === 'B'" :title="__('Layout')" :can_add="false" :count="2">
					<Item
						icon="lucide-columns-3"
						:label="__('Across')"
						:value="across_words"
						:removable="false"
						:active="open?.what === 'across'"
						data-row="across"
						@open="open_across"
					/>
					<Item
						icon="lucide-sigma"
						:label="__('Totals')"
						:value="totals_words"
						:removable="false"
						:active="open?.what === 'totals'"
						data-row="totals"
						@open="open_totals"
					/>
				</Section>
				<Section v-else :title="__('Totals')" :can_add="false" :count="2">
					<Item
						icon="lucide-sigma"
						:label="__('Total row')"
						:value="layout.col_total ? __('Shown') : __('Not shown')"
						:removable="false"
						:active="open?.what === 'col_total'"
						data-row="col_total"
						@open="(el) => open_total(el, 'col_total')"
					/>
					<Item
						v-if="layout.across"
						icon="lucide-sigma"
						:label="__('Total column')"
						:value="layout.row_total ? __('Shown') : __('Not shown')"
						:removable="false"
						:active="open?.what === 'row_total'"
						data-row="row_total"
						@open="(el) => open_total(el, 'row_total')"
					/>
				</Section>
				<Section v-if="idea === 'C'" :title="__('Layout')" :can_add="false" :count="1">
					<Item
						icon="lucide-columns-3"
						:label="__('Across')"
						:value="across_words"
						readonly
					/>
					<p class="text-sm text-ink-gray-5">
						{{ __("Changed from the result's heads.") }}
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
			@pick="picked"
			@close="open = null"
		/>
	</div>
</template>
