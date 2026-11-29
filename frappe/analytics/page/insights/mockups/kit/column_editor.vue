<script setup>
// The editor step of a new column (spec part 1): its name, the parts of its kind, and what it
// gives on a few rows. A field inside it (a date, a condition's field) is picked in a step of its
// own in the same popover: the step's head names it, and Back returns here (grammar P8).
import { computed, nextTick, onMounted, reactive, ref } from "vue";
import { Button, Select, TabButtons, TextInput } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import {
	KIND,
	OPS,
	compute,
	fields_level,
	is_date,
	is_number,
	is_text,
	problem,
	when_text,
} from "../columns.js";
import { ORDER_ROWS, SO } from "../sample_next.js";
import Condition from "./condition.vue";
import StepPicker from "./step_picker.vue";

const props = defineProps({
	// the step picker's level: its title and Back are this editor's while a field step is open
	level: { type: Object, required: true },
	column: { type: Object, required: true },
	// the other new columns, which this one may name
	columns: { type: Array, default: () => [] },
	is_new: { type: Boolean, default: true },
	// what rests on the column, said at the editor's foot: "Used by the grouping"
	note: { type: String, default: "" },
});
const emit = defineEmits(["done"]);

const draft = reactive(JSON.parse(JSON.stringify(props.column)));
const kind = computed(() => KIND[draft.kind]);
const others = computed(() => props.columns.filter((c) => c.key !== draft.key));
function field(p) {
	if (p === "today") return { label: __("Today"), icon: "lucide-calendar-check" };
	if (SO[p]) return SO[p];
	const c = others.value.find((x) => x.key === p);
	return c ? { label: c.label, icon: KIND[c.kind].icon } : null;
}

// ---- a field step inside the editor
const sub = ref(null);
const own_title = props.level.title;
function pick_field({
	title,
	accept,
	set,
	current = null,
	today = false,
	number = false,
	then = null,
	value = null,
	depth = 0,
}) {
	const extra = [];
	if (today) extra.push({ key: "today", label: __("Today"), icon: "lucide-calendar-check" });
	if (number) extra.push({ key: "number", label: __("A number"), icon: "lucide-hash" });
	sub.value = {
		root: fields_level({
			title,
			placeholder: __("Search the fields of Sales Order"),
			accept,
			then,
			columns: others.value,
			extra,
		}),
		current: current ? [current] : [],
		value,
		depth,
		set,
	};
	props.level.title = title;
	props.level.on_back = () => {
		close_sub();
		return true;
	};
}
function close_sub() {
	sub.value = null;
	props.level.title = own_title;
	props.level.on_back = null;
	nextTick(() => root.value?.querySelector("input")?.focus());
}
function on_sub_pick({ item, value, path }) {
	const it = path[path.length - 1] || item;
	sub.value.set(it.key, value);
	close_sub();
}

// ---- the kinds' parts
function add_path() {
	pick_field({
		title: __("Then try"),
		accept: (f) => f && f.fieldtype && !is_number(f) === !is_number(SO[draft.paths[0]] || f),
		set: (k) => draft.paths.push(k),
	});
}
const term_ops = Object.entries(OPS).map(([value, label]) => ({ value, label }));
function pick_term(t, k) {
	pick_field({
		title: k ? __("Then {0}", [OPS[t.op]]) : __("Start from"),
		accept: is_number,
		number: true,
		current: t.path,
		set: (key) => {
			if (key === "number") {
				delete t.path;
				t.number = "";
			} else {
				t.path = key;
				delete t.number;
			}
		},
	});
}
function pick_when(b) {
	pick_field({
		title: __("When"),
		accept: (f) => !!f,
		current: b.when?.path,
		value: b.when?.value,
		depth: b.when ? 1 : 0,
		then: (f) => ({ title: f.label, editor: "condition", field: f }),
		set: (key, value) => (b.when = { path: key, value }),
	});
}
const TAKE = [
	{ label: __("Whole text"), value: "whole" },
	{ label: __("First word"), value: "first_word" },
];
const CASE = [
	{ label: __("As is"), value: "as_is" },
	{ label: __("lower"), value: "lower" },
	{ label: __("UPPER"), value: "upper" },
];

// ---- what it gives, on four of the sample orders
const preview = computed(() =>
	ORDER_ROWS.slice(0, 4).map((r) => ({
		name: r.name.replace("SAL-ORD-2026-", "SO-"),
		// a sum the engine refuses (two currencies) shows nothing, not a wrong number
		value: draft.kind === "arith" && problem(draft) ? "" : compute(draft, r, others.value),
	}))
);
const wrong = computed(() => problem(draft));
const shown_wrong = ref(false);
function apply() {
	if (wrong.value) return (shown_wrong.value = true);
	emit("done", JSON.parse(JSON.stringify(draft)));
}

const root = ref(null);
onMounted(() => root.value?.querySelector("input")?.focus());
// a field inside the editor: the item's surface, a chevron for the step it opens
const FB =
	"flex h-7 min-w-0 items-center gap-2 rounded-4 bg-surface-gray-2 px-2 text-left text-base outline-none hover:bg-surface-gray-3 focus-visible:ring-2 focus-visible:ring-outline-gray-3";
const fmt = (v) => (typeof v === "number" ? v.toLocaleString("en-IN") : v);
</script>

<template>
	<div ref="root" class="flex flex-col" data-column-editor>
		<!-- a field step of the editor's own -->
		<StepPicker
			v-if="sub"
			:root="sub.root"
			:current="sub.current"
			:open_depth="sub.depth"
			:hints="false"
			@pick="on_sub_pick"
		>
			<template #editor="{ level: l, done }">
				<Condition :field="l.field" :value="sub.value" @done="done" />
			</template>
		</StepPicker>

		<template v-else>
			<div class="flex max-h-[20rem] flex-col gap-3 overflow-y-auto p-3">
				<label class="flex flex-col gap-1.5">
					<span class="text-xs text-ink-gray-5">{{ __("Name") }}</span>
					<TextInput
						v-model="draft.label"
						size="sm"
						:placeholder="__('Name the column')"
						@keydown.enter.prevent="apply"
					/>
				</label>

				<!-- days between two dates -->
				<template v-if="draft.kind === 'days'">
					<div class="flex flex-col gap-1.5">
						<span class="text-xs text-ink-gray-5">{{ __("From") }}</span>
						<button
							type="button"
							:class="FB"
							data-part="from"
							@click="
								pick_field({
									title: __('From'),
									accept: is_date,
									today: true,
									current: draft.from,
									set: (k) => (draft.from = k),
								})
							"
						>
							<span
								:class="field(draft.from)?.icon || 'lucide-calendar'"
								class="size-4 shrink-0 text-ink-gray-5"
							/>
							<span
								class="min-w-0 flex-1 truncate"
								:class="draft.from ? 'text-ink-gray-8' : 'text-ink-gray-4'"
								>{{ field(draft.from)?.label || __("Pick a date") }}</span
							>
							<span class="lucide-chevron-right size-4 shrink-0 text-ink-gray-4" />
						</button>
					</div>
					<div class="flex flex-col gap-1.5">
						<span class="text-xs text-ink-gray-5">{{ __("To") }}</span>
						<button
							type="button"
							:class="FB"
							data-part="to"
							@click="
								pick_field({
									title: __('To'),
									accept: is_date,
									today: true,
									current: draft.to,
									set: (k) => (draft.to = k),
								})
							"
						>
							<span
								:class="field(draft.to)?.icon || 'lucide-calendar'"
								class="size-4 shrink-0 text-ink-gray-5"
							/>
							<span
								class="min-w-0 flex-1 truncate"
								:class="draft.to ? 'text-ink-gray-8' : 'text-ink-gray-4'"
								>{{ field(draft.to)?.label || __("Pick a date") }}</span
							>
							<span class="lucide-chevron-right size-4 shrink-0 text-ink-gray-4" />
						</button>
					</div>
					<p class="text-sm text-ink-gray-5">
						{{ __("To less From, in days. Empty when either date is.") }}
					</p>
				</template>

				<!-- the first value that is set -->
				<template v-else-if="draft.kind === 'first'">
					<div class="flex flex-col gap-1.5">
						<span class="text-xs text-ink-gray-5">{{
							__("The first of these that is set")
						}}</span>
						<div
							v-for="(p, k) in draft.paths"
							:key="p + k"
							class="flex h-7 items-stretch rounded-4 bg-surface-gray-2"
						>
							<button
								type="button"
								:class="[FB, 'flex-1 !bg-transparent']"
								@click="
									pick_field({
										title: __('Field'),
										accept: (f) => !!f,
										current: p,
										set: (key) => (draft.paths[k] = key),
									})
								"
							>
								<span
									:class="field(p)?.icon"
									class="size-4 shrink-0 text-ink-gray-5"
								/>
								<span class="min-w-0 flex-1 truncate text-ink-gray-8">{{
									field(p)?.label
								}}</span>
							</button>
							<button
								type="button"
								class="grid w-7 place-items-center rounded-r-4 text-ink-gray-4 hover:bg-surface-gray-3 hover:text-ink-gray-7"
								:aria-label="__('Remove {0}', [field(p)?.label])"
								@click="draft.paths.splice(k, 1)"
							>
								<span class="lucide-x size-3.5" />
							</button>
						</div>
						<Button
							v-if="draft.paths.length < 5"
							class="self-start"
							size="sm"
							variant="ghost"
							icon-left="lucide-plus"
							:label="
								draft.paths.length ? __('Then another field') : __('Pick a field')
							"
							@click="add_path"
						/>
					</div>
					<label class="flex flex-col gap-1.5">
						<span class="text-xs text-ink-gray-5">{{ __("When none is set") }}</span>
						<TextInput
							v-model="draft.else"
							size="sm"
							:placeholder="__('Leave it empty')"
							@keydown.enter.prevent="apply"
						/>
					</label>
				</template>

				<!-- a label by conditions -->
				<template v-else-if="draft.kind === 'if'">
					<div
						v-for="(b, k) in draft.branches"
						:key="k"
						class="flex flex-col gap-1.5 rounded-4 border border-outline-gray-2 p-2"
						data-branch
					>
						<div class="flex h-5 items-center justify-between">
							<span class="text-xs text-ink-gray-5">{{
								k ? __("Else, when") : __("When")
							}}</span>
							<button
								v-if="draft.branches.length > 1"
								type="button"
								class="grid size-5 place-items-center rounded-3 text-ink-gray-4 hover:bg-surface-gray-2 hover:text-ink-gray-7"
								:aria-label="__('Remove this condition')"
								@click="draft.branches.splice(k, 1)"
							>
								<span class="lucide-x size-3.5" />
							</button>
						</div>
						<button type="button" :class="FB" data-part="when" @click="pick_when(b)">
							<span class="lucide-filter size-4 shrink-0 text-ink-gray-5" />
							<span
								class="min-w-0 flex-1 truncate"
								:class="b.when ? 'text-ink-gray-8' : 'text-ink-gray-4'"
								:title="when_text(b.when)"
								>{{ b.when ? when_text(b.when) : __("Pick a condition") }}</span
							>
							<span class="lucide-chevron-right size-4 shrink-0 text-ink-gray-4" />
						</button>
						<div class="flex items-center gap-2">
							<span class="w-8 shrink-0 text-sm text-ink-gray-5">{{
								__("then")
							}}</span>
							<TextInput
								v-model="b.then"
								class="flex-1"
								size="sm"
								:placeholder="__('Label')"
								@keydown.enter.prevent="apply"
							/>
						</div>
					</div>
					<Button
						class="self-start"
						size="sm"
						variant="ghost"
						icon-left="lucide-plus"
						:label="__('Another condition')"
						@click="draft.branches.push({ when: null, then: '' })"
					/>
					<label class="flex flex-col gap-1.5">
						<span class="text-xs text-ink-gray-5">{{ __("Otherwise") }}</span>
						<TextInput
							v-model="draft.else"
							size="sm"
							:placeholder="__('Leave it empty')"
							@keydown.enter.prevent="apply"
						/>
					</label>
				</template>

				<!-- arithmetic on each row -->
				<template v-else-if="draft.kind === 'arith'">
					<div class="flex flex-col gap-1.5">
						<span class="text-xs text-ink-gray-5">{{ __("Work out") }}</span>
						<div
							v-for="(t, k) in draft.terms"
							:key="k"
							class="flex items-center gap-1.5"
						>
							<Select
								v-if="k"
								v-model="t.op"
								class="w-14 shrink-0"
								size="sm"
								:options="term_ops"
							/>
							<span v-else class="w-14 shrink-0" />
							<div
								v-if="t.path !== undefined"
								class="flex h-7 min-w-0 flex-1 items-stretch rounded-4 bg-surface-gray-2"
							>
								<button
									type="button"
									:class="[FB, 'flex-1 !bg-transparent']"
									@click="pick_term(t, k)"
								>
									<span
										:class="field(t.path)?.icon || 'lucide-hash'"
										class="size-4 shrink-0 text-ink-gray-5"
									/>
									<span
										class="min-w-0 flex-1 truncate"
										:class="t.path ? 'text-ink-gray-8' : 'text-ink-gray-4'"
										:title="field(t.path)?.label"
										>{{ field(t.path)?.label || __("A number field") }}</span
									>
								</button>
								<button
									v-if="draft.terms.length > 2"
									type="button"
									class="grid w-7 place-items-center rounded-r-4 text-ink-gray-4 hover:bg-surface-gray-3"
									:aria-label="__('Remove this term')"
									@click="draft.terms.splice(k, 1)"
								>
									<span class="lucide-x size-3.5" />
								</button>
							</div>
							<div v-else class="flex min-w-0 flex-1 items-center gap-1">
								<TextInput
									v-model="t.number"
									class="min-w-0 flex-1"
									size="sm"
									type="number"
									:placeholder="__('A number')"
									@keydown.enter.prevent="apply"
								/>
								<Button
									size="sm"
									variant="ghost"
									icon="lucide-link"
									:tooltip="__('Use a field')"
									:aria-label="__('Use a field')"
									@click="pick_term(t, k)"
								/>
							</div>
						</div>
						<Button
							v-if="draft.terms.length < 6"
							class="self-start"
							size="sm"
							variant="ghost"
							icon-left="lucide-plus"
							:label="__('Another term')"
							@click="draft.terms.push({ op: '*', path: '' })"
						/>
						<p class="text-sm text-ink-gray-5">
							{{
								__(
									"Worked out left to right; × and ÷ by a number keep the currency."
								)
							}}
						</p>
					</div>
				</template>

				<!-- a word of a text -->
				<template v-else-if="draft.kind === 'text'">
					<div class="flex flex-col gap-1.5">
						<span class="text-xs text-ink-gray-5">{{ __("Of") }}</span>
						<button
							type="button"
							:class="FB"
							@click="
								pick_field({
									title: __('Of'),
									accept: is_text,
									current: draft.path,
									set: (k) => (draft.path = k),
								})
							"
						>
							<span
								:class="field(draft.path)?.icon || 'lucide-type'"
								class="size-4 shrink-0 text-ink-gray-5"
							/>
							<span
								class="min-w-0 flex-1 truncate"
								:class="draft.path ? 'text-ink-gray-8' : 'text-ink-gray-4'"
								>{{ field(draft.path)?.label || __("Pick a text field") }}</span
							>
							<span class="lucide-chevron-right size-4 shrink-0 text-ink-gray-4" />
						</button>
					</div>
					<div class="flex flex-col gap-1.5">
						<span class="text-xs text-ink-gray-5">{{ __("Take") }}</span>
						<TabButtons v-model="draft.take" :options="TAKE" fluid />
					</div>
					<div class="flex flex-col gap-1.5">
						<span class="text-xs text-ink-gray-5">{{ __("Letters") }}</span>
						<TabButtons v-model="draft.case" :options="CASE" fluid />
					</div>
				</template>

				<!-- what it gives -->
				<div
					class="flex flex-col gap-1 rounded-4 bg-surface-gray-1 px-2 py-1.5"
					data-preview
				>
					<span class="text-xs text-ink-gray-5">{{ __("On four orders") }}</span>
					<div
						v-for="p in preview"
						:key="p.name"
						class="flex h-5 items-center justify-between gap-3 text-sm"
					>
						<span class="shrink-0 text-ink-gray-5">{{ p.name }}</span>
						<span
							class="truncate tabular-nums"
							:class="p.value === '' ? 'italic text-ink-gray-4' : 'text-ink-gray-8'"
							>{{ p.value === "" ? __("empty") : fmt(p.value) }}</span
						>
					</div>
				</div>
			</div>
			<div class="flex items-center gap-2 border-t border-outline-gray-1 p-1.5">
				<span
					class="min-w-0 flex-1 px-1 text-sm"
					:class="shown_wrong && wrong ? 'text-ink-red-7' : 'text-ink-gray-5'"
					data-problem
				>
					{{ shown_wrong && wrong ? wrong : note }}
				</span>
				<Button
					size="sm"
					variant="solid"
					:label="is_new ? __('Add column') : __('Apply')"
					@click="apply"
				/>
			</div>
		</template>
	</div>
</template>
