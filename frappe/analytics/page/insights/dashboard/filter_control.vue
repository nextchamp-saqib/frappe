<script setup>
// A dashboard filter on the bar: "Company · Kaveri Traders", a Button that opens one picker
// (grammar D1, P1) on its value now (A1). A reader picks a value. In Edit the same picker has two
// steps: its Value, and Applies to, the cards it reaches (none named means every card whose
// source has the field); the × beside it removes it, always in view (N1).
import { computed, reactive } from "vue";
import { Button, call } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import BarButton from "./bar_button.vue";

const props = defineProps({
	filter: { type: Object, required: true },
	value: { type: String, default: null },
	editing: { type: Boolean, default: false },
	// the dashboard's chart cards: [{chart, title}]
	cards: { type: Array, default: () => [] },
});
const emit = defineEmits(["value", "applies_to", "remove"]);

const ANY = "__any";
const name = computed(() => __(props.filter.label));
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
	const rows = (list) => [{ label: "", items: [{ key: ANY, label: any_label.value }, ...list] }];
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
					level.groups = rows(
						(out || []).map((r) => ({
							key: r.value,
							label: r.label || r.value,
							hint: r.description && r.description !== r.value ? r.description : "",
						}))
					);
					level.loading = false;
				})
				.catch(() => {
					if (mine !== asked) return;
					level.loading = false;
					level.error = __("The values of {0} could not load.", [name.value]);
				});
		};
		level.search("");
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

// Applies to: the cards by their titles, a second of one title told apart by its number
const titled = computed(() => {
	const seen = {};
	return props.cards.map((c) => {
		const t = c.title || __("Untitled");
		seen[t] = (seen[t] || 0) + 1;
		return { ...c, label: seen[t] > 1 ? `${t} (${seen[t]})` : t };
	});
});
const applied = computed(() => {
	const named = props.filter.applies_to;
	return new Set(Array.isArray(named) ? named : props.cards.map((c) => c.chart));
});
const applies_text = computed(() =>
	applied.value.size === props.cards.length
		? __("Every card")
		: __("{0} of {1} cards", [applied.value.size, props.cards.length])
);

function root() {
	if (!props.editing) return values_level();
	return {
		title: name.value,
		placeholder: __("Change {0}…", [name.value]),
		hints: "always",
		groups: [
			{
				label: "",
				items: [
					{
						key: "value",
						label: __("Value"),
						icon: "lucide-filter",
						hint: props.value || any_label.value,
						next: values_level,
					},
					{
						key: "applies",
						label: __("Applies to"),
						icon: "lucide-layout-dashboard",
						hint: props.cards.length ? applies_text.value : __("No cards yet"),
						disabled: !props.cards.length,
						title: props.cards.length ? "" : __("Add a chart first"),
						next: () => ({
							kind: "condition",
							title: __("Applies to"),
							field: {
								label: __("cards"),
								fieldtype: "Select",
								choices: titled.value.map((c) => c.label),
							},
						}),
					},
				],
			},
		],
	};
}
const current = computed(() =>
	props.editing ? ["value", props.value || ANY] : [props.value || ANY]
);
const condition_value = computed(() =>
	titled.value.filter((c) => applied.value.has(c.chart)).map((c) => c.label)
);

function pick({ item, value, path }) {
	if (value !== undefined && path[0]?.key === "applies") {
		const labels = new Set(Array.isArray(value) ? value : value.values);
		const on = titled.value.filter((c) =>
			Array.isArray(value) ? labels.has(c.label) : !labels.has(c.label)
		);
		// every card is the same as none named: a card added later is reached too
		emit("applies_to", on.length === props.cards.length ? null : on.map((c) => c.chart));
		return;
	}
	if (!item) return;
	emit("value", item.key === ANY ? null : item.key);
}
</script>

<template>
	<div class="flex items-center" :data-filter="filter.fieldname">
		<BarButton
			:root="root"
			:current="current"
			:value="condition_value"
			:open_depth="0"
			:width="272"
			icon="lucide-filter"
			:name="__('{0}: {1}', [name, value || any_label])"
			:class="editing ? 'rounded-r-none' : ''"
			@pick="pick"
		>
			<span class="text-ink-gray-5">{{ name }}</span>
			<span class="ml-1.5 max-w-[12rem] truncate text-ink-gray-8">{{
				value || __("Any")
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
