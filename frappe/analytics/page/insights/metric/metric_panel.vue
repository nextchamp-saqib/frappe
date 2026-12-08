<script setup>
// The metric's panel: Source, Filters, Value and Date for an aggregate; Formula and its Parts for
// a formula; then Description and Format. Sections never fold (grammar S1); each holds items
// (I1) that open the step picker on their current choice (A1), beside the panel (choice 2). The
// Filters section is Explore's, given the metric as a step. One who may only read the metric
// meets items that are text, not controls, and one line that says who may change it (I4).
import { computed, provide, reactive, ref } from "vue";
import { call, Checkbox, Select, Textarea, Tooltip } from "frappe-ui";
import { useHost } from "@framework/ui/island";
import { translate as __ } from "@framework/ui/utils";

import Item from "../builder_shell/item.vue";
import PickerPopover from "../builder_shell/picker_popover.vue";
import Section from "../builder_shell/section.vue";
import { source_level, values_level } from "../builder_shell/levels.js";
import { amount_unit } from "../builder_shell/amount_unit.js";
import FiltersSection from "../explore/filters_section.vue";
import { go, metric_href } from "../explore_link.js";
import { SPEC_AGGREGATES } from "../explore/state.js";
import { narrowed_kind } from "./metric_spec.js";

const props = defineProps({
	m: { type: Object, required: true }, // use_metric()
	// who may change it, for a reader: "Read only. System Manager can change it."
	readonly_note: { type: String, default: "" },
	// a standard one's Duplicate, beside the note, when the reader may make the copy
	copy_action: { type: Function, default: null },
});

const host = useHost();
const m = props.m;
const doc = m.doc;
// how a Variant, Share or Formula reads its base: on hover of its words
const narrowed_about = computed(() =>
	doc.type === "Variant" && doc.narrowed?.aggregate
		? __(
				"It reads its base's rows, filters, date and currency, another value: a change to its base reaches it."
		  )
		: doc.type === "Variant"
		? __(
				"It counts what its base counts, narrowed by these filters: a change to its base reaches it."
		  )
		: narrowed_kind(doc.narrowed) === "formula"
		? __(
				"Each part is a saved Metric, read in the period it says: a change to them reaches it."
		  )
		: __("Both sides count the same rows of its base: a change to its base reaches it.")
);
const edit = computed(() => m.can_write.value);

// -- Filters: Explore's section, reading the metric as a step of its DocType. A Metric is read
// over any period, so it has no date range of its own.
provide("explore", {
	step: computed(() => ({
		get source() {
			return m.source.value || { type: "DocType", name: null };
		},
		get filters() {
			return m.parse_filters(doc.filters);
		},
		set filters(v) {
			doc.filters = v;
		},
	})),
	at: computed(() => 0),
	fields: m.fields,
	related: computed(() => []),
	date_field: computed(() => null),
	// a level's own dates are not filtered: the period picks which months show (30 C)
	level_dates: computed(() =>
		doc.over_time === "to_date"
			? Object.fromEntries(
					[doc.date_field, doc.end_date_field]
						.filter(Boolean)
						.map((d) => [d, m.title.value || m.value_label.value])
			  )
			: {}
	),
	label_of: (_, f) => m.label_of(f),
	take: (field) => field.fieldname,
});

// -- one picker at a time, opened from an item beside the panel

const open = ref(null); // {what, anchor, opener, root, current, depth}
function open_from(what, el, root, current, depth = 0) {
	if (!edit.value) return;
	open.value = {
		what,
		// under the item that opened it, never over it (quiet screens, rule 5)
		anchor: el,
		opener: el,
		root,
		current,
		depth,
	};
}

// -- Source: the DocTypes, the ones the person uses first

let sources = null;
function source_root() {
	// Explore's list of DocTypes (one list, grammar N7), under the metric's own words
	const own = { title: __("Source"), placeholder: __("Count or add up the rows of…") };
	const level = reactive({ ...source_level(sources, { datasets: true }), ...own });
	if (!sources)
		call("frappe.analytics.page.insights.api.get_sources")
			.then((s) => {
				sources = s || { doctypes: [] };
				Object.assign(level, source_level(sources, { datasets: true }), own, {
					loading: false,
				});
			})
			.catch(() => {
				level.loading = false;
				level.error = __("The DocTypes could not load.");
			});
	return level;
}

// -- Value: Explore's value picker and its words ("Count of invoices", "Sum of…", "Unique count
// of…"), with its search by field ("Sum of Grand Total"); a Metric's value is a field's, so it
// offers no saved metric and no formula (grammar N7, critic 5 #7)

const view = {
	step: computed(() => ({ source: m.source.value || { type: "DocType", name: null } })),
	fields: m.fields,
};
// getters, so a picker opened while the fields load fills when they come (T4)
const value_level = computed(() => values_level(view, { formula: false, metrics: false }));
function value_root() {
	const read = (key) => ({ get: () => value_level.value[key], enumerable: true });
	const level = Object.defineProperties(
		{ title: __("Value") },
		{
			placeholder: { value: __("Change the value…"), enumerable: true },
			noun: read("noun"),
			groups: read("groups"),
			search_only: read("search_only"),
			search_only_label: read("search_only_label"),
			hints: read("hints"),
		}
	);
	return with_fields_state(level);
}
// a level's loading and failed states while the source's fields are asked for, kept as getters
// (a spread would copy what they read now)
function with_fields_state(level) {
	return reactive(
		Object.defineProperties(level, {
			loading: { get: () => !m.fields_ready.value, enumerable: true },
			error: { get: () => m.fields_error.value || "", enumerable: true },
			retry: { value: () => m.load_fields(), enumerable: true },
		})
	);
}

// -- Date: the field the number is read over time by, and how each month reads (choice 30 C): what
// happened in the month, the level at its end (stock on hand), or what is open at its end (tickets
// opened and not closed yet: two dates)

const READ_FLOW = "read:flow";
const READ_LEVEL = "read:to_date";
const READ_OPEN = "read:open";
// a level each row states for its month (a bill for a month): a quarter reads its last month (223)
const READ_SNAPSHOT = "read:snapshot";
// the page's chart reads by month: a grain up to a month, so each month has its level
const GRAINS = ["day", "week", "month"];
const GRAIN_LABELS = { day: __("Day"), week: __("Week"), month: __("Month") };
// a level adds up every row before: a count or a sum, not an average
const adds_up = computed(() => ["Count", "Sum"].includes(doc.aggregate || "Count"));
const reading = computed(() =>
	doc.end_date_field
		? READ_OPEN
		: doc.over_time === "to_date"
		? READ_LEVEL
		: doc.over_time === "snapshot"
		? READ_SNAPSHOT
		: READ_FLOW
);
function open_grain() {
	return {
		title: __("Each row is the level of which period?"),
		placeholder: __("Search"),
		noun: __("period"),
		current: doc.over_time === "snapshot" ? `grain:${doc.grain || "month"}` : null,
		groups: [
			{
				label: __("Period"),
				items: GRAINS.map((g) => ({
					key: `grain:${g}`,
					label: GRAIN_LABELS[g],
					icon: "lucide-calendar",
					grain: g,
				})),
			},
		],
	};
}
// what starts and ends is dated by the rows' own dates, not by when a row was made or changed
const span_fields = computed(() =>
	m.date_fields.value.filter((f) => !["creation", "modified"].includes(f.fieldname))
);
function open_level() {
	const starts = [
		...span_fields.value.filter((f) => f.fieldname === doc.date_field),
		...span_fields.value.filter((f) => f.fieldname !== doc.date_field),
	];
	const items = [];
	for (const a of starts)
		for (const b of span_fields.value)
			if (a.fieldname !== b.fieldname)
				items.push({
					key: `open:${a.fieldname}:${b.fieldname}`,
					label: __("{0} to {1}", [__(a.label), __(b.label)]),
					icon: "lucide-calendar-clock",
					start: a.fieldname,
					end: b.fieldname,
				});
	return {
		title: __("Open at month end"),
		placeholder: __("Search"),
		noun: __("date"),
		current: doc.end_date_field ? `open:${doc.date_field}:${doc.end_date_field}` : null,
		groups: [{ label: __("Starts on, ends on"), items }],
	};
}
function date_root() {
	return with_fields_state({
		title: __("Date"),
		placeholder: __("Read it over time by…"),
		noun: __("date"),
		hints: "always",
		// the reading is marked, as the period is in a period's list
		// the date and how each month reads it are both marked, as a period and its comparison are
		get current() {
			return doc.date_field ? [doc.date_field, reading.value] : "";
		},
		get groups() {
			const dated = Boolean(doc.date_field);
			const level_why = !dated
				? __("Pick a date first")
				: !adds_up.value
				? __("Only a count or a sum is read at month end")
				: "";
			const open_why =
				level_why ||
				(span_fields.value.length < 2
					? __("{0} has one date of its own: nothing in it starts and ends", [
							__(m.source.value?.name || ""),
					  ])
					: "");
			return [
				{
					label: __("Date"),
					items: [
						{ key: "", label: __("No date"), icon: "lucide-calendar-off" },
						...m.date_fields.value.map((f) => ({
							key: f.fieldname,
							label: __(f.label),
							icon: "lucide-calendar",
						})),
					],
				},
				{
					label: __("Each month shows"),
					items: [
						{
							key: READ_FLOW,
							label: __("In the month"),
							hint: __("like sales"),
							icon: "lucide-calendar-range",
							disabled: !dated,
							title: dated ? "" : __("Pick a date first"),
						},
						{
							key: READ_LEVEL,
							label: __("At month end"),
							hint: __("like stock"),
							icon: "lucide-layers",
							disabled: Boolean(level_why),
							title: level_why,
						},
						{
							key: READ_SNAPSHOT,
							label: __("Level for the month"),
							hint: __("like MRR"),
							icon: "lucide-calendar-check",
							disabled: !dated,
							title: dated ? "" : __("Pick a date first"),
							next: dated ? open_grain : undefined,
						},
						{
							key: READ_OPEN,
							label: __("Open at month end"),
							icon: "lucide-calendar-clock",
							disabled: Boolean(open_why),
							title: open_why,
							next: open_why ? undefined : open_level,
						},
					],
				},
			];
		},
	});
}

function pick({ item, path }) {
	const what = open.value?.what;
	if (what === "source") m.set_source(item.source);
	else if (what === "date") pick_date(item);
	else if (what === "value") {
		const number = item.number || {};
		const aggregate = number.aggregate || "Count";
		doc.aggregate = aggregate;
		doc.field = aggregate === "Count" ? null : number.field || null;
		// the currency was the old value's: a new value says its own, or none
		doc.currency = number.currency || null;
		// a count is never money, whatever the value was before
		if (aggregate === "Count" && doc.format === "Currency") doc.format = "Number";
		const f = m.fields.value.find((x) => x.fieldname === doc.field);
		if (f?.fieldtype === "Currency" && aggregate !== "Count Distinct") doc.format = "Currency";
		// an average or a minimum is not read at month end: each month reads what happened in it
		if (!["Count", "Sum"].includes(aggregate) && doc.over_time !== "snapshot")
			doc.over_time = doc.end_date_field = null;
	}
}

function pick_date(item) {
	if (item.grain) {
		doc.end_date_field = null;
		doc.over_time = "snapshot";
		doc.grain = item.grain;
		return;
	}
	if (item.key !== READ_SNAPSHOT) doc.grain = null;
	if (item.start) {
		doc.date_field = item.start;
		doc.end_date_field = item.end;
		doc.over_time = "to_date";
	} else if (item.key === READ_FLOW) {
		doc.end_date_field = null;
		doc.over_time = null;
	} else if (item.key === READ_LEVEL) {
		doc.end_date_field = null;
		doc.over_time = "to_date";
	} else if (item.key === READ_SNAPSHOT) {
		doc.end_date_field = null;
		doc.over_time = "snapshot";
		doc.grain = doc.grain || "month";
	} else {
		doc.date_field = item.key || null;
		// no date reads no period: nothing is at a month's end
		if (!doc.date_field) doc.over_time = doc.end_date_field = null;
		// an end date the new start is: what is open needs two dates
		if (doc.end_date_field === doc.date_field) doc.end_date_field = null;
	}
}

// an amount says which currency it is in, as the value picker said it (critic 7 #17)
const value_unit = computed(() =>
	doc.aggregate === "Count"
		? ""
		: amount_unit(m.fields.value, m.source.value?.name, doc.field, __)
);
// and its name is the field's without the currency the value says, as Explore's item names it
const value_name = computed(() =>
	typeof value_unit.value === "object"
		? m.value_label.value.replace(/ \(Company Currency\)$/, "")
		: m.value_label.value
);

// the Date row says what is open by its two dates: "Opened On to Closed On"
const date_label = computed(() => {
	if (!doc.date_field || !m.fields_ready.value) return "";
	const start = m.label_of(doc.date_field);
	return doc.end_date_field ? __("{0} to {1}", [start, m.label_of(doc.end_date_field)]) : start;
});

// -- Format

const FORMATS = ["Number", "Currency", "Percent"].map((v) => ({ label: __(v), value: v }));
const DECIMALS = [
	{ label: __("Default"), value: "" },
	..."0123456".split("").map((v) => ({ label: v, value: v })),
];
const DIRECTIONS = [
	{ label: __("Not set"), value: "" },
	{ label: __("Higher"), value: "Higher" },
	{ label: __("Lower"), value: "Lower" },
];
// the value's field says its format (a count, an amount, a percent): no Format to pick; a plain
// number or a formula may be money, said here (S14). A stored format still reads and wins.
const says_format = computed(() => {
	if (m.is_formula.value) return false;
	if (["Count", "Count Distinct"].includes(doc.aggregate)) return true;
	const f = m.fields.value.find((x) => x.fieldname === doc.field);
	return ["Currency", "Percent", "Int"].includes(f?.fieldtype);
});
// -- an amount in each currency (R1), or in one, each row at its own day's rate (tickets 210, 212)
const can_convert = computed(() => {
	if (m.is_formula.value || !(doc.dataset || doc.document_type) || !doc.date_field) return false;
	if (!["sum", "avg", "min", "max"].includes(SPEC_AGGREGATES[doc.aggregate])) return false;
	return m.fields.value.find((x) => x.fieldname === doc.field)?.fieldtype === "Currency";
});
const CURRENCY_WAYS = [
	{ label: __("In each currency"), value: "each" },
	{ label: __("In one currency"), value: "one" },
];
// where rates come from: Currency Exchange where the site has it, then the Datasets of rates,
// each with the currencies its rates convert to
const lists = reactive({ rates: [], loaded: false });
const rate_source = computed(() => lists.rates.find((r) => r.value === doc.convert_rates));
// the "In" list: the currencies the chosen rates convert to; one kept from before that they do
// not stays, and the line under it says so
const to_options = computed(() => {
	const to = rate_source.value?.to || [];
	const out = to.map((c) => ({ label: c, value: c }));
	if (doc.convert_to && !to.includes(doc.convert_to))
		out.unshift({ label: doc.convert_to, value: doc.convert_to });
	return out;
});
const no_rates_to = computed(
	() =>
		lists.loaded &&
		rate_source.value &&
		doc.convert_to &&
		!rate_source.value.to.includes(doc.convert_to)
);
const currency_way = computed({
	get: () => (doc.convert_to ? "one" : "each"),
	set: (v) => {
		if (v === "each") {
			doc.convert_to = doc.convert_rates = null;
			return;
		}
		load_rate_lists().then(() => {
			doc.convert_rates = doc.convert_rates || lists.rates[0]?.value || null;
			const to = rate_source.value?.to || [];
			doc.convert_to = doc.convert_to || (to.includes("USD") ? "USD" : to[0]) || "USD";
		});
	},
});
let rate_lists = null;
function load_rate_lists() {
	rate_lists ||= call("frappe.analytics.page.insights.api.get_rate_sources")
		.then((rates) => {
			lists.rates = (rates || []).map((r) => ({
				label: r.label,
				value: r.kind === "DocType" ? `doctype:${r.name}` : r.name,
				to: r.to || [],
			}));
			lists.loaded = true;
			if (doc.convert_to && !doc.convert_rates)
				doc.convert_rates = lists.rates[0]?.value || null;
		})
		.catch(() => null);
	return rate_lists;
}
if (edit.value && doc.convert_to) load_rate_lists();
const bind = (field) => ({
	modelValue: doc[field] ?? "",
	"onUpdate:modelValue": (v) => (doc[field] = v || null),
});
const format_text = computed(() =>
	[
		__(doc.format || "Number"),
		doc.decimals ? __("{0} decimals", [doc.decimals]) : "",
		doc.good_direction ? __("{0} is better", [__(doc.good_direction)]) : "",
		doc.convert_to ? __("in {0}", [doc.convert_to]) : "",
		doc.certified ? __("Certified") : "",
	]
		.filter(Boolean)
		.join(" · ")
);
</script>

<template>
	<div class="flex flex-col" data-metric-panel>
		<p
			v-if="!edit && readonly_note"
			class="border-b border-outline-gray-1 py-3 text-p-sm text-ink-gray-5"
			data-readonly-note
		>
			<span
				class="lucide-lock mr-1 inline-block size-3.5 align-[-2px]"
				aria-hidden="true"
			/>{{ readonly_note }}
			<button
				v-if="copy_action"
				type="button"
				class="ml-1 whitespace-nowrap text-ink-gray-7 underline decoration-outline-gray-3 underline-offset-2 hover:decoration-ink-gray-6"
				data-duplicate
				@click="copy_action"
			>
				{{ __("Duplicate") }}
			</button>
		</p>

		<template v-if="m.is_formula.value">
			<Section
				v-if="m.is_narrowed.value"
				:title="
					{ variant: __('Variant'), share: __('Share'), formula: __('Formula') }[
						narrowed_kind(doc.narrowed)
					]
				"
				:can_add="false"
				:count="1"
				data-section="narrowed"
			>
				<!-- how it reads its base, on hover (quiet-screens rule 2) -->
				<Tooltip :text="narrowed_about">
					<p
						class="break-words text-base text-ink-gray-8"
						:aria-description="narrowed_about"
						data-metric="narrowed"
					>
						{{ m.narrowed_words.value || __("Loading…") }}
					</p>
				</Tooltip>
			</Section>
			<Section
				v-else
				:title="__('Formula')"
				:can_add="false"
				:count="1"
				data-section="formula"
			>
				<Textarea
					v-if="edit"
					:model-value="doc.formula || ''"
					:rows="2"
					class="font-mono"
					:aria-label="__('Formula')"
					data-metric="formula"
					@update:model-value="(v) => (doc.formula = v)"
				/>
				<p v-else class="break-words font-mono text-base text-ink-gray-8">
					{{ doc.formula }}
				</p>
				<p
					v-if="edit && m.invalid.value"
					class="text-sm text-ink-red-7"
					data-metric="formula-error"
				>
					{{ m.invalid.value }}
				</p>
				<p v-else-if="edit" class="text-sm text-ink-gray-5">
					{{ __("Name a metric in braces, such as {Net Sales} / {Sales Invoices}") }}
				</p>
			</Section>
			<Section
				:title="
					doc.type !== 'Variant'
						? __('Parts')
						: doc.narrowed?.aggregate
						? __('Reads the rows of')
						: __('Narrows')
				"
				:can_add="false"
				:count="m.parts.value.length"
				:empty="__('No metric named yet')"
				data-section="parts"
			>
				<Item
					v-for="p in m.parts.value"
					:key="p"
					icon="lucide-sigma"
					:label="p"
					:broken="
						m.missing_parts.value.includes(p)
							? __('No such metric')
							: m.locked_parts.value.includes(p)
							? __('You cannot read it')
							: ''
					"
					:removable="false"
					:focus_key="`part:${p}`"
					:data-row="`part:${p}`"
					@open="!m.missing_parts.value.includes(p) && go(host, metric_href(p))"
				/>
			</Section>
		</template>

		<template v-else>
			<Section
				:title="__('Source')"
				:can_add="false"
				:count="1"
				:readonly="!edit"
				data-section="source"
			>
				<Item
					:icon="doc.dataset ? 'lucide-database' : 'lucide-table'"
					:label="m.source.value ? __(m.source.value.name) : ''"
					:placeholder="__('Pick a DocType or a Dataset')"
					:active="open?.what === 'source'"
					:removable="false"
					:readonly="!edit"
					focus_key="source"
					data-row="source"
					@open="
						(el) =>
							open_from('source', el, source_root(), [
								doc.dataset
									? `Dataset:${doc.dataset}`
									: `DocType:${doc.document_type}`,
							])
					"
				/>
			</Section>
			<FiltersSection v-if="m.has_source.value" :readonly="!edit" />
			<Section
				:title="__('Value')"
				:can_add="false"
				:count="m.has_source.value ? 1 : 0"
				:empty="__('Pick a source first')"
				:readonly="!edit"
				data-section="values"
			>
				<Item
					:icon="doc.aggregate === 'Count' ? 'lucide-hash' : 'lucide-sigma'"
					:label="m.fields_ready.value ? value_name : ''"
					:placeholder="m.fields_ready.value ? '' : __('Loading…')"
					:value="value_unit"
					:active="open?.what === 'value'"
					:removable="false"
					:readonly="!edit"
					focus_key="value"
					data-row="value"
					@open="
						(el) =>
							open_from(
								'value',
								el,
								value_root(),
								doc.aggregate && doc.aggregate !== 'Count'
									? [doc.aggregate, `${doc.aggregate}:${doc.field}`]
									: ['Count'],
								doc.field && doc.aggregate && doc.aggregate !== 'Count' ? 1 : 0
							)
					"
				/>
			</Section>
			<Section
				:title="__('Date')"
				:can_add="false"
				:count="m.has_source.value ? 1 : 0"
				:empty="__('Pick a source first')"
				:readonly="!edit"
				data-section="date"
			>
				<Item
					icon="lucide-calendar"
					:label="date_label"
					:placeholder="
						m.fields_ready.value ? __('No date: no chart over time') : __('Loading…')
					"
					:value="
						!doc.date_field || !m.fields_ready.value
							? ''
							: doc.over_time === 'to_date'
							? __('at month end')
							: doc.over_time === 'snapshot'
							? __('level by {0}', [__(doc.grain || 'month')])
							: __('by month')
					"
					:active="open?.what === 'date'"
					:removable="false"
					:readonly="!edit"
					focus_key="date"
					data-row="date_field"
					@open="(el) => open_from('date', el, date_root(), [doc.date_field || ''])"
					:data-reads="doc.date_field ? reading.replace('read:', '') : undefined"
				/>
			</Section>
		</template>

		<Section
			v-if="edit || doc.description"
			:title="__('Description')"
			:can_add="false"
			:count="1"
			data-section="description"
		>
			<Textarea
				v-if="edit"
				:model-value="doc.description || ''"
				:rows="3"
				:aria-label="__('Description')"
				data-metric="description"
				@update:model-value="(v) => (doc.description = v || null)"
			/>
			<p v-else class="whitespace-pre-line text-base text-ink-gray-7">
				{{ doc.description }}
			</p>
		</Section>
		<Section
			v-if="doc.type !== 'Variant'"
			:title="__('Format')"
			:can_add="false"
			:count="1"
			data-section="format"
		>
			<div
				v-if="edit"
				class="grid grid-cols-[6rem_1fr] items-center gap-x-2 gap-y-2 text-sm text-ink-gray-5"
			>
				<template v-if="!says_format">
					<span>{{ __("Format") }}</span>
					<Select :options="FORMATS" v-bind="bind('format')" data-metric="format" />
				</template>
				<template v-if="can_convert">
					<span>{{ __("Currency") }}</span>
					<Select
						v-model="currency_way"
						:options="CURRENCY_WAYS"
						data-metric="currency_way"
					/>
					<template v-if="doc.convert_to">
						<span>{{ __("In") }}</span>
						<Select
							:options="
								to_options.length
									? to_options
									: [{ label: doc.convert_to, value: doc.convert_to }]
							"
							v-bind="bind('convert_to')"
							data-metric="convert_to"
						/>
						<span>{{ __("Rates from") }}</span>
						<Select
							:options="lists.rates"
							:placeholder="__('Where the rates are')"
							v-bind="bind('convert_rates')"
							data-metric="convert_rates"
						/>
						<p class="col-span-2 text-p-sm text-ink-gray-5" data-metric="convert-line">
							{{
								no_rates_to && !rate_source.to.length
									? __(
											"{0} has no rates yet: add some, or pick another source.",
											[rate_source.label]
									  )
									: no_rates_to
									? __(
											"{0} has no rates to {1}: pick a currency its rates convert to.",
											[rate_source.label, doc.convert_to]
									  )
									: lists.rates.length || !lists.loaded
									? __(
											"Each row at the latest rate on or before its date. If a row has none, it shows in each currency and says why."
									  )
									: __(
											"This site has no rates: make a Dataset with the columns from_currency, to_currency, date and exchange_rate."
									  )
							}}
						</p>
					</template>
				</template>
				<span>{{ __("Decimals") }}</span>
				<Select :options="DECIMALS" v-bind="bind('decimals')" data-metric="decimals" />
				<span>{{ __("Better when") }}</span>
				<Select
					:options="DIRECTIONS"
					v-bind="bind('good_direction')"
					data-metric="good_direction"
				/>
				<!-- a yes/no is a checkbox, its name in the label column as every control's here
				     (quiet screens, rule 5) -->
				<span>{{ __("Certified") }}</span>
				<div class="flex h-7 items-center">
					<Checkbox
						:model-value="Boolean(doc.certified)"
						:aria-label="__('Certified')"
						data-metric="certified"
						@update:model-value="(v) => (doc.certified = v ? 1 : 0)"
					/>
				</div>
			</div>
			<p v-else class="text-base text-ink-gray-7">{{ format_text }}</p>
		</Section>

		<PickerPopover
			v-if="open"
			:key="open.what"
			:anchor="open.anchor"
			:opener="open.opener"
			:root="open.root"
			:current="open.current"
			:open_depth="open.depth"
			width="anchor"
			@pick="pick"
			@close="open = null"
		/>
	</div>
</template>
