<script setup>
// Choice 19 (ticket 138): where a number says its currency. Ticket 136 gave the spec a `currency`
// on a value, on an arithmetic new column and on a Metric, in one of three forms:
//   a path of Links to a Currency   "warehouse.company.default_currency"
//   a currency code                 "INR"
//   an amount of the same row       "grand_total": the number is in that amount's currency
// No screen sets it. Three cases on fixed sample data: Bin's Stock Value summed by Warehouse (a
// Float; two of the warehouses are of Kaveri Traders Inc., in $), a new column Actual Qty ×
// Valuation Rate on Bin, and a Metric of a custom Float on Sales Invoice (Freight Charges). The
// ideas differ in where the person says it:
//   A  'Its currency…' in the value's list, shown only where the field does not say it
//   B  'Show as…' on every value: Number, Percent, Amount in…
//   C  the result says the number may be money, and offers the paths it found
// Once said, the result is what grammar U1 says: a row each in its own currency, a total per
// currency, a sum over two refused with its ways (currency_refusal.vue).
import { computed, reactive, ref } from "vue";
import { Button, TabButtons, TextInput } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import CurrencyRefusal from "../../builder_shell/currency_refusal.vue";
import EditorStep from "../../builder_shell/editor_step.vue";
import Item from "../../builder_shell/item.vue";
import NumberCard from "../../builder_shell/number_card.vue";
import PickerPopover from "../../builder_shell/picker_popover.vue";
import Section from "../../builder_shell/section.vue";
import ListTable from "../../list_table.vue";
import Frame4 from "./frame4.vue";

const props = defineProps({ idea: { type: String, required: true } });

const CASES = [
	{ value: "value", label: __("A value: Stock Value by Warehouse") },
	{ value: "column", label: __("A new column: Qty × Rate") },
	{ value: "metric", label: __("A Metric: Freight Charges") },
];
const which = ref("value");

// the warehouses of the sample: Kaveri Traders keeps its books in ₹, Kaveri Traders Inc. in $
const WAREHOUSES = [
	{
		warehouse: "Stores - KT",
		company: "Kaveri Traders",
		cur: "INR",
		value: 4210500,
		qty: 1240,
		rate: 3395.56,
	},
	{
		warehouse: "Finished Goods - KT",
		company: "Kaveri Traders",
		cur: "INR",
		value: 3188200,
		qty: 610,
		rate: 5226.56,
	},
	{
		warehouse: "Work In Progress - KT",
		company: "Kaveri Traders",
		cur: "INR",
		value: 845900,
		qty: 95,
		rate: 8904.21,
	},
	{
		warehouse: "Newark Store - KTI",
		company: "Kaveri Traders Inc.",
		cur: "USD",
		value: 48250,
		qty: 386,
		rate: 125,
	},
	{
		warehouse: "Newark Transit - KTI",
		company: "Kaveri Traders Inc.",
		cur: "USD",
		value: 12900,
		qty: 86,
		rate: 150,
	},
];
// Freight Charges this year, by the invoice's currency and by its company's
const FREIGHT = { INR: 482310, USD: 3120 };

// what each case has said: { form: "path" | "code" | "amount" | "number", key, words }
const said = reactive({ value: null, column: null, metric: null });
const now = computed(() => said[which.value]);

// ---- the three forms, as a step of the picker, in each case's own words
const FORMS = {
	value: {
		paths: [
			{
				key: "warehouse.company.default_currency",
				label: __("Each warehouse's company's currency"),
				hint: __("Warehouse › Company"),
				words: __("each warehouse's company"),
			},
		],
		amounts: [],
		no_amount: __("Bin has no amount that says its currency"),
	},
	column: {
		paths: [
			{
				key: "warehouse.company.default_currency",
				label: __("Each warehouse's company's currency"),
				hint: __("Warehouse › Company"),
				words: __("each warehouse's company"),
			},
		],
		amounts: [],
		no_amount: __("Bin has no amount that says its currency"),
	},
	metric: {
		paths: [
			{
				key: "currency",
				label: __("The invoice's currency"),
				hint: __("Currency"),
				words: __("the invoice's currency"),
			},
		],
		amounts: [
			{
				key: "grand_total",
				label: __("As Grand Total"),
				hint: __("invoice currency"),
				words: __("as Grand Total"),
			},
		],
	},
};
const CODES = [
	{ key: "INR", label: __("Indian Rupee"), hint: "₹ INR" },
	{ key: "USD", label: __("US Dollar"), hint: "$ USD" },
	{ key: "AED", label: __("UAE Dirham"), hint: "AED" },
];
function forms_level(c = which.value) {
	const f = FORMS[c];
	return {
		title: __("Its currency"),
		hints: "always",
		placeholder: __("Its currency…"),
		groups: [
			{
				label: __("Each row in its own record's currency"),
				items: f.paths.map((p) => ({
					key: "path:" + p.key,
					label: p.label,
					hint: p.hint,
					icon: "lucide-link",
				})),
			},
			{
				label: __("The currency of an amount of the row"),
				items: f.amounts.length
					? f.amounts.map((a) => ({
							key: "amount:" + a.key,
							label: a.label,
							hint: a.hint,
							icon: "lucide-coins",
					  }))
					: [
							{
								key: "amount:none",
								label: f.no_amount,
								disabled: true,
								icon: "lucide-coins",
							},
					  ],
			},
			{
				label: __("One currency for every row"),
				items: CODES.map((x) => ({
					key: "code:" + x.key,
					label: x.label,
					icon: "lucide-banknote",
					// the rows' own currency field says two currencies: a code would relabel them
					...(c === "metric"
						? { disabled: true, hint: __("these invoices are in ₹ and $") }
						: { hint: x.hint }),
				})),
			},
		],
	};
}
function words_of(key, c = which.value) {
	const [form, k] = [key.slice(0, key.indexOf(":")), key.slice(key.indexOf(":") + 1)];
	if (form === "code")
		return {
			form,
			key: k,
			words: __("{0}, every row", [CODES.find((x) => x.key === k)?.hint.split(" ")[0]]),
		};
	if (form === "number") return { form, key: "", words: __("a plain number") };
	const list = form === "path" ? FORMS[c].paths : FORMS[c].amounts;
	return { form, key: k, words: list.find((x) => x.key === k)?.words || k };
}
function say(key, c = which.value) {
	said[c] = key ? words_of(key, c) : null;
	way.value = "";
}
const current_key = computed(() => (now.value ? `${now.value.form}:${now.value.key}` : ""));

// ---- the result of each case, as the said currency makes it
const SIGN = { INR: "₹", USD: "$", AED: "AED" };
const plain = (v) => v.toLocaleString("en-IN", { maximumFractionDigits: 2 });
function money(v, cur) {
	if (!cur) return plain(v);
	// an amount as the site writes it: its sign, the site's grouping, two decimals
	return `${SIGN[cur]} ${v.toLocaleString("en-IN", {
		minimumFractionDigits: 2,
		maximumFractionDigits: 2,
	})}`;
}
// the currency each warehouse row is in, by what was said
function cur_of(row, s) {
	if (!s || s.form === "number") return null;
	if (s.form === "code") return s.key;
	return row.cur;
}
const table = computed(() => {
	const s = now.value;
	const column = which.value === "column";
	const rows = WAREHOUSES.map((w) => ({
		name: w.warehouse,
		...w,
		amount: column ? w.qty * w.rate : w.value,
		shown_cur: cur_of(w, s),
	}));
	const curs = [...new Set(rows.map((r) => r.shown_cur))];
	const total = (cur) =>
		rows.filter((r) => r.shown_cur === cur).reduce((t, r) => t + r.amount, 0);
	return {
		columns: [
			{ key: "warehouse", label: __("Warehouse"), width: "minmax(10rem,2fr)" },
			...(column
				? [
						{
							key: "qty",
							label: __("Actual Qty"),
							width: "6rem",
							align: "end",
							phone: false,
							format: plain,
						},
						{
							key: "rate",
							label: __("Valuation Rate"),
							width: "7rem",
							align: "end",
							phone: false,
							format: plain,
						},
				  ]
				: []),
			{
				key: "amount",
				label: column ? __("Qty × Rate") : __("Sum of Stock Value"),
				width: "minmax(8rem,1fr)",
				align: "end",
				format: (v, r) => money(v, r.shown_cur),
			},
		],
		rows,
		foot: column
			? null
			: { warehouse: __("Total"), amount: curs.map((c) => money(total(c), c)) },
	};
});
// C: the line over a result whose number may be money, until the person says
const asks = computed(() => props.idea === "C" && !now.value);
const ASK = computed(() => ({
	says:
		which.value === "metric"
			? __(
					"Freight Charges may be money: these invoices are in ₹ and $, and their companies' books in ₹."
			  )
			: __("{0} may be money: these warehouses are of 2 companies, in ₹ and $.", [
					which.value === "column" ? __("Qty × Rate") : __("Stock Value"),
			  ]),
	currencies: ["INR", "USD"],
	ways: [
		...FORMS[which.value].paths.map((p) => ({
			way: "path:" + p.key,
			label: p.label,
			leads_to:
				which.value === "metric"
					? __("Refused as one sum of ₹ and $, with its way")
					: __("Each row in ₹ or $; a total per currency"),
			changes: __("Says the currency of {0}", [
				which.value === "metric" ? __("Freight Charges") : __("Stock Value"),
			]),
		})),
		{
			way: "number:",
			label: __("It is a plain number"),
			leads_to: __("Shown as it is, and not asked again"),
			changes: __("Says it is not money"),
		},
	],
}));

// the Metric's figure: a sum over two currencies is refused, with its one way (U1)
const way = ref("");
const metric = computed(() => {
	const s = said.metric;
	if (!s || s.form === "number") return { figures: [{ value: FREIGHT.INR + FREIGHT.USD }] };
	if (s.form === "code")
		return { figures: [{ value: FREIGHT.INR + FREIGHT.USD, currency: s.key }] };
	if (way.value === "per_currency")
		return {
			figures: [
				{ value: FREIGHT.INR, currency: "INR" },
				{ value: FREIGHT.USD, currency: "USD" },
			],
		};
	return {
		refused: {
			says: __(
				"Freight Charges is in the invoice's currency: 12 invoices are in $, the rest in ₹."
			),
			currencies: ["INR", "USD"],
			ways: [
				{
					way: "per_currency",
					label: __("One number per currency"),
					leads_to: __("A figure in ₹ and one in $"),
					changes: __("Groups by the invoice's currency"),
				},
			],
		},
	};
});

// ---- the pickers
const open = ref(null);
const tab = ref("Data");
const FIELD = {
	value: { label: __("Stock Value"), says: "" },
	metric: { label: __("Freight Charges"), says: "" },
};
// the value's list (A1b): what can be done to it first
function value_level() {
	const nim = { disabled: true, hint: __("not in this mockup") };
	const items = [
		{ key: "rename", label: __("Rename…"), icon: "lucide-pencil", ...nim },
		{ key: "where", label: __("Only where…"), icon: "lucide-filter", ...nim },
	];
	if (props.idea === "A")
		items.push({
			key: "currency",
			label: __("Its currency…"),
			icon: "lucide-coins",
			hint: now.value ? now.value.words : __("not said"),
			next: () => forms_level(),
		});
	if (props.idea === "B")
		items.push({
			key: "show_as",
			label: __("Show as…"),
			icon: "lucide-hash",
			hint: now.value && now.value.form !== "number" ? __("an amount") : __("a number"),
			next: () => show_as_level(),
		});
	items.push(
		{ key: "metric", label: __("Save as Metric"), icon: "lucide-bookmark", ...nim },
		{ key: "dup", label: __("Duplicate"), icon: "lucide-copy", ...nim }
	);
	return {
		title: FIELD[which.value].label,
		hints: "always",
		placeholder: __("Search"),
		top_first: true,
		groups: [{ label: __("This value"), items }],
	};
}
function show_as_level() {
	return {
		title: __("Show as"),
		hints: "always",
		placeholder: __("Show as…"),
		groups: [
			{
				label: "",
				items: [
					{ key: "number:", label: __("A number"), icon: "lucide-hash" },
					{
						key: "percent",
						label: __("A percent"),
						icon: "lucide-percent",
						disabled: true,
						hint: __("not in this mockup"),
					},
					{
						key: "amount",
						label: __("An amount in…"),
						icon: "lucide-coins",
						next: () => forms_level(),
					},
				],
			},
		],
	};
}
function anchor_of(el) {
	return el.closest("section")?.querySelector("[data-section-head]") || el;
}
function open_value(el) {
	open.value = {
		anchor: anchor_of(el),
		opener: el,
		what: "value",
		root: value_level(),
		current: [],
	};
}
// the new column's editor (ticket 131's, with its currency in each idea's way)
const draft = ref(null);
function open_column(el) {
	draft.value = {
		name: __("Qty × Rate"),
		unit: now.value && now.value.form !== "number" ? "amount" : "number",
		said: now.value,
	};
	open.value = {
		anchor: anchor_of(el),
		opener: el,
		what: "column",
		root: { kind: "editor", title: __("Qty × Rate"), editor: "column" },
		current: [],
	};
}
async function ask_currency(pick_field) {
	const row = await pick_field(
		props.idea === "B" ? show_as_level() : forms_level("column"),
		draft.value.said ? `${draft.value.said.form}:${draft.value.said.key}` : null
	);
	if (!row) return;
	const key = row.path?.length ? row.path[row.path.length - 1].key : row.key;
	if (key === "number:") Object.assign(draft.value, { unit: "number", said: null });
	else Object.assign(draft.value, { unit: "amount", said: words_of(key, "column") });
}
function picked({ item, path, value }) {
	if (value?.column) {
		said.column = value.said;
		return;
	}
	const k = item?.key || "";
	if (/^(path|code|amount|number):/.test(k)) say(k === "number:" ? "number:" : k);
	else if (path?.length) {
		const last = path[path.length - 1]?.key || "";
		if (/^(path|code|amount|number):/.test(last)) say(last);
	}
}
const UNITS = [
	{ label: __("Number"), value: "number" },
	{ label: __("Amount"), value: "amount" },
];
const value_words = computed(() => {
	const s = now.value;
	if (which.value === "metric") return s ? __("Sum · {0}", [s.words]) : __("Sum");
	return s ? s.words : "";
});
</script>

<template>
	<div class="flex flex-col gap-2">
		<TabButtons
			v-model="which"
			class="self-start"
			:options="CASES"
			data-case
			@update:model-value="way = ''"
		/>
		<Frame4 v-model:tab="tab" :height="520">
			<template #result>
				<div class="flex h-full min-h-0 flex-col gap-2 p-3">
					<div class="flex min-w-0 flex-col">
						<span class="text-base font-medium text-ink-gray-8">{{
							which === "metric"
								? __("Freight Charges")
								: which === "column"
								? __("Bins with Qty × Rate")
								: __("Stock Value by Warehouse")
						}}</span>
						<span class="text-p-xs text-ink-gray-5">{{
							which === "metric" ? __("This year") : __("Any time")
						}}</span>
					</div>
					<!-- C: the result says the number may be money, where the person reads it -->
					<div
						v-if="asks"
						class="rounded-4 bg-surface-gray-1 px-3 py-2.5"
						data-currency-ask
					>
						<CurrencyRefusal shape="card" :refused="ASK" @take="(w) => say(w.way)" />
					</div>
					<div
						v-else-if="idea === 'C' && now"
						class="flex items-center gap-2 text-sm text-ink-gray-6"
					>
						<span class="lucide-coins size-4 text-ink-gray-5" aria-hidden="true" />
						<span>{{
							now.form === "number"
								? __("Shown as a plain number.")
								: __("In {0}.", [now.words])
						}}</span>
						<Button
							size="sm"
							variant="ghost"
							icon-left="lucide-undo-2"
							:label="__('Back')"
							@click="say('')"
						/>
					</div>

					<div
						v-if="which === 'metric'"
						class="flex flex-1 items-start bg-surface-gray-1 p-3"
					>
						<NumberCard
							locale="en-IN"
							class="w-full max-w-sm"
							:title="__('Freight Charges')"
							:subtitle="__('This year')"
							:figures="metric.figures || []"
						>
							<template v-if="metric.refused" #body>
								<CurrencyRefusal
									shape="card"
									:refused="metric.refused"
									@take="(w) => (way = w.way)"
								/>
							</template>
						</NumberCard>
					</div>
					<ListTable
						v-else
						class="min-h-0 flex-1"
						:columns="table.columns"
						:rows="table.rows"
						:foot_row="table.foot"
						scroll
						data-currency-table
					/>
					<p
						v-if="which !== 'metric' && (!now || now.form === 'number')"
						class="text-sm text-ink-gray-5"
					>
						{{
							now
								? __("Said to be a plain number.")
								: which === "column"
								? __(
										"Nothing says Qty × Rate is money: each row shows as a plain number."
								  )
								: __(
										"Nothing says Stock Value is money: its total adds ₹ and $ as one number."
								  )
						}}
					</p>
				</div>
			</template>

			<Section :title="__('Source')" :can_add="false" :count="1">
				<Item
					icon="lucide-file-text"
					:label="which === 'metric' ? __('Sales Invoice') : __('Bin')"
					:value="which === 'metric' ? __('1,688 rows') : __('5 rows')"
					:removable="false"
				/>
			</Section>
			<Section v-if="which === 'column'" :title="__('Columns')" :can_add="false" :count="4">
				<Item icon="lucide-link" :label="__('Warehouse')" :removable="false" />
				<Item icon="lucide-hash" :label="__('Actual Qty')" :removable="false" />
				<Item icon="lucide-hash" :label="__('Valuation Rate')" :removable="false" />
				<Item
					icon="lucide-square-function"
					:label="__('Qty × Rate')"
					:value="
						now && now.form !== 'number'
							? __('Actual Qty × Valuation Rate · {0}', [now.words])
							: __('Actual Qty × Valuation Rate')
					"
					:removable="false"
					:active="open?.what === 'column'"
					data-row="column"
					@open="open_column"
				/>
			</Section>
			<Section
				v-else-if="which === 'value'"
				:title="__('Group By')"
				:can_add="false"
				:count="1"
			>
				<Item icon="lucide-link" :label="__('Warehouse')" :removable="false" />
			</Section>
			<Section v-if="which !== 'column'" :title="__('Values')" :can_add="false" :count="1">
				<Item
					icon="lucide-sigma"
					:label="
						which === 'metric'
							? __('Sum of Freight Charges')
							: __('Sum of Stock Value')
					"
					:value="which === 'metric' ? (now ? now.words : '') : value_words"
					:removable="false"
					:active="open?.what === 'value'"
					data-row="value"
					@open="open_value"
				/>
			</Section>
			<p v-if="which === 'metric'" class="pt-2 text-sm text-ink-gray-5">
				{{
					__(
						"The Metric's own page: what is said here reaches every chart that uses it."
					)
				}}
			</p>
		</Frame4>

		<PickerPopover
			v-if="open"
			:key="open.what + which"
			:anchor="open.anchor"
			:opener="open.opener"
			width="anchor"
			:root="open.root"
			:current="current_key ? [current_key] : []"
			@pick="picked"
			@close="(open = null), (draft = null)"
		>
			<template #editor="{ done, pick_field }">
				<EditorStep
					v-if="draft"
					:apply_label="__('Apply')"
					:preview="
						WAREHOUSES.slice(0, 3).map((w) =>
							money(
								w.qty * w.rate,
								draft.unit === 'amount' ? cur_of(w, draft.said) : null
							)
						)
					"
					:preview_label="__('Gives')"
					:why_not="
						draft.unit === 'amount' && !draft.said
							? __('Say its currency, or show it as a number')
							: ''
					"
					@apply="
						done({ column: true, said: draft.unit === 'amount' ? draft.said : null })
					"
				>
					<label class="flex flex-col gap-1.5">
						<span class="text-xs text-ink-gray-5">{{ __("Name") }}</span>
						<TextInput v-model="draft.name" size="sm" data-step-focus />
					</label>
					<div class="flex flex-col gap-1.5">
						<span class="text-xs text-ink-gray-5">{{ __("Formula") }}</span>
						<div
							class="flex h-7 items-center gap-1 rounded-4 bg-surface-gray-2 px-2 text-base text-ink-gray-8"
						>
							<span class="rounded bg-surface-gray-4 px-1.5 text-sm">{{
								__("Actual Qty")
							}}</span>
							<span>×</span>
							<span class="rounded bg-surface-gray-4 px-1.5 text-sm">{{
								__("Valuation Rate")
							}}</span>
						</div>
					</div>
					<!-- B: one 'Show as' that goes on to the forms -->
					<div v-if="idea === 'B'" class="flex flex-col gap-1.5">
						<span class="text-xs text-ink-gray-5">{{ __("Show as") }}</span>
						<Button
							size="sm"
							class="!justify-start"
							icon-right="lucide-chevron-right"
							:label="
								draft.unit === 'amount' && draft.said
									? __('An amount: {0}', [draft.said.words])
									: __('A number')
							"
							data-column-show-as
							@click="ask_currency(pick_field)"
						/>
					</div>
					<template v-else>
						<div class="flex flex-col gap-1.5">
							<span class="text-xs text-ink-gray-5">{{ __("Show as") }}</span>
							<TabButtons v-model="draft.unit" :options="UNITS" fluid />
						</div>
						<!-- A: its currency, only as an amount; C: the same, as built (ticket 131) -->
						<div v-if="draft.unit === 'amount'" class="flex flex-col gap-1.5">
							<span class="text-xs text-ink-gray-5">{{ __("Its currency") }}</span>
							<Button
								size="sm"
								class="!justify-start"
								icon-left="lucide-coins"
								icon-right="lucide-chevron-right"
								:label="draft.said ? draft.said.words : __('Not said')"
								data-column-currency
								@click="ask_currency(pick_field)"
							/>
						</div>
					</template>
				</EditorStep>
			</template>
		</PickerPopover>
	</div>
</template>
