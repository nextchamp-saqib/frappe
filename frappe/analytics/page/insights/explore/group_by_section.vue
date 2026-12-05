<script setup>
// The panel's Group By (grammar S1 to S3, I1, A1 to A3, P1 to P5): one item a group. + opens the
// step picker on the fields; a date goes on to its grain, a number of an earlier result to how it
// groups (each value, or in ranges); Related records at the foot bring a value of each record's
// related list as a new column. A click on an item opens it on its choice now: a date on its
// grain, with Back to its field.
import { computed, inject, nextTick, onBeforeUnmount, ref, watch, watchEffect } from "vue";
import { Button, Dialog } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";
import { useHost } from "@framework/ui/island";

import Item from "../builder_shell/item.vue";
import PickerPopover from "../builder_shell/picker_popover.vue";
import RangesEditor from "../builder_shell/ranges_editor.vue";
import Section from "../builder_shell/section.vue";
import StepsEditor from "../builder_shell/steps_editor.vue";
import { fields_level, nouns, related_level } from "../builder_shell/levels.js";
import { field_icon } from "../builder_shell/use_field_picker.js";
import { field_state } from "../builder_shell/named_fields.js";
import { use_named_fields } from "../builder_shell/use_named_fields.js";
import { hold_focus } from "../builder_shell/focus_back.js";
import {
	INTERVALS,
	is_numeric,
	numbers_without_group,
	one_per_row,
	range_words,
	ranges_column,
} from "./state.js";
import { order_words, orderable_groups, show_words } from "./order.js";
import { ranges_kind, site_number } from "./ranges.js";

const emit = defineEmits(["closed"]);
const num = site_number(useHost());
const ex = inject("explore");
const step = computed(() => ex.step.value);

const is_date = (f) => f && (f.is_date || ["Date", "Datetime"].includes(f.fieldtype));
// a number groups by each value, in steps or in ranges, a Check by Yes and No (levels.js
// grouping_level)
// what the result before was grouped by alone is a group a row: its own fields are offered
// (Customer › Territory), not it
const one_each = computed(() =>
	step.value?.source.type === "Result" ? one_per_row(ex.steps.value, ex.at.value) : new Set()
);
const groupable = (f) =>
	(f.can_group !== false || is_date(f) || is_numeric(f.fieldtype)) &&
	!f.via_related &&
	!one_each.value.has(f.fieldname);
// a saved group's field the pickers do not list is asked for by name, as a filter's (critic 6 #6)
const named = use_named_fields(
	() => step.value?.source,
	() => (step.value?.group || []).map((g) => g.field),
	() => ex.fields.value
);
const state_of = (name) => field_state(name, ex.fields.value, named.value);
const field_of = (name) => state_of(name).field || null;
// a field the reader may not read: marked in red with why, and removed or changed by the person
// (I3, T6; critic 7 #2)
const refused = (name) => Boolean(state_of(name).refused);
const label_of = (name) => field_of(name)?.label || ex.label_of(ex.at.value, name);
const ranges_of = (name) =>
	step.value?.calculated.find((c) => c.fieldname === name && c.ui?.ranges) || null;

function value_of(g) {
	if (g.interval) return __(INTERVALS.find((i) => i.value === g.interval)?.label || "");
	const c = ranges_of(g.field);
	// a Check grouped as it is falls in Yes and No: the item says so, as its picker did (critic 7 #34)
	if (!c) return field_of(g.field)?.fieldtype === "Check" ? __("Yes and No") : "";
	const words = ranges_value(c);
	// an amount of several currencies falls in a range by its own currency (critic 5 A-2)
	return (ex.in_each_currency?.value?.groups || []).includes(c.fieldname)
		? __("{0} in each currency", [words])
		: words;
}
function ranges_value(c) {
	const made = ranges_kind(c.ui.ranges, __, num);
	if (made.kind === "steps") return __("by {0}", [num(made.size)]);
	if (made.kind === "yes_no") return __("Yes and No");
	// a range keeps the name it was given ("No orders"), else says its ends
	return c.ui.ranges.map((r) => r[2] || range_words(r, __)).join(", ");
}
// the ranges the item being changed holds now, when the editor is for its field
function own_ranges(level) {
	const c = ranges_of(step.value.group[open.value?.index]?.field);
	return c && c.ui.of === level.field?.fieldname ? c : null;
}
function steps_of(level) {
	const c = own_ranges(level);
	const made = c ? ranges_kind(c.ui.ranges, __, num) : null;
	return made?.kind === "steps" ? made : null;
}
function icon_of(g) {
	if (ranges_of(g.field)) return "lucide-ruler";
	const f = field_of(g.field);
	return f ? field_icon(f) : "lucide-circle-alert";
}
// a group that keeps each currency's amounts apart is named by whose currency it is
const apart = (g) => Boolean(ex.is_apart?.(g.field));
// the groupings the product keeps amounts apart by are not items: the value says "in each
// currency" (S2). Each keeps its place in the step, for the items around it.
const shown_groups = computed(() =>
	(step.value?.group || [])
		.map((g, k) => ({ g, k }))
		.filter(({ g }) => !ex.hides_group(ex.at.value, g.field))
);
function name_of(g) {
	// what tells two such items apart, never cut: "Currency of Net Sales" (critic 7 #7)
	if (apart(g)) return ex.group_label(ex.at.value, g.field);
	const c = ranges_of(g.field);
	return c ? label_of(c.ui.of) : label_of(g.field);
}
function broken(g) {
	if (refused(g.field)) return __("You cannot read this field");
	if (field_of(g.field) || ranges_of(g.field) || state_of(g.field).waiting) return "";
	if (step.value?.source?.type === "Result") return __("No longer in the result");
	return __("Not a field of {0} any more", [__(step.value?.source?.name || "")]);
}
// one the reader may not read: the result's refusal offers to remove it (critic 8 #12)
watchEffect(() => {
	ex.refused_parts.group = (step.value?.group || []).flatMap((g, k) =>
		refused(g.field) ? [{ label: name_of(g), remove: () => remove(k) }] : []
	);
});
onBeforeUnmount(() => delete ex.refused_parts.group);

// -- the picker
const open = ref(null); // {anchor, opener, index (-1 adds), current, depth}
watch(open, (now, before) => before && !now && emit("closed"));
const root = computed(() => {
	if (!open.value) return null;
	const level = fields_level(ex, {
		mode: "group",
		accept: groupable,
		placeholder: __("Group by…"),
		// one date by its grain: another grouping holds it already
		grains: !step.value.group.some((g, k) => g.interval && k !== open.value.index),
	});
	if (ex.related.value?.length)
		level.groups.push({
			label: __("Related records"),
			items: [
				{
					key: "__related",
					label: __("A value of related records…"),
					icon: "lucide-git-branch",
					hint: String(ex.related.value.length),
					next: () => related_level(ex, groupable),
				},
			],
		});
	// a field grouped already is marked; picked again, it is that grouping, never a second (B-1)
	if (open.value.index === -1) mark_grouped(level);
	// the way to a second step (grammar S5): its own Group By opens under the line that names it
	if (ex.offers_next?.value && open.value.index === -1 && !level.loading)
		level.groups.push({
			label: __("The result"),
			items: [
				{
					key: "__again",
					label: __("Group the result again…"),
					icon: "lucide-corner-down-right",
					again: true,
				},
			],
		});
	return level;
});
// where a field is grouped already, by itself, by its grain or in ranges; -1 when it is not
const grouped_at = (name) =>
	step.value.group.findIndex((g) => (ranges_of(g.field)?.ui.of || g.field) === name);
function mark_grouped(level) {
	for (const group of level.groups)
		for (const it of group.items)
			if (it.field && grouped_at(it.field.fieldname) >= 0) {
				it.hint = it.hint ? __("grouped · {0}", [it.hint]) : __("grouped");
				it.hint_always = true;
			}
}
function add({ anchor, opener }) {
	open.value = { anchor, opener, index: -1, current: [], depth: 0 };
}
// once the + picker has closed, the item opens as a click on it opens it
function open_item(key, k) {
	nextTick(() => {
		const el = section_el.value?.$el?.querySelector?.(`[data-focus-key="${key}"]`);
		if (el) edit(el, k);
	});
}
function edit(el, k) {
	// U2: the field list at once, the field checked; its grain, steps or ranges are its next level
	const g = step.value.group[k];
	const c = ranges_of(g.field);
	const current = c
		? [c.ui.of, ranges_kind(c.ui.ranges, __, num).kind]
		: g.interval
		? [g.field, g.interval]
		: [g.field];
	open.value = { anchor: el, opener: el, index: k, current, depth: 0 };
}

function set_group(group) {
	step.value.group = group;
	// a sort on a column the result no longer has, a limit of a grouping that went
	step.value.sort = null;
	if (!group.length) step.value.limit = null;
	else step.value.compare = null;
}
function picked({ item, value, path }) {
	if (path[0]?.again) return ex.add_after("group");
	const row = [...path].reverse().find((p) => p.field);
	if (!row) return;
	let name = ex.take(row.field);
	const k = open.value.index >= 0 ? open.value.index : grouped_at(name);
	const before = k >= 0 ? step.value.group[k] : null;
	let g = { field: name };
	const last = path[path.length - 1];
	// a field grouped already, picked as it is from +, is that grouping: its own item opens on it,
	// its grain or ranges its next level (A1, critic 6 #18)
	if (open.value.index === -1 && k >= 0 && last === row && item?.key !== "ranges")
		return open_item(`group:${ex.at.value}:${k}`, k);
	if (is_date(row.field) && last !== row) g.interval = last.key;
	// a date grouped by its grain and picked again from + (which offers no second grain) keeps it
	else if (open.value.index < 0 && before?.interval && before.field === name)
		g.interval = before.interval;
	// a ranges column goes when its group is replaced; picked again, its ranges come back. A
	// Check's "Yes and No" is the field as it is; "Yes and No, named…" is ranges of its own names
	const ranges = value !== undefined && ["ranges", "steps"].includes(item?.key) ? value : null;
	if (ranges) {
		// a Check's two names are its Yes and No, not "in ranges" (critic 5 C-5)
		const check = row.field.fieldtype === "Check";
		const label = {
			ranges: __(check ? "{0}: Yes and No" : "{0} in ranges", [row.field.label]),
			steps: __("{0} in steps", [row.field.label]),
		}[item.key];
		const c = ranges_column(name, label, ranges, __);
		step.value.calculated = [
			...step.value.calculated.filter((x) => x.fieldname !== c.fieldname),
			c,
		];
		g = { field: c.fieldname };
	}
	const group = [...step.value.group];
	if (k >= 0) group[k] = g;
	else group.push(g);
	// a grouping changed asks first when a later step rests on it, as a removal does (A4, critic 6 #9)
	if (before && before.field !== g.field) {
		const gone = ex.gone_with((s) => (s.group = group));
		if (gone.length) return (asking.value = { k, gone, group, before });
	}
	change_group(group, before, g);
}
function change_group(group, before, g) {
	set_group(group);
	if (before && before.field !== g.field) drop_ranges(before.field);
}
function drop_ranges(field) {
	const c = ranges_of(field);
	if (c && !step.value.group.some((x) => x.field === c.fieldname))
		step.value.calculated = step.value.calculated.filter((x) => x !== c);
}
// a grouping a later step rests on goes with what rests on it, asked first (A4, critic 4 F-2)
const asking = ref(null); // { k, gone }
function remove(k) {
	const gone = ex.gone_with((s) => {
		s.group = s.group.filter((_, i) => i !== k);
	});
	if (gone.length) return (asking.value = { k, gone });
	drop(k);
}
function confirm_remove() {
	const { k, group, before } = asking.value;
	asking.value = null;
	ex.asked();
	if (group) return change_group(group, before, group[k]);
	drop(k);
	focus_add();
}
// the dialog gives the focus back to the × of an item that is gone, once its close animation
// ends and it unmounts, and the panel is drawn again for a step with no grouping: then the
// section's + takes it
// (the page is in a shadow root: the section's own element, not `document`, finds it)
const section_el = ref(null);
const focus_add = () => hold_focus(() => section_el.value?.$el?.querySelector?.("[data-add]"));
// and what goes with it in this step: its order and how many show (critic 5 A-15), as the Order
// section's items say them
function goes_here(k) {
	const s = step.value;
	const left = s.group.filter((_, i) => i !== k);
	const labels = ex.labels.value;
	const parts = {
		groups: orderable_groups(
			s,
			(f) => ex.group_label(ex.at.value, f),
			(f) => ex.fields.value.find((x) => x.fieldname === f)
		),
		labels,
		names: labels.map((l, i) => [l, ex.value_keys.value[i]]),
	};
	const out = [];
	if (s.sort?.by || (s.limit && !left.length))
		out.push(__("the order {0}", [order_words(s, parts, __)]));
	if (s.limit && !left.length) out.push(__("Show {0}", [show_words(s, parts, __)]));
	return out;
}
const asking_words = computed(() => {
	if (!asking.value) return "";
	const { k, gone, group, before } = asking.value;
	if (group)
		return __("Change {0} to {1}, and remove {2}?", [
			ex.label_of(ex.at.value, before.field),
			ex.label_of(ex.at.value, group[k].field),
			gone.join(", "),
		]);
	const all = [
		ex.label_of(ex.at.value, step.value.group[asking.value.k]?.field),
		...asking.value.gone,
		...goes_here(asking.value.k),
	];
	return __("Remove {0} and {1}?", [all.slice(0, -1).join(", "), all[all.length - 1]]);
});
function drop(k) {
	const g = step.value.group[k];
	// a later step's Count stays when its group goes: it counts the result's rows
	const kept = numbers_without_group(step.value);
	if (kept) step.value.numbers = kept;
	set_group(step.value.group.filter((_, i) => i !== k));
	drop_ranges(g.field);
}
function move(k, delta) {
	const group = [...step.value.group];
	const to = k + delta;
	if (to < 0 || to >= group.length) return;
	[group[k], group[to]] = [group[to], group[k]];
	set_group(group);
}
// with values and no group the result is one row of those values, not a row per record
const empty_words = computed(() => {
	if (step.value?.source?.type === "Result")
		return step.value.numbers.length
			? __("Not grouped again: each value over the whole result")
			: __("Not grouped again: the result's rows as they are");
	return step.value?.numbers.length
		? __("Not grouped: each value over all {0}", [nouns(step.value.source).many])
		: __("Not grouped: one row per {0}", [nouns(step.value?.source).one]);
});
defineExpose({ add_group: (el) => add({ anchor: el, opener: el }) });
</script>

<template>
	<Section
		ref="section_el"
		:title="__('Group By')"
		:add_label="__('Add a grouping')"
		:adding="open?.index === -1"
		:count="shown_groups.length"
		:empty="empty_words"
		data-section-group
		@add="add"
	>
		<Item
			v-for="{ g, k } in shown_groups"
			:key="k"
			:icon="icon_of(g)"
			:label="name_of(g)"
			:value="value_of(g)"
			:broken="broken(g)"
			:active="open?.index === k"
			:focus_key="`group:${ex.at.value}:${k}`"
			:data-row="`group:${g.field}`"
			@open="(el) => edit(el, k)"
			@remove="remove(k)"
			@move="(d) => move(k, d)"
		/>
	</Section>
	<!-- a new picker for each item: + handing over to an item's own (critic 6 #18) starts unsearched -->
	<PickerPopover
		v-if="open && root"
		:key="`${ex.fields.value.length ? 'ready' : 'loading'}:${open.index}`"
		:anchor="open.anchor"
		:opener="open.opener"
		width="anchor"
		:root="root"
		:current="open.current"
		:open_depth="open.depth"
		@pick="picked"
		@close="open = null"
	>
		<template #editor="{ level, done }">
			<RangesEditor
				v-if="level.editor === 'ranges'"
				:ranges="own_ranges(level)?.ui.ranges || level.ranges || []"
				:check="level.field?.fieldtype === 'Check'"
				:num="num"
				:spread="level.field ? () => ex.spread(level.field.fieldname) : null"
				:done="done"
			/>
			<StepsEditor
				v-else-if="level.editor === 'steps'"
				:steps="steps_of(level)"
				:done="done"
			/>
		</template>
	</PickerPopover>
	<Dialog
		size="md"
		:open="Boolean(asking)"
		:title="asking?.group ? __('Change a grouping in use') : __('Remove a grouping in use')"
		@update:open="(v) => v || (asking = null)"
	>
		<p class="text-p-base text-ink-gray-7" data-ask-remove>{{ asking_words }}</p>
		<template #actions>
			<div class="flex justify-end gap-2">
				<Button variant="outline" :label="__('Cancel')" @click="asking = null" />
				<Button
					variant="solid"
					theme="red"
					:label="asking?.group ? __('Change') : __('Remove')"
					data-confirm-remove
					@click="confirm_remove"
				/>
			</div>
		</template>
	</Dialog>
</template>
