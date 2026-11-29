<script setup>
// A dashboard filter on the bar: "Company · Kaveri Traders", a Button that opens one picker
// (grammar D1, P1) on its value now (A1). A reader picks a value. In Edit the same picker has two
// steps: its Value, and Where it applies: each card with the field the filter uses there, "Pick a
// field" where the person must choose (two fields link, or the link is dynamic), or "Not
// filtered". It stores what it always did: the cards it reaches (`applies_to`, none named means
// every card) and, for a filter on a record, the field of each DocType (`fields`, spec-next 9b).
// The × beside it removes it, always in view (N1).
import { computed, nextTick, reactive, ref } from "vue";
import { Button, call } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import BarButton from "./bar_button.vue";
import { BETWEEN, between_key, period_label, range_of } from "./periods.js";
import { field_said, is_record } from "./record_filters.js";

const props = defineProps({
	filter: { type: Object, required: true },
	value: { type: String, default: null },
	editing: { type: Boolean, default: false },
	// the dashboard's chart cards: [{chart, title, sources: [{doctype, r, has}]}], each source a
	// DocType the card reads whose meta is known: for a filter on a record `r`, as record_filters.js
	// `resolve` gives it; else `has`, whether it has the filter's field
	cards: { type: Array, default: () => [] },
});
const emit = defineEmits(["value", "applies_to", "remove", "field"]);

const ANY = "__any";
const name = computed(() => __(props.filter.label));
// a date filter holds two days, "2026-01-01..2026-03-31" (a dashboard's own date is its period,
// so + Filter offers no date; one saved before keeps working)
const is_date = computed(() => ["Date", "Datetime"].includes(props.filter.fieldtype));
const shown_value = computed(() =>
	is_date.value && props.value ? period_label(props.value, { __ }) : props.value
);
const any_label = computed(() => __("Any {0}", [name.value]));

// a Link's records as Desk's Link field finds them; a Select's options
function values_level() {
	const level = reactive({
		title: name.value,
		placeholder: __("Search {0}", [name.value]),
		noun: name.value,
		groups: [{ label: "", items: [{ key: ANY, label: any_label.value }] }],
		loading: props.filter.fieldtype === "Link",
	});
	// "Any" stands first, but not among what a search found: Enter takes the first match
	const rows = (list, txt = "") => [
		{ label: "", items: [...(txt ? [] : [{ key: ANY, label: any_label.value }]), ...list] },
	];
	if (props.filter.fieldtype === "Link") {
		// the records a search names, asked of the server as it is typed: a DocType can hold more
		// than any one list (step_picker calls a level's `search`, as condition_step does)
		let asked = 0;
		level.search = (txt = "") => {
			const mine = ++asked;
			return call("frappe.desk.search.search_link", {
				doctype: props.filter.options,
				txt,
				page_length: 50,
			})
				.then((out) => {
					if (mine !== asked) return;
					const found = (out || []).map((r) => ({
						key: r.value,
						label: r.label || r.value,
						hint: r.description && r.description !== r.value ? r.description : "",
					}));
					// a search keeps the server's best match first; the whole list reads A to Z
					if (!txt) found.sort((a, b) => a.label.localeCompare(b.label));
					level.groups = rows(found, txt);
					level.loading = false;
				})
				.catch(() => {
					if (mine !== asked) return;
					level.loading = false;
					level.error = __("The values of {0} could not load.", [name.value]);
				});
		};
		level.search("");
	} else if (is_date.value) {
		level.groups = rows([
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
		]);
	} else {
		level.groups = rows(
			String(props.filter.options || "")
				.split("\n")
				.map((o) => o.trim())
				.filter(Boolean)
				.map((o) => ({ key: o, label: __(o) }))
		);
	}
	return level;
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
const applied = computed(() => {
	const named = props.filter.applies_to;
	return new Set(Array.isArray(named) ? named : props.cards.map((c) => c.chart));
});
const target = computed(() => __(props.filter.options || props.filter.label));
const NOT = "__not";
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
	const text =
		parts.length === 1
			? parts[0].text
			: parts.map((x) => __("{0}: {1}", [__(x.doctype), x.text || __("none")])).join(" · ");
	return { text, reached: !parts.some((x) => x.pick), pick: parts.some((x) => x.pick) };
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
		icon: "lucide-chart-column",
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
					label: shared.length
						? __("{0}, as on {1}", [__(x.doctype), shared.join(", ")])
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

// a filter just added opens on its value, not on the menu of its settings (P1)
const bar = ref(null);
let value_first = false;
defineExpose({
	open_value() {
		value_first = true;
		bar.value?.open();
	},
});

function root() {
	if (value_first) {
		value_first = false;
		return values_level();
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
	if (back_to_where.value) return ["where"];
	const now = is_date.value && props.value ? BETWEEN : props.value || ANY;
	return props.editing ? ["value", now] : [now];
});
const open_depth = computed(() => (back_to_where.value ? 1 : 0));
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

function pick({ item, value, path }) {
	if (path?.[0]?.key === "where" && item && path.length === 3) {
		const chart = path[1].key;
		if (item.key === NOT) set_card(chart, false);
		else {
			if (item.doctype) emit("field", item.doctype, item.field ?? null);
			if (!applied.value.has(chart)) set_card(chart, true);
		}
		back_to_where.value = true;
		nextTick(() => {
			bar.value?.open();
			// the picker mounts on the next render, on Where it applies
			nextTick(() => (back_to_where.value = false));
		});
		return;
	}
	if (value?.between) {
		emit("value", between_key(value.between[0], value.between[1]));
		return;
	}
	if (!item || item.key === BETWEEN) return;
	emit("value", item.key === ANY ? null : item.key);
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
			:width="editing ? 320 : 272"
			icon="lucide-filter"
			:name="__('{0}: {1}', [name, shown_value || any_label])"
			:class="editing ? 'rounded-r-none' : ''"
			@pick="pick"
		>
			<span class="text-ink-gray-5">{{ name }}</span>
			<span class="ml-1.5 max-w-[12rem] truncate text-ink-gray-8">{{
				shown_value || __("Any")
			}}</span>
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
