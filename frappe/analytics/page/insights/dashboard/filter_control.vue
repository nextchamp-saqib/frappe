<script setup>
// A dashboard filter on the bar: "Company · Kaveri Traders", a Button that opens one picker
// (grammar D1, P1) on its value now (A1). A reader ticks one value or several in a checklist, as a
// Link's condition in Explore's Filters (P6): "Territory North India, West India". In Edit the same
// picker has two steps: its Value, and Where it applies: each card with the field the filter uses there, "Pick a
// field" where the person must choose (two fields link, or the link is dynamic), or "Not
// filtered". It stores what it always did: the cards it reaches (`applies_to`, none named means
// every card) and, for a filter on a record, the field of each DocType (`fields`, spec-next 9b).
// The × beside it removes it, always in view (N1).
import { computed, nextTick, ref, watch } from "vue";
import { Button, call } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import BarButton from "./bar_button.vue";
import { load_meta } from "../explore/meta.js";
import { TYPE_ICONS } from "../builder_shell/chart_options.js";
import { condition_level } from "../builder_shell/levels.js";
import { filter_summary, spoken } from "../builder_shell/item_summary.js";
import {
	ANY,
	NOT,
	filter_reaches,
	picked,
	tree_rows,
	value_words,
	values_of,
} from "./filter_pick.js";
import { BETWEEN, period_label, range_of } from "./periods.js";
import { field_said, is_record } from "./record_filters.js";

const props = defineProps({
	filter: { type: Object, required: true },
	// one value, several (a list), or null for any
	value: { type: [String, Array], default: null },
	editing: { type: Boolean, default: false },
	// the dashboard's chart cards: [{chart, fresh, title, sources: [{doctype, r, has}]}] (a card not
	// saved yet, `fresh`, is named by its key until Save), each source a
	// DocType the card reads whose meta is known: for a filter on a record `r`, as record_filters.js
	// `resolve` gives it; else `has`, whether it has the filter's field
	cards: { type: Array, default: () => [] },
});
const emit = defineEmits(["value", "applies_to", "remove", "field", "swap"]);

const name = computed(() => __(props.filter.label));
// a date filter holds two days, "2026-01-01..2026-03-31" (a dashboard's own date is its period,
// so + Filter offers no date; one saved before keeps working)
const is_date = computed(() => ["Date", "Datetime"].includes(props.filter.fieldtype));
// what the bar says: a period, or the values as an item says a list (I2): "North India, West
// India" and "+1" past the first two, kept apart so a cut name never hides it
const summary = computed(() =>
	is_date.value && props.value
		? { text: period_label(props.value, { __ }), more: 0 }
		: filter_summary(
				values_of(props.value).map((v) => titles.value[v] || __(v)),
				{ __ }
		  )
);
// a Link to a Dataset with a title column says its rows' titles, as its list does: "Delta
// Advisors", not "P07" (ticket 221, item 7)
const titled_dataset = computed(() =>
	props.filter.link_to === "Dataset" ? props.filter.of_dataset || props.filter.options : null
);
const titles = ref({});
watch(
	() => [titled_dataset.value, values_of(props.value).join("\u0000")],
	async ([dataset]) => {
		const keys = values_of(props.value).filter((k) => !(k in titles.value));
		if (!dataset || !keys.length) return;
		try {
			const found = await call("frappe.analytics.page.insights.api.dataset_titles", {
				dataset,
				keys,
			});
			titles.value = { ...titles.value, ...(found || {}) };
		} catch {
			// the keys stay: a chip says what it holds
		}
	},
	{ immediate: true }
);
const shown_value = computed(() =>
	is_date.value
		? summary.value.text
		: value_words(
				values_of(props.value).map((v) => titles.value[v] || v),
				__
		  )
);
const any_label = computed(() => __("Any {0}", [name.value]));

// a date's periods; else a checklist of the values, as Explore's Filters ask for a Link's or a
// Select's (P6), matched by "is" alone: the filter holds values, no way of matching
function values_level() {
	if (!is_date.value) {
		const level = condition_level({ ...props.filter, label: name.value }, { is_only: true });
		in_order(level.field);
		return { ...level, title: name.value, value: values_of(props.value) };
	}
	return {
		title: name.value,
		placeholder: __("Search {0}", [name.value]),
		noun: name.value,
		groups: [
			{
				label: "",
				items: [
					{ key: ANY, label: any_label.value },
					{
						key: BETWEEN,
						label: __("Between two days"),
						icon: "lucide-calendar-range",
						next: () => ({
							kind: "condition",
							title: __("Between two days"),
							field: { label: name.value, fieldtype: "Date" },
						}),
					},
				],
			},
		],
	};
}

// Where it applies: the cards by their titles, a second of one title told apart by its number
const titled = computed(() => {
	const seen = {};
	return props.cards.map((c) => {
		const t = c.title || __("Untitled chart");
		seen[t] = (seen[t] || 0) + 1;
		return { ...c, label: seen[t] > 1 ? `${t} (${seen[t]})` : t };
	});
});
const applied = computed(
	() =>
		new Set(
			props.cards
				.filter((c) => filter_reaches(props.filter, c.chart, c.fresh))
				.map((c) => c.chart)
		)
);
const target = computed(() => __(props.filter.options || props.filter.label));
// what the filter does to a card: its field there, a field to pick, or nothing
function said_of(card) {
	if (!applied.value.has(card.chart)) return { text: __("Not filtered"), reached: false };
	if (!card.sources.length) return { text: "", reached: true };
	if (!is_record(props.filter)) {
		const has = card.sources.some((x) => x.has);
		return has
			? { text: name.value, reached: true }
			: { text: __("No field {0}", [name.value]), reached: false, none: true };
	}
	const parts = card.sources.map((x) => ({
		doctype: x.doctype,
		text: x.r.field
			? field_said(x.r, __, { short: true })
			: x.r.how === "none"
			? ""
			: __("Pick a field"),
		pick: !x.r.field && x.r.how !== "none",
	}));
	if (parts.every((x) => !x.text))
		return { text: __("No field links to {0}", [target.value]), reached: false, none: true };
	// a hint gives way to the card's title, so the same field in each DocType is said as their
	// count; the card's own step names them
	const text =
		parts.length === 1
			? parts[0].text
			: parts.every((x) => x.text && x.text === parts[0].text)
			? __("In {0} DocTypes", [parts.length])
			: parts.map((x) => __("{0}: {1}", [__(x.doctype), x.text || __("none")])).join(" · ");
	return {
		text,
		reached: !parts.some((x) => x.pick),
		// a DocType of the card that has no field: the filter reaches the card in part (critic 8 FH3)
		part: parts.some((x) => !x.text),
		pick: parts.some((x) => x.pick),
	};
}
const where_text = computed(() => {
	if (!props.cards.length) return __("No cards yet");
	const said = titled.value.map(said_of);
	const picks = said.filter((x) => x.pick).length;
	if (picks)
		return picks === 1
			? __("Pick a field for 1 card")
			: __("Pick a field for {0} cards", [picks]);
	const reached = said.filter((x) => x.reached).length;
	const part = said.filter((x) => x.reached && x.part).length;
	if (part)
		return reached === props.cards.length
			? __("Every card, {0} in part", [part])
			: __("{0} of {1} cards, {2} in part", [reached, props.cards.length, part]);
	return reached === props.cards.length
		? __("Every card")
		: __("{0} of {1} cards", [reached, props.cards.length]);
});
function where_level() {
	return {
		title: __("Where {0} applies", [name.value]),
		placeholder: __("Search the cards…"),
		noun: __("card"),
		hints: "always",
		groups: [{ label: "", items: titled.value.map(where_row) }],
		empty: __("Add a chart first"),
	};
}
function where_row(card) {
	const said = said_of(card);
	return {
		key: card.chart,
		label: card.label,
		icon: TYPE_ICONS[card.chart_type] || TYPE_ICONS.Bar,
		hint: said.text,
		next: () => card_level(card, said),
	};
}
// one card: the fields that can hold the filter's value in each DocType it reads, and Not filtered
function card_level(card, said) {
	const on = applied.value.has(card.chart);
	const others = (doctype) =>
		titled.value
			.filter((c) => c.chart !== card.chart && c.sources.some((x) => x.doctype === doctype))
			.map((c) => c.label);
	const groups = is_record(props.filter)
		? card.sources.map((x) => {
				const shared = others(x.doctype);
				return {
					// a heading is one line: one other card by name, more by their count
					label:
						shared.length === 1
							? __("{0}, as on {1}", [__(x.doctype), shared[0]])
							: shared.length
							? __("{0}, as on {1} other cards", [__(x.doctype), shared.length])
							: card.sources.length > 1
							? __(x.doctype)
							: __("Fields that hold a {0}", [target.value]),
					items: x.r.candidates.map((c) => ({
						key: `${x.doctype}|${c.key}`,
						label: c.label,
						icon: c.dynamic ? "lucide-shuffle" : "lucide-link",
						doctype: x.doctype,
						field: c.field,
					})),
				};
		  })
		: [
				{
					label: "",
					items: [
						{
							key: "__field",
							label: name.value,
							icon: "lucide-link",
							disabled: said.none,
							title: said.none
								? __("{0} has no field {1}", [card.label, name.value])
								: "",
						},
					],
				},
		  ];
	const chosen = card.sources.find((x) => x.r?.field);
	const now = chosen?.r.candidates.find(
		(c) => JSON.stringify(c.field) === JSON.stringify(chosen.r.field)
	);
	return {
		title: card.label,
		placeholder: __("Search the fields…"),
		noun: __("field"),
		hints: "always",
		current: !on
			? NOT
			: is_record(props.filter)
			? now
				? `${chosen.doctype}|${now.key}`
				: null
			: "__field",
		groups: [
			...groups.filter((g) => g.items.length),
			{
				label: "",
				items: [
					{
						key: NOT,
						label: __("Not filtered"),
						hint: __("Shows every {0}", [target.value.toLowerCase()]),
						icon: "lucide-minus",
					},
				],
			},
		],
	};
}

// a record's values in a person's order (P4): a tree (Territory, Customer Group) as its tree, any
// other A to Z; a tree's list says so, a flat one needs no heading; a search keeps Desk's ranking
// of what was typed
function in_order(f) {
	// a Link to a Dataset: its keys, as its search gives them
	const doctype =
		props.filter.fieldtype === "Link" &&
		props.filter.link_to !== "Dataset" &&
		props.filter.options;
	if (!doctype || !f.search) return;
	const search = f.search;
	const rows = records_in_order(doctype);
	f.search = (txt = "") =>
		txt
			? search(txt)
			: rows.then((out) => {
					if (!out) return search("");
					f.failed = null;
					f.order = out.tree ? __("As the tree") : "";
					f.choices = out.rows;
			  });
	f.search("");
}
const PARENT = (doctype) => `parent_${doctype.toLowerCase().replace(/ /g, "_")}`;
const known_orders = {};
function records_in_order(doctype) {
	return (known_orders[doctype] ||= load_meta(doctype)
		.then((meta) =>
			meta?.is_tree
				? call("frappe.client.get_list", {
						doctype,
						fields: ["name", `${PARENT(doctype)} as parent`, "is_group"],
						order_by: "lft asc",
						limit_page_length: 500,
				  }).then((nodes = []) =>
						// a tree with no record under another (Company, mostly) is a list A to Z
						(nodes || []).some((n) => n.parent)
							? { tree: true, rows: tree_rows(nodes, __) }
							: {
									tree: false,
									rows: (nodes || [])
										.map((r) => ({ key: r.name, label: r.name }))
										.sort((a, b) => a.label.localeCompare(b.label)),
							  }
				  )
				: // its first records A to Z
				  call("frappe.client.get_list", {
						doctype,
						fields: ["name"],
						order_by: "name asc",
						limit_page_length: 100,
				  }).then((out) => ({
						tree: false,
						rows: (out || []).map((r) => ({ key: r.name, label: r.name })),
				  }))
		)
		.catch(() => null));
}

// a filter just added opens on its value, not on the menu of its settings (P1). Added by + Filter,
// its value is a step of + Filter's list (`fields`, given the value step, gives that list with this
// filter's row leading to it), so Back, ← or Backspace goes back to the fields (P1, P5)
const bar = ref(null);
let value_first = false;
let fields_first = null;
const from_fields = ref(null); // the row of + Filter's list this filter was picked by
// a filter + Filter just added, with no value yet: closed with nothing picked (Escape), it goes, so
// Escape changes nothing (A2)
let fresh = false;
function closed() {
	if (!fresh) return;
	fresh = false;
	if (!values_of(props.value).length) emit("remove");
}
defineExpose({
	open_value(fields = null, key = null) {
		fresh = Boolean(fields);
		value_first = true;
		fields_first = fields;
		from_fields.value = fields ? key : null;
		bar.value?.open();
		nextTick(() => nextTick(() => (from_fields.value = null)));
	},
});

function root() {
	if (value_first) {
		value_first = false;
		const fields = fields_first;
		fields_first = null;
		return fields ? fields(values_level) : values_level();
	}
	if (!props.editing) return values_level();
	return {
		title: name.value,
		placeholder: __("Change {0}…", [name.value]),
		hints: "always",
		// a menu of steps, not a choice: no row is marked
		current: "",
		groups: [
			{
				label: "",
				items: [
					{
						key: "value",
						label: __("Value"),
						icon: "lucide-filter",
						hint: shown_value.value || any_label.value,
						next: values_level,
					},
					{
						key: "where",
						label: __("Where it applies"),
						icon: "lucide-waypoints",
						hint: where_text.value,
						disabled: !props.cards.length,
						title: props.cards.length ? "" : __("Add a chart first"),
						next: where_level,
					},
				],
			},
		],
	};
}
// a pick in Where it applies goes back to its list of cards, for the next card (P1)
const back_to_where = ref(false);
const current = computed(() => {
	if (from_fields.value) return [from_fields.value];
	if (back_to_where.value) return ["where"];
	const now = !is_date.value ? "" : props.value ? BETWEEN : ANY;
	return props.editing ? ["value", now] : [now];
});
const open_depth = computed(() => (back_to_where.value || from_fields.value ? 1 : 0));
// the step a pick opens on: a date filter's two days
const step_value = computed(() => {
	if (!is_date.value) return null;
	const r = range_of(props.value);
	return { between: r?.from ? [r.from, r.to] : ["", ""] };
});

function set_card(chart, on) {
	const now = new Set(applied.value);
	if (on) now.add(chart);
	else now.delete(chart);
	const charts = props.cards.map((c) => c.chart).filter((c) => now.has(c));
	// every card is the same as none named: a card added later is reached too
	emit("applies_to", charts.length === props.cards.length ? null : charts);
}

function pick(event) {
	fresh = false;
	// another field of + Filter's list, back from this one's value: that filter in this one's place
	if (!event.path?.length && (event.item?.field || event.item?.record)) {
		emit("swap", event.item);
		return;
	}
	const out = picked(event);
	if (!out) return;
	if (!("where" in out)) {
		emit("value", out.value);
		return;
	}
	if (!out.on) set_card(out.where, false);
	else {
		if (out.field) emit("field", ...out.field);
		if (!applied.value.has(out.where)) set_card(out.where, true);
	}
	back_to_where.value = true;
	nextTick(() => {
		bar.value?.open();
		// the picker mounts on the next render, on Where it applies
		nextTick(() => (back_to_where.value = false));
	});
}
</script>

<template>
	<div class="flex items-center" :data-filter="filter.fieldname">
		<BarButton
			ref="bar"
			:root="root"
			:current="current"
			:value="step_value"
			:open_depth="open_depth"
			:width="editing ? 320 : undefined"
			icon="lucide-filter"
			:name="shown_value ? spoken(name, summary, __) : __('{0}: {1}', [name, any_label])"
			:class="editing ? 'rounded-r-none' : ''"
			@pick="pick"
			@close="closed"
		>
			<span class="text-ink-gray-5">{{ name }}</span>
			<span class="ml-1.5 max-w-[12rem] truncate">{{ summary.text || __("Any") }}</span>
			<span v-if="summary.more" class="ml-1 shrink-0 tabular-nums text-ink-gray-5"
				>+{{ summary.more }}</span
			>
		</BarButton>
		<Button
			v-if="editing"
			class="ml-px rounded-l-none"
			variant="subtle"
			icon="lucide-x"
			:tooltip="__('Remove the filter {0}', [name])"
			:aria-label="__('Remove the filter {0}', [name])"
			data-filter-remove
			@click="emit('remove')"
		/>
	</div>
</template>
