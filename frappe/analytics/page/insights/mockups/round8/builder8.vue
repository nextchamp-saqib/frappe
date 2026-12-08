<script setup>
// A chart's page at its real size for the eighth round (ticket 229): Desk's header with the
// breadcrumb back to Charts, the result at the left and the builder's panel at the right, its
// Data and Chart tabs as the real panel draws them.
import { Button } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import Page6 from "../round6/page6.vue";

defineProps({
	title: { type: String, required: true },
	height: { type: Number, default: 600 },
	// the page's own buttons replace the usual ones
	plain: { type: Boolean, default: false },
});
</script>

<template>
	<Page6 :title="title" :parent="__('Charts')" nav="Charts" :height="height">
		<template #actions>
			<slot name="actions">
				<Button icon-left="lucide-layout-grid" :label="__('Add to Dashboard')" />
				<Button icon="lucide-ellipsis" :aria-label="__('More')" />
				<Button variant="solid" icon-left="lucide-save" :label="__('Save')" />
			</slot>
		</template>
		<div class="flex min-w-0 flex-1 flex-col gap-3 overflow-auto p-4">
			<slot name="result" />
		</div>
		<aside class="flex w-[300px] shrink-0 flex-col border-l border-outline-gray-1" data-panel>
			<div class="flex h-10 shrink-0 items-end gap-4 border-b border-outline-gray-1 px-4">
				<span
					class="border-b-2 border-ink-gray-9 pb-2 text-base font-medium text-ink-gray-9"
					>{{ __("Data") }}</span
				>
				<span class="pb-2 text-base text-ink-gray-5">{{ __("Chart") }}</span>
			</div>
			<div class="flex min-h-0 flex-1 flex-col overflow-y-auto px-4"><slot /></div>
		</aside>
	</Page6>
</template>
