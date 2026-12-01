<script setup>
// Saving a metric that is used: what uses it in one line, each kind a chip that
// opens its list, and the number at any time before and after the change. Save, Save as New
// Metric, or Cancel.
import { computed, ref } from "vue";
import { Button, Dialog, ErrorMessage } from "frappe-ui";
import { useHost } from "@framework/ui/island";
import { translate as __ } from "@framework/ui/utils";

import { go } from "../explore_link.js";
import { use_format } from "../chart/format.js";
import { used_in_kinds } from "./used_in.js";

const props = defineProps({
	open: { type: Boolean, default: false },
	title: { type: String, default: "" },
	used: { type: Object, default: null },
	// {before, after}: the engine's results at any time; null while they load
	values: { type: Object, default: null },
	saving: { type: Boolean, default: false },
	error: { type: String, default: "" },
});
const emit = defineEmits(["update:open", "save", "save_new"]);

const host = useHost();
const format = use_format();
const kinds = computed(() => used_in_kinds(props.used, () => "").filter((k) => k.items.length));
const kind = ref(null);
const open_kind = computed(() => kinds.value.find((k) => k.key === kind.value) || null);

// a number at any time, in full; one a currency when companies of several currencies are read
function reading(result) {
	if (!result) return "…";
	const k = result.columns.findIndex((c) => c.kind === "metric");
	if (k < 0 || !result.rows.length) return "–";
	const column = result.columns[k];
	const record = (row) => Object.fromEntries(result.columns.map((c, i) => [c.name, row[i]]));
	return result.rows.map((row) => format(row[k], column, record(row))).join(" · ");
}
function follow(item) {
	emit("update:open", false);
	go(host, item.href);
}
</script>

<template>
	<!-- more than one question (what uses it, before and after): Dialog's own size, lg -->
	<Dialog
		:open="open"
		:title="__('Save {0}?', [title])"
		:actions="[
			{ label: __('Cancel'), variant: 'outline', onClick: ({ close }) => close() },
			{
				label: __('Save as New Metric'),
				variant: 'outline',
				onClick: () => emit('save_new'),
			},
			{ label: __('Save'), variant: 'solid', loading: saving, onClick: () => emit('save') },
		]"
		data-metric="warning"
		@update:open="(v) => emit('update:open', v)"
	>
		<div class="flex flex-col gap-4 text-base">
			<div class="flex flex-wrap items-center gap-2">
				<span class="text-sm text-ink-gray-5">{{ __("Used in") }}</span>
				<Button
					v-for="k in kinds"
					:key="k.key"
					size="sm"
					:variant="kind === k.key ? 'solid' : 'subtle'"
					:icon-left="k.icon"
					icon-right="lucide-chevron-right"
					:label="`${k.label} ${k.items.length}`"
					:data-metric="`chip-${k.key}`"
					@click="kind = kind === k.key ? null : k.key"
				/>
			</div>
			<ul v-if="open_kind" class="flex max-h-40 flex-col overflow-y-auto">
				<li v-for="item in open_kind.items" :key="item.key">
					<a
						:href="item.href"
						class="flex items-center gap-2 rounded px-1.5 py-1 text-ink-gray-8 hover:bg-surface-gray-2"
						@click.prevent="follow(item)"
					>
						<span
							v-if="item.icon"
							:class="item.icon"
							class="size-4 shrink-0 text-ink-gray-5"
						/>
						<span class="min-w-0 flex-1 truncate">{{ item.name }}</span>
						<span
							v-if="item.hint"
							class="max-w-[60%] shrink-0 truncate text-sm text-ink-gray-5"
							:title="item.hint"
							>{{ item.hint }}</span
						>
					</a>
				</li>
			</ul>
			<dl class="grid grid-cols-[5rem_1fr] gap-y-1.5">
				<dt class="text-ink-gray-5">{{ __("Before") }}</dt>
				<dd class="tabular-nums text-ink-gray-8" data-metric="before">
					{{ reading(values?.before) }}
				</dd>
				<dt class="text-ink-gray-5">{{ __("After") }}</dt>
				<dd class="tabular-nums text-ink-gray-8" data-metric="after">
					{{ reading(values?.after) }}
				</dd>
			</dl>
			<ErrorMessage v-if="error" :message="error" />
		</div>
	</Dialog>
</template>
