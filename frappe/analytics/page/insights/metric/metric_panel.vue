<script setup>
// The metric's panel: Source, Filters, Value and Date for an aggregate; Formula and its Parts for
// a formula; then Description and Format. Sections never fold (grammar S1); each holds items
// (I1) that open the step picker on their current choice (A1), beside the panel (choice 2). The
// Filters section is Explore's, given the metric as a step. One who may only read the metric
// meets items that are text, not controls, and one line that says who may change it (I4).
import { computed, provide, reactive, ref } from "vue";
import { call, Select, Switch, Textarea } from "frappe-ui";
import { useHost } from "@framework/ui/island";
import { translate as __ } from "@framework/ui/utils";

import Item from "../builder_shell/item.vue";
import PickerPopover from "../builder_shell/picker_popover.vue";
import Section from "../builder_shell/section.vue";
import { field_icon } from "../builder_shell/use_field_picker.js";
import { doctype_groups } from "../doctype_groups.js";
import FiltersSection from "../explore/filters_section.vue";
import { go, metric_href } from "../explore_link.js";

const props = defineProps({
	m: { type: Object, required: true }, // use_metric()
	// who may change it, for a reader: "You can read this metric; System Manager can change it"
	readonly_note: { type: String, default: "" },
});

const host = useHost();
const m = props.m;
const doc = m.doc;
const edit = computed(() => m.can_write.value);

// -- Filters: Explore's section, reading the metric as a step of its DocType. A Metric is read
// over any period, so it has no date range of its own.
provide("explore", {
	step: computed(() => ({
		get source() {
			return { type: "DocType", name: doc.document_type };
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
	label_of: (_, f) => m.label_of(f),
	take: (field) => field.fieldname,
});

// -- one picker at a time, opened from an item beside the panel

const open = ref(null); // {what, anchor, opener, root, current, depth}
function open_from(what, el, root, current, depth = 0) {
	if (!edit.value) return;
	open.value = {
		what,
		anchor: el.closest("section")?.querySelector("[data-section-head]") || el,
		opener: el,
		root,
		current,
		depth,
	};
}

// -- Source: the DocTypes, the ones the person uses first

let sources = null;
function source_root() {
	const level = reactive({
		title: __("Source"),
		placeholder: __("Count or add up the rows of…"),
		noun: __("DocType"),
		loading: !sources,
		groups: sources ? doctype_groups(sources.doctypes, { __, often: sources.often }) : [],
	});
	if (!sources)
		Promise.all([
			call("frappe.analytics.api.get_sources"),
			call("frappe.analytics.api.get_home").catch(() => null),
		])
			.then(([s, home]) => {
				sources = {
					doctypes: s?.doctypes || [],
					often: (home?.doctypes || []).map((d) => d.name),
				};
				level.groups = doctype_groups(sources.doctypes, { __, often: sources.often });
				level.loading = false;
			})
			.catch(() => {
				level.loading = false;
				level.error = __("The DocTypes could not load.");
			});
	return level;
}

// -- Value: Count, or an aggregate of a field ("Sum of…" then the field)

const NUMERIC = new Set(["Int", "Float", "Currency", "Percent"]);
const AGGREGATES = [
	["Sum", "Sum of…", "Sum of {0}"],
	["Average", "Average of…", "Average of {0}"],
	["Min", "Lowest…", "Lowest {0}"],
	["Max", "Highest…", "Highest {0}"],
	["Count Distinct", "Count of different…", "Count of different {0}"],
];
function fields_level(aggregate, title) {
	const numeric = aggregate !== "Count Distinct";
	// getters, so a picker opened while the fields load fills when they come (T4)
	return with_fields_state({
		title,
		placeholder: __("Search the fields of {0}", [__(doc.document_type)]),
		noun: __("field"),
		empty: numeric ? __("{0} has no number to add up", [__(doc.document_type)]) : "",
		get groups() {
			const fields = m.fields.value.filter(
				(f) => !f.is_date && (!numeric || NUMERIC.has(f.fieldtype))
			);
			return [
				{
					label: "",
					items: fields.map((f) => ({
						key: f.fieldname,
						label: __(String(f.label).replace(COMPANY, "")),
						icon: field_icon(f),
						hint: currency_hint(f, fields),
					})),
				},
			];
		},
	});
}
// an amount and its company-currency twin ("Grand Total" and base_grand_total, which ERPNext
// often labels alike) are told apart by their hint (P3)
const COMPANY = / \(Company Currency\)$/;
function currency_hint(f, fields) {
	if (f.fieldtype !== "Currency") return "";
	if (COMPANY.test(f.label) || f.fieldname.startsWith("base_")) return __("Company Currency");
	const twin = fields.some((x) => x.fieldname === `base_${f.fieldname}`);
	return twin ? __("{0} Currency", [__(doc.document_type)]) : __("amount");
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
function value_root() {
	return {
		title: __("Value"),
		placeholder: __("Count, or add up a field…"),
		noun: __("value"),
		groups: [
			{
				label: "",
				items: [
					{ key: "Count", label: __("Count of rows"), icon: "lucide-hash" },
					...AGGREGATES.map(([key, label, named]) => ({
						key,
						label: __(label),
						icon: "lucide-sigma",
						next: () => fields_level(key, __(label)),
						name: (f) => __(named, [f.label]),
					})),
				],
			},
		],
	};
}

// -- Date: the field the number is read over time by

function date_root() {
	return with_fields_state({
		title: __("Date"),
		placeholder: __("Read it over time by…"),
		noun: __("date"),
		get groups() {
			return [
				{
					label: "",
					items: [
						{ key: "", label: __("No date"), icon: "lucide-calendar-off" },
						...m.date_fields.value.map((f) => ({
							key: f.fieldname,
							label: __(f.label),
							icon: "lucide-calendar",
						})),
					],
				},
			];
		},
	});
}

function pick({ item, path }) {
	const what = open.value?.what;
	if (what === "source") m.set_source(item.key);
	else if (what === "date") doc.date_field = item.key || null;
	else if (what === "value") {
		const aggregate = path[0].key;
		doc.aggregate = aggregate;
		doc.field = aggregate === "Count" ? null : path[1]?.key || null;
		// a count is never money, whatever the value was before
		if (aggregate === "Count" && doc.format === "Currency") doc.format = "Number";
		const f = m.fields.value.find((x) => x.fieldname === doc.field);
		if (f?.fieldtype === "Currency" && aggregate !== "Count Distinct") doc.format = "Currency";
	}
}

const value_field = computed(() => m.fields.value.find((f) => f.fieldname === doc.field) || null);

// -- Format

const FORMATS = ["Number", "Currency", "Percent"].map((v) => ({ label: __(v), value: v }));
const PRECISIONS = [
	{ label: __("Default"), value: "" },
	..."0123456".split("").map((v) => ({ label: v, value: v })),
];
const DIRECTIONS = [
	{ label: __("Not set"), value: "" },
	{ label: __("Higher"), value: "Higher" },
	{ label: __("Lower"), value: "Lower" },
];
const bind = (field) => ({
	modelValue: doc[field] ?? "",
	"onUpdate:modelValue": (v) => (doc[field] = v || null),
});
const format_text = computed(() =>
	[
		__(doc.format || "Number"),
		doc.precision ? __("{0} decimals", [doc.precision]) : "",
		doc.good_direction ? __("{0} is better", [__(doc.good_direction)]) : "",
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
		</p>

		<template v-if="m.is_formula.value">
			<Section :title="__('Formula')" :can_add="false" :count="1" data-section="formula">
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
				:title="__('Parts')"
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
					:broken="m.missing_parts.value.includes(p) ? __('No such metric') : ''"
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
					icon="lucide-table"
					:label="doc.document_type ? __(doc.document_type) : ''"
					:placeholder="__('Pick a DocType')"
					:active="open?.what === 'source'"
					:removable="false"
					:readonly="!edit"
					focus_key="source"
					data-row="source"
					@open="(el) => open_from('source', el, source_root(), [doc.document_type])"
				/>
			</Section>
			<FiltersSection v-if="doc.document_type" :readonly="!edit" />
			<Section
				:title="__('Value')"
				:can_add="false"
				:count="doc.document_type ? 1 : 0"
				:empty="__('Pick a source first')"
				:readonly="!edit"
				data-section="values"
			>
				<Item
					:icon="doc.aggregate === 'Count' ? 'lucide-hash' : 'lucide-sigma'"
					:label="m.fields_ready.value ? m.value_label.value : ''"
					:placeholder="m.fields_ready.value ? '' : __('Loading…')"
					:value="value_field?.fieldtype === 'Currency' ? __('amount') : ''"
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
								[doc.aggregate || 'Count', doc.field],
								doc.field && doc.aggregate && doc.aggregate !== 'Count' ? 1 : 0
							)
					"
				/>
			</Section>
			<Section
				:title="__('Date')"
				:can_add="false"
				:count="doc.document_type ? 1 : 0"
				:empty="__('Pick a source first')"
				:readonly="!edit"
				data-section="date"
			>
				<Item
					icon="lucide-calendar"
					:label="
						doc.date_field && m.fields_ready.value ? m.label_of(doc.date_field) : ''
					"
					:placeholder="
						m.fields_ready.value ? __('No date: no chart over time') : __('Loading…')
					"
					:value="doc.date_field && m.fields_ready.value ? __('by month') : ''"
					:active="open?.what === 'date'"
					:removable="false"
					:readonly="!edit"
					focus_key="date"
					data-row="date_field"
					@open="(el) => open_from('date', el, date_root(), [doc.date_field || ''])"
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
				:placeholder="__('What it counts, for whoever reads it')"
				:aria-label="__('Description')"
				data-metric="description"
				@update:model-value="(v) => (doc.description = v || null)"
			/>
			<p v-else class="whitespace-pre-line text-base text-ink-gray-7">
				{{ doc.description }}
			</p>
		</Section>
		<Section :title="__('Format')" :can_add="false" :count="1" data-section="format">
			<div
				v-if="edit"
				class="grid grid-cols-[6rem_1fr] items-center gap-x-2 gap-y-2 text-sm text-ink-gray-5"
			>
				<span>{{ __("Format") }}</span>
				<Select :options="FORMATS" v-bind="bind('format')" data-metric="format" />
				<span>{{ __("Decimals") }}</span>
				<Select :options="PRECISIONS" v-bind="bind('precision')" data-metric="precision" />
				<span>{{ __("Better when") }}</span>
				<Select
					:options="DIRECTIONS"
					v-bind="bind('good_direction')"
					data-metric="good_direction"
				/>
				<span class="text-base text-ink-gray-8">{{ __("Certified") }}</span>
				<div class="flex justify-end">
					<Switch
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
