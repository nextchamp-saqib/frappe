<script setup>
// Choice 22a (ticket 138): the names of a Check's two groups. Grouped by Is Return, the field's
// next level is "Yes and No" or "Yes and No, named…" (ticket 130); named opens the ranges editor
// today, with rows 0 to 0 and 1 to 1. The ideas:
//   A  an editor of two names, Yes and No
//   B  'Name its values…' at the end of any group's list: a name for each value the result has
//   C  the ranges editor, its rows fixed at Yes and No, only the names to type
// Under the frame, what the spec keeps.
import { computed, ref } from "vue";
import { Button, TextInput } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import EditorStep from "../../builder_shell/editor_step.vue";
import Item from "../../builder_shell/item.vue";
import PickerPopover from "../../builder_shell/picker_popover.vue";
import Section from "../../builder_shell/section.vue";
import ListTable from "../../list_table.vue";
import Frame4 from "./frame4.vue";

const props = defineProps({ idea: { type: String, required: true } });

const COUNTS = { 1: 61, 0: 1627 };
// { 1: "Returns", 0: "Sales" } once named; null as "Yes and No"
const names = ref(null);
const said = (v) => names.value?.[v] || (v ? __("Yes") : __("No"));
const rows = computed(() => [0, 1].map((v) => ({ name: v, group: said(v), count: COUNTS[v] })));
const group_value = computed(() => (names.value ? `${said(1)}, ${said(0)}` : __("Yes and No")));
const spec = computed(() =>
	names.value
		? props.idea === "B"
			? `"names": {"1": "${said(1)}", "0": "${said(0)}"}`
			: `"ranges": [{"from": 1, "to": 1, "label": "${said(
					1
			  )}"}, {"from": 0, "to": 0, "label": "${said(0)}"}]`
		: `"field": "is_return"`
);

const open = ref(null);
const draft = ref(null);
const tab = ref("Data");
function check_level() {
	return {
		title: __("Is Return"),
		hints: "always",
		placeholder: __("Is Return…"),
		groups: [
			{
				label: "",
				items: [
					{ key: "yes_no", label: __("Yes and No"), icon: "lucide-toggle-left" },
					...(props.idea !== "B"
						? [
								{
									key: "named",
									label: __("Yes and No, named…"),
									icon: "lucide-pencil",
									next: () => ({
										kind: "editor",
										title: __("Yes and No, named"),
										editor: "names",
										full: 200,
									}),
								},
						  ]
						: []),
				],
			},
		],
	};
}
function root() {
	const nim = { disabled: true, hint: __("not in this mockup") };
	return {
		title: __("Group by"),
		hints: "always",
		placeholder: __("Group by…"),
		groups: [
			{
				label: __("Often used"),
				items: [
					{
						key: "is_return",
						label: __("Is Return"),
						icon: "lucide-toggle-left",
						next: check_level,
					},
					{ key: "status", label: __("Status"), icon: "lucide-list", ...nim },
					{ key: "customer", label: __("Customer"), icon: "lucide-link", ...nim },
				],
			},
			...(props.idea === "B"
				? [
						{
							label: __("This grouping"),
							items: [
								{
									key: "name_values",
									label: __("Name its values…"),
									icon: "lucide-pencil",
									next: () => ({
										kind: "editor",
										title: __("Name its values"),
										editor: "names",
										full: 200,
									}),
								},
							],
						},
				  ]
				: []),
		],
	};
}
function open_group(el) {
	draft.value = { 1: names.value?.[1] || "", 0: names.value?.[0] || "" };
	open.value = {
		anchor: el.closest("section")?.querySelector("[data-section-head]") || el,
		opener: el,
		root: root(),
		current: ["is_return", names.value ? "named" : "yes_no"],
	};
}
function picked({ item, value }) {
	if (value) {
		const v = { 1: value[1].trim(), 0: value[0].trim() };
		names.value = v[1] || v[0] ? v : null;
	} else if (item?.key === "yes_no") names.value = null;
}
const why_not = computed(() =>
	draft.value && draft.value[1].trim() && draft.value[1].trim() === draft.value[0].trim()
		? __("Yes and No need two names")
		: ""
);
</script>

<template>
	<div class="flex flex-col gap-2">
		<Frame4 v-model:tab="tab" :height="380" :tabs="['Data']">
			<template #result>
				<div class="flex h-full min-h-0 flex-col gap-2 p-3">
					<span class="text-base font-medium text-ink-gray-8">{{
						__("Invoices by Is Return")
					}}</span>
					<ListTable
						:columns="[
							{ key: 'group', label: __('Is Return'), width: 'minmax(8rem,2fr)' },
							{
								key: 'count',
								label: __('Count'),
								width: '6rem',
								align: 'end',
								format: (v) => v.toLocaleString('en-IN'),
							},
						]"
						:rows="rows"
					/>
				</div>
			</template>
			<Section :title="__('Source')" :can_add="false" :count="1">
				<Item
					icon="lucide-file-text"
					:label="__('Sales Invoice')"
					:value="__('1,688 rows')"
					:removable="false"
				/>
			</Section>
			<Section :title="__('Group By')" :can_add="false" :count="1">
				<Item
					icon="lucide-toggle-left"
					:label="__('Is Return')"
					:value="group_value"
					:removable="false"
					:active="!!open"
					data-row="group"
					@open="open_group"
				/>
			</Section>
			<Section :title="__('Values')" :can_add="false" :count="1">
				<Item
					icon="lucide-sigma"
					:label="__('Count')"
					:value="__('default')"
					:removable="false"
				/>
			</Section>
		</Frame4>
		<p class="text-sm text-ink-gray-5">
			{{ __("Kept in the spec as") }}
			<code class="font-mono text-ink-gray-7">{{ spec }}</code>
		</p>

		<PickerPopover
			v-if="open"
			:anchor="open.anchor"
			:opener="open.opener"
			width="anchor"
			:root="open.root"
			:current="open.current"
			@pick="picked"
			@close="open = null"
		>
			<template #editor="{ done }">
				<EditorStep
					:apply_label="__('Apply')"
					:why_not="why_not"
					@apply="done({ ...draft })"
				>
					<!-- A: two names -->
					<template v-if="idea === 'A'">
						<label v-for="v in [1, 0]" :key="v" class="flex flex-col gap-1.5">
							<span class="text-xs text-ink-gray-5">{{
								v ? __("Yes is called") : __("No is called")
							}}</span>
							<TextInput
								v-model="draft[v]"
								size="sm"
								:placeholder="v ? __('Yes') : __('No')"
								:data-step-focus="v ? '' : undefined"
							/>
						</label>
					</template>
					<!-- B: a name for each value the result has -->
					<template v-else-if="idea === 'B'">
						<p class="text-sm text-ink-gray-5">
							{{ __("Each value the result has. Empty keeps its own name.") }}
						</p>
						<div class="grid grid-cols-[5rem_1fr] items-center gap-1.5">
							<template v-for="v in [1, 0]" :key="v">
								<span class="truncate text-base text-ink-gray-7">{{
									v ? __("Yes") : __("No")
								}}</span>
								<TextInput
									v-model="draft[v]"
									size="sm"
									:placeholder="__('Its own name')"
									:aria-label="__('Name for {0}', [v ? __('Yes') : __('No')])"
									:data-step-focus="v ? '' : undefined"
								/>
							</template>
						</div>
					</template>
					<!-- C: the ranges editor, its rows fixed -->
					<template v-else>
						<div
							class="grid grid-cols-[1fr_1.4fr] items-center gap-1.5 text-xs text-ink-gray-5"
						>
							<span>{{ __("Rows where it is") }}</span>
							<span>{{ __("Named") }}</span>
							<template v-for="v in [1, 0]" :key="v">
								<Button
									size="sm"
									variant="subtle"
									disabled
									class="!justify-start"
									:label="v ? __('Yes') : __('No')"
								/>
								<TextInput
									v-model="draft[v]"
									size="sm"
									:placeholder="v ? __('Yes') : __('No')"
									:aria-label="__('Name for {0}', [v ? __('Yes') : __('No')])"
									:data-step-focus="v ? '' : undefined"
								/>
							</template>
						</div>
					</template>
				</EditorStep>
			</template>
		</PickerPopover>
	</div>
</template>
