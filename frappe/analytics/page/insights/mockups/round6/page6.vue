<script setup>
// A page of the Desk at its real size, for the sixth round (ticket 185): Desk's header (the
// breadcrumb title at the left, the page's buttons at the right) over the page's body, and, where
// a thing lives is the question, the Insights sidebar at its left, as Desk draws it.
import { translate as __ } from "@framework/ui/utils";

const props = defineProps({
	title: { type: String, required: true },
	// the list it belongs to, in grey before the title: "Data Sources"
	parent: { type: String, default: "" },
	height: { type: Number, default: 600 },
	// the sidebar's item that is open; none: no sidebar
	nav: { type: String, default: "" },
	// the sidebar lists Data Sources under Definitions (a System Manager's, in choice 27 A)
	sources_item: { type: Boolean, default: false },
});
const emit = defineEmits(["nav", "back"]);

const TOP = [
	{ label: __("Home"), icon: "lucide-house" },
	{ label: __("Explore"), icon: "lucide-compass" },
	{ label: __("Dashboards"), icon: "lucide-layout-grid" },
	{ label: __("Charts"), icon: "lucide-chart-column" },
];
const definitions = () => [
	__("Metrics"),
	__("Datasets"),
	...(props.sources_item ? [__("Data Sources")] : []),
];
</script>

<template>
	<div
		class="flex overflow-hidden rounded-5 border border-outline-gray-2 bg-surface-base"
		:style="{ height: height + 'px' }"
		data-frame
	>
		<nav
			v-if="nav"
			class="flex w-48 shrink-0 flex-col gap-0.5 border-r border-outline-gray-1 bg-surface-gray-1 px-2 py-3 text-sm"
			:aria-label="__('Insights')"
			data-sidebar
		>
			<div
				class="mb-2 flex items-center justify-between px-2 text-base font-semibold text-ink-gray-8"
			>
				{{ __("Insights") }}
				<span class="lucide-chevron-down size-4 text-ink-gray-5" aria-hidden="true" />
			</div>
			<button
				v-for="t in TOP"
				:key="t.label"
				type="button"
				class="flex h-7 items-center gap-2 rounded-3 px-2 text-ink-gray-7 hover:bg-surface-gray-2"
				:class="nav === t.label ? 'bg-surface-base text-ink-gray-9 shadow-sm' : ''"
				@click="emit('nav', t.label)"
			>
				<span :class="t.icon" class="size-4 text-ink-gray-6" aria-hidden="true" />
				{{ t.label }}
			</button>
			<div class="flex h-7 items-center gap-2 px-2 text-ink-gray-7">
				<span class="lucide-shapes size-4 text-ink-gray-6" aria-hidden="true" />
				<span class="flex-1">{{ __("Definitions") }}</span>
				<span class="lucide-chevron-down size-4 text-ink-gray-5" aria-hidden="true" />
			</div>
			<div class="ml-[15px] flex flex-col gap-0.5 border-l border-outline-gray-2 pl-1.5">
				<button
					v-for="d in definitions()"
					:key="d"
					type="button"
					class="flex h-7 items-center rounded-3 px-2 text-left text-ink-gray-7 hover:bg-surface-gray-2"
					:class="nav === d ? 'bg-surface-base text-ink-gray-9 shadow-sm' : ''"
					:data-nav="d"
					@click="emit('nav', d)"
				>
					{{ d }}
				</button>
			</div>
		</nav>
		<div class="flex min-w-0 flex-1 flex-col">
			<header
				class="flex min-h-12 shrink-0 items-center gap-2 border-b border-outline-gray-1 px-4 py-2"
				data-page-head
			>
				<div class="flex min-w-0 items-center gap-1.5 text-lg font-semibold">
					<template v-if="parent">
						<button
							type="button"
							class="shrink-0 text-ink-gray-5 hover:text-ink-gray-7"
							data-back
							@click="emit('back')"
						>
							{{ parent }}
						</button>
						<span class="shrink-0 text-ink-gray-4">/</span>
					</template>
					<span class="truncate text-ink-gray-9" data-page-title>{{ title }}</span>
					<slot name="badge" />
				</div>
				<span class="flex-1" />
				<div class="flex shrink-0 items-center gap-2"><slot name="actions" /></div>
			</header>
			<div class="flex min-h-0 flex-1"><slot /></div>
		</div>
	</div>
</template>
