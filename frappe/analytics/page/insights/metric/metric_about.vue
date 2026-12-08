<script setup>
// About this metric: how its value reads (its currency and rate), who made it and when, and Used in: Charts,
// Dashboards and Metrics, one row a kind with its count; a row opens its list in place.
import { computed, onMounted, ref } from "vue";
import { Button, ItemListRow, call } from "frappe-ui";
import { useHost } from "@framework/ui/island";
import { translate as __ } from "@framework/ui/utils";
import { error_text } from "../errors.js";

import HeadMenu from "../builder_shell/head_menu.vue";
import { value_formats } from "../builder_shell/result_format.js";
import { go } from "../explore_link.js";
import { used_in_kinds } from "./used_in.js";

const props = defineProps({
	anchor: { type: Object, default: null },
	info: { type: Object, required: true }, // {owner, creation}
	where_used: { type: Function, required: true },
	// how its value reads, as a chart's About says it: "In USD, at each day's rate"
	shows: { type: String, default: "" },
});
const emit = defineEmits(["close"]);

const host = useHost();
const used = ref(null);
const error = ref("");
const kind = ref(null); // the kind whose list is open

// the maker as the lists name them (`owner_name`), not by login: the session knows only its own
const owner_name = ref("");
onMounted(() => {
	if (!props.info.name || !props.info.owner || props.info.owner === host.user) return;
	call("frappe.analytics.page.insights.api.get_list", {
		doctype: "Metric",
		fields: ["name", "owner"],
		filters: [["name", "=", props.info.name]],
		limit_page_length: 1,
	})
		.then((rows) => (owner_name.value = rows?.[0]?.owner_name || ""))
		.catch(() => {});
});
onMounted(async () => {
	try {
		used.value = await props.where_used();
	} catch (e) {
		error.value = error_text(e, __);
	}
});

const kinds = computed(() => used_in_kinds(used.value, () => ""));
const open_kind = computed(() => kinds.value.find((k) => k.key === kind.value) || null);
const created_by = computed(() => {
	const owner = props.info.owner;
	if (!owner) return "";
	return owner === host.user ? __("You") : owner_name.value;
});
function follow(item) {
	emit("close");
	go(host, item.href);
}
</script>

<template>
	<HeadMenu :anchor="anchor" :width="320" @close="emit('close')">
		<div class="flex min-h-0 flex-col gap-3 overflow-y-auto p-3 text-base" data-metric="about">
			<template v-if="open_kind">
				<div class="flex items-center gap-1">
					<Button
						variant="ghost"
						size="sm"
						icon="lucide-chevron-left"
						:aria-label="__('Back')"
						@click="kind = null"
					/>
					<span class="text-ink-gray-5">{{ __("Used in") }} ›</span>
					<span class="font-semibold text-ink-gray-8">{{ open_kind.label }}</span>
				</div>
				<ul class="flex flex-col" :data-metric="`used-list-${open_kind.key}`">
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
			</template>
			<template v-else>
				<div class="font-semibold text-ink-gray-8">{{ __("About this metric") }}</div>
				<p v-if="shows" class="text-p-sm text-ink-gray-7" data-metric="about-shows">
					{{ shows }}
				</p>
				<dl class="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1.5">
					<dt class="text-ink-gray-5">{{ __("Created By") }}</dt>
					<dd class="truncate text-ink-gray-8">{{ created_by || "–" }}</dd>
					<dt class="text-ink-gray-5">{{ __("Created On") }}</dt>
					<dd class="text-ink-gray-8">
						{{ info.creation ? value_formats(host).day(info.creation) : "–" }}
					</dd>
				</dl>
				<div class="flex flex-col gap-1">
					<div class="text-sm font-medium text-ink-gray-5">{{ __("Used in") }}</div>
					<p v-if="error" class="text-sm text-ink-red-4">{{ error }}</p>
					<ItemListRow
						v-for="k in kinds"
						:key="k.key"
						as="button"
						type="button"
						class="text-left text-base"
						:disabled="!k.items.length"
						:data-metric="`used-${k.key}`"
						@click="kind = k.key"
					>
						<template #prefix>
							<span :class="k.icon" class="size-4 text-ink-gray-5" />
						</template>
						<span>{{ k.label }}</span>
						<template #suffix>
							<span class="text-sm text-ink-gray-5">{{ k.items.length }}</span>
							<span
								v-if="k.items.length"
								class="lucide-chevron-right size-4 text-ink-gray-5"
							/>
						</template>
					</ItemListRow>
					<p v-if="!used && !error" class="text-sm text-ink-gray-5">
						{{ __("Loading…") }}
					</p>
				</div>
			</template>
		</div>
	</HeadMenu>
</template>
