<script setup>
// The home page at its real size for the eighth round (ticket 229): Desk's header, the Insights
// sidebar on Home, and the one search box over the sections a choice draws.
import { TextInput } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import Page6 from "../round6/page6.vue";

defineProps({ height: { type: Number, default: 620 } });
</script>

<template>
	<Page6 :title="__('Insights')" nav="Home" :height="height">
		<template #actions><slot name="actions" /></template>
		<div class="flex min-w-0 flex-1 flex-col gap-8 overflow-y-auto px-6 pb-8 pt-4">
			<TextInput
				size="lg"
				type="text"
				:placeholder="__('Search')"
				:aria-label="__('Search')"
			>
				<template #prefix>
					<span class="lucide-search size-4 text-ink-gray-5" aria-hidden="true" />
				</template>
			</TextInput>
			<slot />
		</div>
	</Page6>
</template>
