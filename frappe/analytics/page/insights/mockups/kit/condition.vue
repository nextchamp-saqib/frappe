<script setup>
// The last step of a filter: how the field is matched. It opens on the filter's current value.
// A list of choices (Select, Link) is a checklist with search; a date is a list of periods, a
// pick applies it; a number is an operator and a value. "Apply" (or Enter) ends it.
import { computed, onMounted, ref } from "vue";
import { Button, Checkbox, ItemListRow, Select, TabButtons, TextInput } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import { PERIODS } from "../sample.js";

const props = defineProps({
	field: { type: Object, required: true },
	// the current value: a list of choices, a period, or { op, value }
	value: { default: null },
	// "Or…" at the foot: the filter is applied and joined by "or" to the next (ticket 84, choice 11)
	or: { type: Boolean, default: false },
});
const emit = defineEmits(["done", "or"]);

const LINK_VALUES = {
	Customer: [
		"Agra Builders",
		"Balaji Construction Co",
		"Goa Marine Contractors",
		"Jaipur Timber Works",
		"Konark Facility Services",
		"Metro Build Supplies",
		"Northern Railway Works",
		"Om Electricals & Hardware",
		"Orchid Hospitality Group",
		"Sunrise Cables",
	],
	Territory: ["North India", "South India", "West India", "Rest Of The World", "United States"],
	Company: ["Kaveri Traders", "Harbor Supply"],
	"Customer Group": ["Commercial", "Government", "Individual", "Non Profit"],
};

const kind = computed(() => {
	const t = props.field.fieldtype;
	if (t === "Date" || t === "Datetime") return "date";
	if (["Currency", "Float", "Int"].includes(t)) return "number";
	return "list";
});
const choices = computed(() => props.field.choices || LINK_VALUES[props.field.options] || []);

// list
// a list is kept or left out: [..] or { not: true, values: [..] }
const list_value = Array.isArray(props.value) ? props.value : props.value?.values || [];
const picked = ref(new Set(list_value));
const negate = ref(props.value?.not ? "not" : "is");
const IS = [
	{ label: __("is"), value: "is" },
	{ label: __("is not"), value: "not" },
];
const search = ref("");
const listed = computed(() =>
	choices.value.filter((c) => c.toLowerCase().includes(search.value.trim().toLowerCase()))
);
function toggle(c) {
	const s = new Set(picked.value);
	s.has(c) ? s.delete(c) : s.add(c);
	picked.value = s;
}

// number
const OPS = [
	{ label: __("equals"), value: "=" },
	{ label: __("is not"), value: "!=" },
	{ label: __("more than"), value: ">" },
	{ label: __("at least"), value: ">=" },
	{ label: __("less than"), value: "<" },
	{ label: __("at most"), value: "<=" },
	{ label: __("between"), value: "between" },
];
const op = ref(props.value?.op || ">");
const num = ref(props.value?.value ?? "");
const num2 = ref(props.value?.to ?? "");

const root = ref(null);
onMounted(() => {
	const el = root.value?.querySelector("[data-current]") || root.value?.querySelector("input");
	el?.scrollIntoView?.({ block: "nearest" });
	root.value?.querySelector("input")?.focus();
});

function value_now() {
	if (kind.value === "list")
		return negate.value === "not"
			? { not: true, values: [...picked.value] }
			: [...picked.value];
	return { op: op.value, value: num.value, to: op.value === "between" ? num2.value : undefined };
}
function apply() {
	if (kind.value === "list")
		emit(
			"done",
			negate.value === "not" ? { not: true, values: [...picked.value] } : [...picked.value]
		);
	else if (kind.value === "number")
		emit("done", {
			op: op.value,
			value: num.value,
			to: op.value === "between" ? num2.value : undefined,
		});
}
</script>

<template>
	<div ref="root" class="flex flex-col" data-condition>
		<!-- a list of choices -->
		<template v-if="kind === 'list'">
			<div class="border-b border-outline-gray-1 p-1.5">
				<TabButtons v-model="negate" :options="IS" fluid />
			</div>
			<div class="flex items-center gap-2 border-b border-outline-gray-1 px-3">
				<span class="lucide-search size-4 shrink-0 text-ink-gray-5" />
				<input
					v-model="search"
					type="text"
					class="min-w-0 flex-1 border-0 bg-transparent px-0 py-2 text-base text-ink-gray-8 outline-none placeholder:text-ink-gray-4 focus:ring-0"
					:placeholder="__('Search {0}', [field.label])"
					@keydown.enter.prevent="apply"
				/>
			</div>
			<div class="max-h-60 overflow-y-auto p-1">
				<Checkbox
					v-for="c in listed"
					:key="c"
					padded
					:label="c"
					:model-value="picked.has(c)"
					:data-current="picked.has(c) || undefined"
					@update:model-value="toggle(c)"
				/>
				<div v-if="!listed.length" class="px-2 py-4 text-center text-base text-ink-gray-5">
					{{
						search.trim()
							? __('No {0} named "{1}"', [field.label, search.trim()])
							: __("No values yet")
					}}
				</div>
			</div>
			<div class="flex items-center gap-2 border-t border-outline-gray-1 p-1.5">
				<span class="flex-1 px-1 text-sm text-ink-gray-5">{{
					picked.size ? __("{0} chosen", [picked.size]) : __("Any {0}", [field.label])
				}}</span>
				<Button
					v-if="or"
					size="sm"
					variant="ghost"
					icon-left="lucide-split"
					:label="__('Or…')"
					:tooltip="__('Apply, and add a condition this may meet instead')"
					data-or
					@click="emit('or', value_now())"
				/>
				<Button
					size="sm"
					:label="__('Clear')"
					:disabled="!picked.size"
					@click="picked = new Set()"
				/>
				<Button size="sm" variant="solid" :label="__('Apply')" @click="apply" />
			</div>
		</template>

		<!-- a date: a period -->
		<div v-else-if="kind === 'date'" class="max-h-72 overflow-y-auto p-1.5">
			<template v-for="g in PERIODS" :key="g.group">
				<div
					v-if="g.group"
					class="flex h-7 items-center px-2 text-sm-medium text-ink-gray-4"
				>
					{{ __(g.group) }}
				</div>
				<div v-else class="my-1 border-t border-outline-gray-1" />
				<ItemListRow
					v-for="p in g.items"
					:key="p"
					as="button"
					class="cursor-pointer text-left hover:bg-surface-gray-2"
					:selected="p === value"
					:data-current="p === value || undefined"
					@click="emit('done', p)"
				>
					{{ __(p) }}
					<template #suffix>
						<span v-if="p === value" class="lucide-check size-4 text-ink-gray-6" />
					</template>
				</ItemListRow>
			</template>
		</div>

		<!-- a number -->
		<div v-else class="flex flex-col gap-2 p-2">
			<Select v-model="op" size="sm" :options="OPS" />
			<div class="flex items-center gap-2">
				<TextInput
					v-model="num"
					size="sm"
					type="number"
					class="flex-1"
					:placeholder="__('Value')"
					@keydown.enter.prevent="apply"
				/>
				<template v-if="op === 'between'">
					<span class="text-sm text-ink-gray-5">{{ __("and") }}</span>
					<TextInput
						v-model="num2"
						size="sm"
						type="number"
						class="flex-1"
						@keydown.enter.prevent="apply"
					/>
				</template>
			</div>
			<div class="flex justify-end gap-2">
				<Button
					v-if="or"
					size="sm"
					variant="ghost"
					icon-left="lucide-split"
					:label="__('Or…')"
					:tooltip="__('Apply, and add a condition this may meet instead')"
					data-or
					@click="emit('or', value_now())"
				/>
				<span class="flex-1" />
				<Button size="sm" variant="solid" :label="__('Apply')" @click="apply" />
			</div>
		</div>
	</div>
</template>
