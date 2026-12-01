<script setup>
// The Delete confirm of a chart and a metric (in_use.js, critic 6 #28; grammar A4). It asks what
// holds the thing first: while it asks, Delete waits; a thing that is held is not deleted, so the
// confirm says so, names each holder as a way to it, and offers only Close; a thing nothing holds
// is asked about once, without the rule.
import { computed } from "vue";
import { Button, Dialog, ErrorMessage } from "frappe-ui";
import { useHost } from "@framework/ui/island";
import { translate as __ } from "@framework/ui/utils";

import { go } from "./explore_link.js";
import { is_held } from "./in_use.js";

const props = defineProps({
	open: { type: Boolean, default: false },
	// the thing's name, as its page titles it
	title: { type: String, default: "" },
	// in_use.js's { items, unread }; null while asked
	holders: { type: Object, default: null },
	// what each sentence says: { asking, held, unread, free }
	words: { type: Object, required: true },
	busy: { type: Boolean, default: false },
	error: { type: String, default: "" },
});
const emit = defineEmits(["update:open", "delete"]);
const host = useHost();

const held = computed(() => is_held(props.holders));
function follow(item) {
	emit("update:open", false);
	go(host, item.href);
}
</script>

<template>
	<Dialog
		:open="open"
		size="md"
		:title="held ? __('{0} cannot be deleted', [title]) : __('Delete {0}?', [title])"
		:data-delete-held="held ? '' : undefined"
		data-delete-dialog
		@update:open="(v) => emit('update:open', v)"
	>
		<div class="flex flex-col gap-3 text-p-base text-ink-gray-7">
			<p v-if="holders === null">{{ words.asking }}</p>
			<template v-else-if="held">
				<p v-if="holders.items.length">{{ words.held }}</p>
				<ul v-if="holders.items.length" class="flex flex-col gap-1" data-delete-holders>
					<li
						v-for="item in holders.items"
						:key="item.key"
						class="flex items-center gap-2"
					>
						<Button
							variant="ghost"
							:icon-left="item.icon"
							:label="item.name"
							@click="follow(item)"
						/>
						<span v-if="item.kind" class="text-p-sm text-ink-gray-5">
							{{ __(item.kind) }}
						</span>
					</li>
				</ul>
				<p v-if="holders.unread">{{ words.unread(holders.unread) }}</p>
			</template>
			<p v-else>{{ words.free }}</p>
			<ErrorMessage v-if="error" :message="error" />
		</div>
		<template #actions>
			<div class="flex justify-end gap-2">
				<template v-if="held">
					<Button
						variant="outline"
						:label="__('Close')"
						@click="emit('update:open', false)"
					/>
				</template>
				<template v-else>
					<Button
						variant="outline"
						:label="__('Cancel')"
						@click="emit('update:open', false)"
					/>
					<Button
						variant="solid"
						theme="red"
						:label="__('Delete')"
						:loading="busy"
						:disabled="holders === null"
						data-delete-confirm
						@click="emit('delete')"
					/>
				</template>
			</div>
		</template>
	</Dialog>
</template>
