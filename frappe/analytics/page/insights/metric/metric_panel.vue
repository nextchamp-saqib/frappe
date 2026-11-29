<script setup>
// The metric's panel: Source, Filters, Values, Date, then Description
// and Format, folded for the one who edits, Description open for a reader. A formula metric has
// Formula and its Parts in place of the first four. The Filters section is Explore's, given the
// metric as a step; the rest are drawn here with the shell's parts.
import { computed, provide, ref } from "vue";
import { call, Select, Switch, Textarea } from "frappe-ui";
import { useHost } from "@framework/ui/island";
import { translate as __ } from "@framework/ui/utils";

import ListMenu from "../builder_shell/list_menu.vue";
import PanelRow from "../builder_shell/panel_row.vue";
import PanelSection from "../builder_shell/panel_section.vue";
import SideMenu from "../builder_shell/side_menu.vue";
import ValuePicker from "../builder_shell/value_picker.vue";
import { split_level } from "../builder_shell/use_field_picker.js";
import FiltersSection from "../explore/filters_section.vue";
import { go, metric_href } from "../explore_link.js";

const props = defineProps({
	m: { type: Object, required: true }, // use_metric()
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

// -- Source: the DocTypes, most used first
const source_at = ref(null);
const sources = ref(null);
async function open_source(el) {
	if (!edit.value) return;
	source_at.value = el;
	sources.value ||= await call("frappe.analytics.api.get_sources").catch(() => ({
		doctypes: [],
	}));
}
const source_groups = computed(() => {
	const s = sources.value;
	if (!s) return [];
	const used = [...s.doctypes].sort((a, b) => (b.visits || 0) - (a.visits || 0));
	return [
		{
			label: __("DocTypes"),
			items: used.map((d) => ({
				key: d.name,
				label: d.label || d.name,
				hint: d.label && d.label !== d.name ? d.name : "",
				search: `${d.name} ${d.module || ""}`,
				icon: "lucide-file-text",
			})),
		},
	];
});
function pick_source(item) {
	source_at.value = null;
	m.set_source(item.key);
}

// -- Values: one, picked with the value picker
const value_at = ref(null);
const levels = computed(() => split_level(m.fields.value));
function pick_value(n) {
	value_at.value = null;
	doc.aggregate = n.aggregate || "Count";
	doc.field = doc.aggregate === "Count" ? null : n.field;
	const f = m.fields.value.find((x) => x.fieldname === n.field);
	if (f?.fieldtype === "Currency" && !["Count", "Count Distinct"].includes(doc.aggregate))
		doc.format = "Currency";
}

// -- Date: the field the number is read over time by
const date_at = ref(null);
const date_groups = computed(() => [
	{
		items: m.date_fields.value.map((f) => ({
			key: f.fieldname,
			label: f.label,
			icon: "lucide-calendar",
		})),
	},
]);
function pick_date(item) {
	date_at.value = null;
	doc.date_field = item.key;
}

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
</script>

<template>
	<template v-if="m.is_formula.value">
		<PanelSection :title="__('Formula')" :foldable="false" data_section="formula">
			<Textarea
				v-if="edit"
				:model-value="doc.formula || ''"
				:rows="2"
				class="font-mono"
				data-metric="formula"
				@update:model-value="(v) => (doc.formula = v)"
			/>
			<p v-else class="break-words font-mono text-base text-ink-gray-8">{{ doc.formula }}</p>
			<p
				v-if="edit && m.invalid.value"
				class="text-sm text-ink-red-5"
				data-metric="formula-error"
			>
				{{ m.invalid.value }}
			</p>
			<p v-else-if="edit" class="text-sm text-ink-gray-5">
				{{ __("Name a metric in braces: {Net Sales} / {Sales Invoices}") }}
			</p>
		</PanelSection>
		<PanelSection :title="__('Parts')" data_section="parts">
			<PanelRow
				v-for="p in m.parts.value"
				:key="p"
				:icon="
					m.missing_parts.value.includes(p)
						? 'lucide-circle-alert'
						: 'lucide-circle-check'
				"
				:name="p"
				:value="m.missing_parts.value.includes(p) ? __('No such metric') : '›'"
				:data_row="`part:${p}`"
				@open="!m.missing_parts.value.includes(p) && go(host, metric_href(p))"
			/>
		</PanelSection>
	</template>
	<template v-else>
		<PanelSection :title="__('Source')" :foldable="false" data_section="source">
			<PanelRow
				icon="lucide-file-text"
				:name="doc.document_type || ''"
				:placeholder="__('Pick a DocType')"
				:active="Boolean(source_at)"
				data_row="source"
				@open="open_source"
			/>
		</PanelSection>
		<FiltersSection v-if="doc.document_type" :readonly="!edit" />
		<PanelSection :title="__('Values')" data_section="values">
			<PanelRow
				v-if="doc.document_type"
				icon="lucide-sigma"
				:name="m.value_label.value"
				:active="Boolean(value_at)"
				data_row="value"
				@open="(el) => edit && (value_at = el)"
			/>
		</PanelSection>
		<PanelSection :title="__('Date')" data_section="date">
			<PanelRow
				v-if="doc.document_type"
				icon="lucide-calendar"
				:name="doc.date_field ? m.label_of(doc.date_field) : ''"
				:placeholder="__('No date: the number has no chart over time')"
				:active="Boolean(date_at)"
				data_row="date_field"
				@open="(el) => edit && (date_at = el)"
			/>
		</PanelSection>
	</template>

	<PanelSection
		v-if="edit || doc.description"
		:title="__('Description')"
		:folded="edit"
		data_section="description"
	>
		<Textarea
			v-if="edit"
			:model-value="doc.description || ''"
			:rows="3"
			data-metric="description"
			@update:model-value="(v) => (doc.description = v || null)"
		/>
		<p v-else class="whitespace-pre-line text-base text-ink-gray-7">{{ doc.description }}</p>
	</PanelSection>
	<PanelSection v-if="edit" :title="__('Format')" folded data_section="format">
		<div
			class="grid grid-cols-[6rem_1fr] items-center gap-x-2 gap-y-2 text-sm text-ink-gray-5"
		>
			<span>{{ __("Format") }}</span>
			<Select :options="FORMATS" v-bind="bind('format')" data-metric="format" />
			<span>{{ __("Precision") }}</span>
			<Select :options="PRECISIONS" v-bind="bind('precision')" data-metric="precision" />
			<span>{{ __("Better When") }}</span>
			<Select
				:options="DIRECTIONS"
				v-bind="bind('good_direction')"
				data-metric="good_direction"
			/>
			<span class="text-base text-ink-gray-8">{{ __("Certified") }}</span>
			<div class="flex justify-end">
				<Switch
					:model-value="Boolean(doc.certified)"
					data-metric="certified"
					@update:model-value="(v) => (doc.certified = v ? 1 : 0)"
				/>
			</div>
		</div>
	</PanelSection>

	<SideMenu v-if="source_at" :anchor="source_at" @close="source_at = null">
		<ListMenu
			:groups="source_groups"
			:loading="!sources"
			:placeholder="__('Search')"
			@pick="pick_source"
		/>
	</SideMenu>
	<ValuePicker
		v-if="value_at"
		:anchor="value_at"
		:own="levels.own"
		:self="doc.document_type"
		:expression="false"
		@pick="pick_value"
		@close="value_at = null"
	/>
	<SideMenu v-if="date_at" :anchor="date_at" @close="date_at = null">
		<ListMenu
			:groups="date_groups"
			:placeholder="__('Search')"
			:empty="__('This DocType has no date')"
			@pick="pick_date"
		/>
	</SideMenu>
</template>
