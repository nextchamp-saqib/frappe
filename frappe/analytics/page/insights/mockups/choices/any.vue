<script setup>
// Choice 11: "any of these" in Filters (spec part 2), on UR14: Kaveri Traders' invoices that are
// overdue, or that owe more than a lakh. The count is worked out from the filters as they stand,
// over the sample's invoices of both companies, so a filter joined the wrong way shows.
//   A  a framed group, "Any of these", started from a filter's "Or…"
//   B  one switch for the section: all of these, or any of these
//   C  "and" or "or" between each two rows
import { computed, nextTick, reactive, ref } from "vue";
import { Button, TabButtons } from "frappe-ui";
import { NumberCard } from "frappe-ui/charts";
import { translate as __ } from "@framework/ui/utils";

import { filter_root } from "../levels.js";
import { SALES_INVOICE_FIELDS } from "../sample.js";
import Condition from "../kit/condition.vue";
import Frame from "../kit/frame.vue";
import ItemRow from "../kit/item_row.vue";
import PickerPopover from "../kit/picker_popover.vue";
import Section from "../kit/section.vue";

const props = defineProps({ idea: { type: String, required: true } });

const F = Object.fromEntries(SALES_INVOICE_FIELDS.map((x) => [x.fieldname, x]));
let id = 1;
const leaf = (field, value) => ({ id: id++, field, value });
const company = leaf(F.company, ["Kaveri Traders"]);
const overdue = leaf(F.status, ["Overdue"]);
const owing = leaf(F.outstanding_amount, { op: ">", value: "100000" });

// A: a list of filters and groups; B: a list and a mode; C: a list and the word after each row
const state = reactive(
	props.idea === "A"
		? { items: [company, { id: id++, any: [overdue, owing] }] }
		: props.idea === "B"
		? { items: [company, overdue, owing], mode: "any" }
		: { items: [company, overdue, owing], joins: ["and", "or"] }
);

// ---- the count: the sample's invoices, by company and by the two conditions UR14 names
// [company, overdue, owing more than a lakh, invoices]
const CELLS = [
	["Kaveri Traders", true, true, 16],
	["Kaveri Traders", true, false, 45],
	["Kaveri Traders", false, true, 36],
	["Kaveri Traders", false, false, 1591],
	["Harbor Supply", true, true, 1],
	["Harbor Supply", true, false, 8],
	["Harbor Supply", false, true, 3],
	["Harbor Supply", false, false, 731],
];
function holds(it, [co, od, ow]) {
	const v = it.value;
	const list = Array.isArray(v) ? v : v?.values;
	const not = !!v?.not;
	let r = true;
	if (it.field.fieldname === "company") r = !list?.length || list.includes(co);
	else if (it.field.fieldname === "status")
		r = !list?.length || (list.includes("Overdue") ? od : !od);
	else if (it.field.fieldname === "outstanding_amount")
		r = [">", ">="].includes(v?.op) ? (Number(v.value) <= 100000 ? ow : false) : !ow;
	return not ? !r : r;
}
const test = (it, cell) => (it.any ? it.any.some((x) => test(x, cell)) : holds(it, cell));
function passes(cell) {
	if (props.idea === "A") return state.items.every((it) => test(it, cell));
	if (props.idea === "B")
		return (
			state.items.length === 0 ||
			(state.mode === "any"
				? state.items.some((it) => holds(it, cell))
				: state.items.every((it) => holds(it, cell)))
		);
	// C: "and" binds first: the rows joined by "or" make one group
	return runs.value.every((run) => run.some((it) => holds(it, cell)));
}
const count = computed(() => CELLS.filter(passes).reduce((n, c) => n + c[3], 0));
const others = computed(() =>
	CELLS.filter((c) => c[0] !== "Kaveri Traders" && passes(c)).reduce((n, c) => n + c[3], 0)
);

// C: runs of rows joined by "or"
const runs = computed(() => {
	const out = [];
	state.items.forEach((it, k) => {
		if (k && state.joins?.[k - 1] === "or") out[out.length - 1].push(it);
		else out.push([it]);
	});
	return out;
});

// ---- words
const OP = {
	">": __("more than"),
	">=": __("at least"),
	"<": __("less than"),
	"<=": __("at most"),
	"=": __("equals"),
	"!=": __("is not"),
};
const amount = (n) =>
	Number(n) >= 1e5 ? __("{0} L", [Number(n) / 1e5]) : Number(n).toLocaleString("en-IN");
function value_text(it) {
	const v = it.value;
	if (Array.isArray(v))
		return v.length > 2 ? __("{0}, {1} +{2}", [v[0], v[1], v.length - 2]) : v.join(", ");
	if (v?.not) return __("not {0}", [v.values.join(", ")]);
	if (v?.op)
		return v.op === "between"
			? __("between {0} and {1}", [
					Number(v.value).toLocaleString("en-IN"),
					Number(v.to).toLocaleString("en-IN"),
			  ])
			: `${OP[v.op]} ${amount(v.value)}`;
	return String(v ?? "");
}

// ---- the picker: { anchor, list (the array the item is in), item?, depth, current, value }
const open = ref(null);
function show(anchor, list, item = null) {
	if (open.value?.anchor === anchor) return (open.value = null);
	open.value = {
		anchor,
		list,
		item,
		root: filter_root(),
		current: item ? [item.field.fieldname] : [],
		depth: item ? 1 : 0,
		value: item?.value ?? null,
	};
}
function on_pick({ value, path }) {
	const o = open.value;
	const field = path[path.length - 1].field || F[path[path.length - 1].key];
	if (o.item) Object.assign(o.item, { field, value });
	else {
		o.list.push(leaf(field, value));
		if (props.idea === "C" && state.items.length > 1) state.joins.push("and");
	}
}
// A: "Or…" in a condition: apply it, wrap it with a new condition in a group, and open the add
const root = ref(null);
function on_or(value, done) {
	const o = open.value;
	done(value);
	const it = o.item || o.list[o.list.length - 1];
	let group = state.items.find((g) => g.any?.includes(it));
	if (!group) {
		group = { id: id++, any: [it] };
		state.items.splice(state.items.indexOf(it), 1, group);
	}
	nextTick(() => {
		const add = root.value?.querySelector(`[data-any-add="${group.id}"]`);
		if (add) show(add, group.any);
	});
}
// a group of one is a plain filter again (F1), also when "Or…" was left with nothing added
function tidy() {
	for (const [k, g] of state.items.entries())
		if (g.any && g.any.length < 2) state.items.splice(k, 1, ...g.any);
}
function close() {
	open.value = null;
	tidy();
}
function remove(list, it) {
	list.splice(list.indexOf(it), 1);
	tidy();
	if (props.idea === "C")
		state.joins = state.joins.slice(0, Math.max(0, state.items.length - 1));
}
function ungroup(g) {
	state.items.splice(state.items.indexOf(g), 1, ...g.any);
}
const MODES = [
	{ label: __("All of these"), value: "all" },
	{ label: __("Any of these"), value: "any" },
];
const words = (it) =>
	Array.isArray(it.value)
		? __("{0} is {1}", [it.field.label, value_text(it)])
		: `${it.field.label} ${value_text(it)}`;
const sentence = computed(() => {
	if (props.idea === "B")
		return state.items.map(words).join(state.mode === "any" ? __(", or ") : __(", and "));
	const part = (it) => (it.any ? "(" + it.any.map(part).join(__(" or ")) + ")" : words(it));
	if (props.idea === "A") return state.items.map(part).join(__(" and "));
	return runs.value
		.map((r) => (r.length > 1 ? "(" + r.map(part).join(__(" or ")) + ")" : part(r[0])))
		.join(__(" and "));
});
</script>

<template>
	<div ref="root">
		<Frame :height="460" :result_width="380">
			<template #result>
				<div class="flex h-full flex-col gap-3 p-4">
					<NumberCard
						:title="__('Invoices')"
						:value="count"
						:format="(v) => v.toLocaleString('en-IN')"
					/>
					<p class="text-p-sm text-ink-gray-6">{{ sentence }}</p>
					<p v-if="others" class="text-p-sm text-ink-amber-7" data-others>
						{{
							__(
								"{0} of these are Harbor Supply's: the Company filter no longer holds for them.",
								[others.toLocaleString("en-IN")]
							)
						}}
					</p>
					<p class="mt-auto text-xs text-ink-gray-5">
						{{
							__(
								"Worked out for Company, Status and Outstanding Amount on the sample's 2,431 invoices."
							)
						}}
					</p>
				</div>
			</template>

			<Section :title="__('Source')" add="none">
				<ItemRow
					icon="lucide-file-text"
					:label="__('Sales Invoice')"
					:value="__('2,431 rows')"
					:removable="false"
				/>
			</Section>

			<Section
				:title="__('Filters')"
				:adding="open && !open.item && open.list === state.items"
				@add="(el) => show(el, state.items)"
			>
				<!-- B: one switch for the whole section -->
				<TabButtons
					v-if="idea === 'B'"
					v-model="state.mode"
					:options="MODES"
					fluid
					data-mode
				/>

				<template v-for="(it, k) in state.items" :key="it.id">
					<!-- A: beside a group, "and" is said, so two frames do not read as one -->
					<span
						v-if="idea === 'A' && k && (it.any || state.items[k - 1].any)"
						class="pl-2 text-xs text-ink-gray-5"
						>{{ __("and") }}</span
					>
					<!-- A: a group -->
					<div
						v-if="it.any"
						class="flex flex-col gap-1.5 rounded-5 border border-outline-gray-2 p-1.5"
						data-any
					>
						<div class="flex h-6 items-center gap-1 pl-1">
							<span class="lucide-split size-4 text-ink-gray-5" />
							<span class="flex-1 text-sm font-medium text-ink-gray-8">{{
								__("Any of these")
							}}</span>
							<Button
								size="sm"
								variant="ghost"
								icon="lucide-ungroup"
								:tooltip="__('Ungroup: each must hold')"
								:aria-label="__('Ungroup')"
								@click="ungroup(it)"
							/>
						</div>
						<template v-for="(c, ck) in it.any" :key="c.id">
							<span v-if="ck" class="pl-2 text-xs text-ink-gray-5">{{
								__("or")
							}}</span>
							<ItemRow
								:icon="c.field.icon"
								:label="c.field.label"
								:value="value_text(c)"
								:active="open?.item === c"
								@open="(el) => show(el, it.any, c)"
								@remove="remove(it.any, c)"
							/>
						</template>
						<button
							type="button"
							class="flex h-7 items-center gap-1.5 rounded-4 px-2 text-base text-ink-gray-5 outline-none hover:bg-surface-gray-2 hover:text-ink-gray-8 focus-visible:ring-2 focus-visible:ring-outline-gray-3"
							:class="
								open && !open.item && open.list === it.any
									? 'bg-surface-gray-2 text-ink-gray-8'
									: ''
							"
							:data-any-add="it.id"
							@click="show($event.currentTarget, it.any)"
						>
							<span class="lucide-plus size-4" />{{ __("Or another condition") }}
						</button>
					</div>

					<!-- C: the rows a run of "or" joins are bracketed by a line -->
					<template v-else-if="idea === 'C'">
						<div
							:class="
								(k && state.joins[k - 1] === 'or') || state.joins[k] === 'or'
									? 'border-l-2 border-outline-gray-3 pl-2'
									: ''
							"
							class="-my-0.5 py-0.5"
						>
							<ItemRow
								:icon="it.field.icon"
								:label="it.field.label"
								:value="value_text(it)"
								:active="open?.item === it"
								@open="(el) => show(el, state.items, it)"
								@remove="remove(state.items, it)"
							/>
						</div>
						<div
							v-if="k < state.items.length - 1"
							class="-my-0.5 py-0.5"
							:class="
								state.joins[k] === 'or'
									? 'border-l-2 border-outline-gray-3 pl-2'
									: ''
							"
						>
							<button
								type="button"
								class="h-5 rounded-3 px-1.5 text-xs text-ink-gray-6 outline-none hover:bg-surface-gray-3 focus-visible:ring-2 focus-visible:ring-outline-gray-3"
								:class="
									state.joins[k] === 'or'
										? 'bg-surface-gray-3 font-medium text-ink-gray-8'
										: 'bg-surface-gray-1'
								"
								:aria-label="
									__('Join with {0}; click for {1}', [
										state.joins[k],
										state.joins[k] === 'or' ? 'and' : 'or',
									])
								"
								data-join
								@click="state.joins[k] = state.joins[k] === 'or' ? 'and' : 'or'"
							>
								{{ state.joins[k] === "or" ? __("or") : __("and") }}
							</button>
						</div>
					</template>

					<ItemRow
						v-else
						:icon="it.field.icon"
						:label="it.field.label"
						:value="value_text(it)"
						:active="open?.item === it"
						@open="(el) => show(el, state.items, it)"
						@remove="remove(state.items, it)"
					/>
				</template>
				<p v-if="!state.items.length" class="text-sm text-ink-gray-5">
					{{ __("All invoices") }}
				</p>
			</Section>

			<Section :title="__('Values')">
				<ItemRow icon="lucide-hash" :label="__('Count')" :removable="false" />
			</Section>

			<PickerPopover
				v-if="open"
				:key="open.anchor && (open.item?.id || 'new') + String(open.list.length)"
				:anchor="open.anchor"
				:root="open.root"
				:current="open.current"
				:value="open.value"
				:open_depth="open.depth"
				@pick="on_pick"
				@close="close"
			>
				<template #editor="{ level, done }">
					<Condition
						:field="level.field"
						:value="open.value"
						:or="idea === 'A'"
						@done="done"
						@or="(v) => on_or(v, done)"
					/>
				</template>
			</PickerPopover>
		</Frame>
	</div>
</template>
