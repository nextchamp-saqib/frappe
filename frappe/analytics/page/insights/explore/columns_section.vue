<script setup>
// The panel's Columns, after Source (grammar S7, L1; choice 17 pick B). Not grouped, the result is
// a list: one item a column it shows, in its order (Alt+↑ and Alt+↓ move one; a date shown by its
// grain says the grain); a new column that only feeds another still has its item, after them,
// "not shown". Grouped, the section lists the new columns only: Group By and Values pick what
// shows. + ends with "Make a new column…"; grouped, it opens the kinds at once. A new column opens
// in its editor; removing one that something uses asks first, naming it (A4).
import { computed, inject, nextTick, onBeforeUnmount, ref, watchEffect } from "vue";
import { Button, Dialog } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import Item from "../builder_shell/item.vue";
import PickerPopover from "../builder_shell/picker_popover.vue";
import SaveColumnEditor from "./save_column_editor.vue";
import Section from "../builder_shell/section.vue";
import { fields_level, new_column_level } from "../builder_shell/levels.js";
import { field_icon } from "../builder_shell/use_field_picker.js";
import { hold_focus } from "../builder_shell/focus_back.js";
import { field_state } from "../builder_shell/named_fields.js";
import { use_named_fields } from "../builder_shell/use_named_fields.js";
import {
	PERIOD_UNITS,
	column_key,
	kind_of,
	new_columns,
	summary,
	users_of,
	without_column,
} from "./new_columns.js";
import { meta_now } from "./meta.js";
import { is_related_pick, related_group, related_pick } from "./related_pick.js";
import { INTERVALS, mode } from "./state.js";

const ex = inject("explore");
const step = computed(() => ex.step.value);
const is_list = computed(() => step.value && mode(step.value) === "rows");
// what the table shows: the step's own choice, else the columns the rows came with, else the
// source's default columns the list asks for; none while its fields are not read yet (T4: the
// panel never says what it does not have)
const shown = computed(() => {
	const s = step.value;
	if (!s) return [];
	if (s.columns) return s.columns;
	const got = ex.shown_rows.value?.columns;
	if (got?.length) return got.map((c) => c.name);
	if (s.source.type !== "DocType" || !meta_now(s.source.name)) return [];
	return ex.default_columns(ex.steps.value.indexOf(s));
});
const made = computed(() => new_columns(step.value));
const made_of = (name) => made.value.find((c) => c.fieldname === name)?.column || null;
// the step's values of related records: a column of this chart too, to save on its source
const related_made = computed(() => (step.value?.calculated || []).filter((c) => c.related));
const related_of = (name) => related_made.value.find((c) => c.fieldname === name) || null;
const field_of = (name) => ex.fields.value.find((f) => f.fieldname === name) || null;
// a column of a field the reader may not read is marked in red, to remove or change (I3; critic 7
// #2): the list's own columns, as a saved filter's or group's field is asked by name
const named = use_named_fields(
	() => step.value?.source,
	() => (is_list.value ? shown.value.filter((k) => !made_of(k)) : []),
	() => ex.fields.value
);
const refused = (name) =>
	!made_of(name) && Boolean(field_state(name, ex.fields.value, named.value).refused);
const label_of = (name) => {
	if (name === "name") return __("ID");
	if (name === "parent") return __(step.value?.source.parent_doctype || "Parent");
	return field_of(name)?.label || ex.label_of(ex.at.value, name);
};
const items = computed(() => {
	if (!step.value) return [];
	const mine = [...made.value, ...(ex.save_column ? related_made.value : [])].map(
		(c) => c.fieldname
	);
	if (!is_list.value) return mine.map((key) => ({ key, made: true }));
	const listed = shown.value.map((key) => ({ key, made: mine.includes(key) }));
	const rest = mine.filter((k) => !shown.value.includes(k));
	return [...listed, ...rest.map((key) => ({ key, made: true, hidden: true }))];
});
function icon_of(it) {
	if (related_of(it.key)) return "lucide-git-pull-request-arrow";
	const col = made_of(it.key);
	if (col && kind_of(col) === "period") return "lucide-calendar";
	if (col) return "lucide-square-function";
	return field_of(it.key) ? field_icon(field_of(it.key)) : "lucide-type";
}
function value_of(it) {
	if (it.hidden) return __("not shown");
	const r = related_of(it.key);
	if (r) return __("of related records");
	const col = made_of(it.key);
	return col ? summary(col, (n) => label_of(n), __) : "";
}
// a list says "The ID only" when the person took every other column away, not while it loads
const empty = computed(() =>
	!is_list.value
		? __("No columns of this chart's own: Group By and Values pick what shows")
		: step.value?.columns
		? __("The ID only")
		: ""
);

// -- the picker: { anchor, opener, index (-1 adds), current, root, edit? }
const open = ref(null);
// a list's fields not shown yet; a date goes on to its grain, as in Group By
function list_root(index) {
	const current = index >= 0 ? items.value[index]?.key : null;
	const level = fields_level(ex, {
		mode: "column",
		accept: (f) =>
			!f.each &&
			!f.related &&
			(index < 0 || f.fieldname === current || !shown.value.includes(f.fieldname)),
		placeholder: index < 0 ? __("Add a column…") : __("Show instead…"),
	});
	// a field shown already is listed and marked, as Group By's + marks one grouped; picked, its
	// item opens (critic 6 #18, #45)
	if (index < 0)
		for (const group of level.groups || [])
			for (const it of group.items)
				if (it.field && shown.value.includes(it.field.fieldname)) {
					it.hint = it.hint ? __("shown · {0}", [it.hint]) : __("shown");
					it.hint_always = true;
				}
	return level;
}
// once the + picker has closed, the item opens as a click on it opens it
function open_item(key) {
	const k = items.value.findIndex((it) => it.key === key);
	nextTick(() => {
		const el = section_el.value?.$el?.querySelector?.(`[data-focus-key="column:${key}"]`);
		if (el && k >= 0) edit(el, k);
	});
}
// Make a new column offers a value of related records too, which arrives as a column of the
// rows, not as a "Sum of" value (ticket 220, L3)
function with_related(level) {
	const related = related_group(ex, () => true);
	if (related)
		level.groups.push({
			...related,
			label: "",
			items: related.items.map((it) => ({ ...it, label: __("From related records…") })),
		});
	return level;
}
function add({ anchor, opener }) {
	if (!is_list.value)
		return (open.value = {
			anchor,
			opener,
			index: -1,
			current: [],
			root: with_related(new_column_level()),
		});
	open.value = { anchor, opener, index: -1, current: [], root: list_root(-1) };
}
// a value of related records is made where it is picked (Filters, Values, Group By): here it is
// named and saved on the source, for every chart. Its row opens on that step, as a new column's
// opens on its editor with its "Save on …" (one way to save a column; ticket 220, L2)
function saved_level(it) {
	const source = __(step.value?.source?.label || step.value?.source?.name || "");
	return {
		kind: "editor",
		title: __("Save on {0}", [source]),
		component: SaveColumnEditor,
		props: { fieldname: it.key, label: label_of(it.key) },
	};
}
function edit(el, k) {
	const it = items.value[k];
	if (related_of(it.key))
		return (open.value = {
			anchor: el,
			opener: el,
			index: k,
			current: [],
			root: saved_level(it),
		});
	// a column saved on the source opens in its editor too: Apply changes it in this chart only,
	// Save changes changes it for every chart (R271)
	const saved = !made_of(it.key) ? field_of(it.key) : null;
	if (saved?.saved_column && saved.column && !saved.column.related && kind_of(saved.column)) {
		const column = { ...saved.column, key: it.key, label: saved.label };
		return (open.value = {
			anchor: el,
			opener: el,
			index: k,
			current: [],
			root: new_column_level({ column }).editor(kind_of(column)),
			edit: column,
		});
	}
	const col = made_of(it.key);
	if (col && kind_of(col) !== "period") {
		const level = new_column_level({ column: col }).editor(kind_of(col));
		return (open.value = {
			anchor: el,
			opener: el,
			index: k,
			current: [],
			root: level,
			edit: col,
		});
	}
	// a field shown as it is, or a date by its grain, opens on its field (A1)
	const current = col
		? [col.period, INTERVALS.find((i) => SPEC_TO_SCREEN[col.interval] === i.value)?.value]
		: [it.key];
	open.value = {
		anchor: el,
		opener: el,
		index: k,
		current,
		root: list_root(k),
		depth: col ? 1 : 0,
	};
}
const SPEC_TO_SCREEN = {
	day: "Daily",
	week: "Weekly",
	month: "Monthly",
	quarter: "Quarterly",
	year: "Yearly",
};
const SCREEN_TO_SPEC = Object.fromEntries(Object.entries(SPEC_TO_SCREEN).map(([k, v]) => [v, k]));

function set_shown(cols) {
	step.value.columns = cols;
}
function place(name, k) {
	// a field already shown moves to where it was picked
	const cols = shown.value
		.map((c, i) => (i === k ? name : c))
		.filter((c, i) => c !== name || i === k);
	if (k < 0 || k >= shown.value.length) cols.push(name);
	set_shown(cols);
}
function picked({ item, value, path }) {
	const o = open.value;
	// a new column's editor: made, or changed in place
	if (value && kind_of(value)) {
		const key = ex.make_column(value);
		if (is_list.value && !o.edit && !shown.value.includes(key))
			set_shown([...shown.value, key]);
		return;
	}
	if (is_related_pick(path || [])) {
		const field = related_pick(path, value, step.value.calculated);
		const key = field && ex.take(field);
		if (key && is_list.value && !shown.value.includes(key)) set_shown([...shown.value, key]);
		return;
	}
	const row = [...(path || [])].reverse().find((p) => p.field);
	if (!row) return;
	const name = ex.take(row.field);
	const k = o.index >= 0 && o.index < shown.value.length ? o.index : -1;
	const unit = SCREEN_TO_SPEC[item?.key];
	const before = k >= 0 ? made_of(shown.value[k]) : null;
	if (o.index === -1 && !unit && shown.value.includes(name)) return open_item(name);
	if (!unit || unit === "day") {
		place(name, k);
		if (before && kind_of(before) === "period") drop_unused(before.key);
		return;
	}
	// a date by its grain: a column of its own, the date's first day of each period (spec part 1)
	const label = __("{0} of {1}", [__(PERIOD_UNITS[unit]), row.field.label]);
	const key =
		before && kind_of(before) === "period"
			? before.key
			: column_key(`${name}_${unit}`, new Set(ex.fields.value.map((f) => f.fieldname)));
	ex.make_column({ key, label, period: name, interval: unit });
	place(key, k);
}
// a date's period column that nothing shows or reads any more goes with its item
function drop_unused(key) {
	if (!shown.value.includes(key) && !users_of(step.value, key).length)
		Object.assign(step.value, without_column(step.value, key));
}
function move(k, delta) {
	const cols = [...shown.value];
	const to = k + delta;
	if (k >= cols.length || to < 0 || to >= cols.length) return;
	[cols[k], cols[to]] = [cols[to], cols[k]];
	set_shown(cols);
}

// one the reader may not read: the result's refusal offers to remove it (critic 8 #12)
watchEffect(() => {
	ex.refused_parts.columns = items.value.flatMap((it) =>
		refused(it.key) ? [{ label: label_of(it.key), remove: () => remove(it) }] : []
	);
});
onBeforeUnmount(() => delete ex.refused_parts.columns);

// -- remove: a shown field goes from the list; a new column goes, after what uses it is named
const asking = ref(null); // { key, users }
function remove(it) {
	// what a later step rests on it is named the same way as in this step (A4, critic 6 #9)
	const later = it.made ? ex.gone_with((s) => Object.assign(s, without_column(s, it.key))) : [];
	if (
		!it.made ||
		(made_of(it.key) &&
			kind_of(made_of(it.key)) === "period" &&
			!users_of(step.value, it.key).length &&
			!later.length)
	) {
		if (is_list.value) set_shown(shown.value.filter((x) => x !== it.key));
		if (it.made) drop(it.key);
		return;
	}
	const users = [...users_of(step.value, it.key, (n) => label_of(n), __), ...later];
	if (users.length) return (asking.value = { key: it.key, users, later: later.length > 0 });
	drop(it.key);
}
// removed after the dialog asked: the section's + takes the focus, as Group By's does (C-21)
const section_el = ref(null);
function drop_asked(key) {
	if (asking.value?.later) ex.asked();
	drop(key);
	hold_focus(() => section_el.value?.$el?.querySelector?.("[data-add]"));
}
function drop(key) {
	asking.value = null;
	const cols = step.value.columns;
	Object.assign(step.value, without_column(step.value, key));
	if (!cols) step.value.columns = null;
}
const asking_words = computed(() =>
	asking.value
		? __("Remove {0} and {1}?", [label_of(asking.value.key), asking.value.users.join(", ")])
		: ""
);
</script>

<template>
	<Section
		ref="section_el"
		:title="__('Columns')"
		:add_label="is_list ? __('Add a column') : __('Make a new column')"
		:adding="open?.index === -1"
		:count="items.length"
		:empty="empty"
		data-section-columns
		@add="add"
	>
		<template v-for="(it, k) in items" :key="it.key">
			<span
				v-if="it.hidden && !items[k - 1]?.hidden"
				class="pt-1 text-xs text-ink-gray-5"
				data-columns-sub
				>{{ __("This chart's columns") }}</span
			>
			<Item
				:icon="icon_of(it)"
				:label="label_of(it.key)"
				:value="value_of(it)"
				:broken="refused(it.key) ? __('You cannot read this field') : ''"
				:removable="!is_list || it.made || shown.length > 1"
				:active="open?.index === k"
				:focus_key="`column:${it.key}`"
				:data-row="`column:${it.key}`"
				@open="(el) => edit(el, k)"
				@remove="remove(it)"
				@move="(d) => is_list && !it.hidden && move(k, d)"
			/>
		</template>
	</Section>
	<!-- a new picker for each item: + handing over to an item's own (critic 6 #18) starts unsearched -->
	<PickerPopover
		v-if="open"
		:key="`${ex.fields.value.length ? 'ready' : 'loading'}:${open.index}`"
		:anchor="open.anchor"
		:opener="open.opener"
		width="anchor"
		:root="open.root"
		:current="open.current"
		:open_depth="open.depth || 0"
		@pick="picked"
		@close="open = null"
	/>
	<Dialog
		size="md"
		:open="Boolean(asking)"
		:title="__('Remove a column in use')"
		@update:open="(v) => v || (asking = null)"
	>
		<p class="text-p-base text-ink-gray-7" data-ask-remove>{{ asking_words }}</p>
		<template #actions>
			<div class="flex justify-end gap-2">
				<Button variant="outline" :label="__('Cancel')" @click="asking = null" />
				<Button
					variant="solid"
					theme="red"
					:label="__('Remove')"
					data-confirm-remove
					@click="drop_asked(asking.key)"
				/>
			</div>
		</template>
	</Dialog>
</template>
