<script setup>
// The Datasets a source made, as Desk lists documents (quiet screens, rule 5): a row each and its
// rows; the one the last sync changed says so at its right. Who reads them is said once, by the
// page, not on every row (rule 3).
import { translate as __ } from "@framework/ui/utils";

import { CHANGES, ERP } from "./sample10.js";

const props = defineProps({
	names: { type: Array, required: true },
	changes: { type: Boolean, default: false },
	stale: { type: Boolean, default: false },
});
const rows = (name) => {
	const d = ERP.find((x) => x.name === name);
	if (d) return d.rows;
	for (const x of ERP) for (const [c, n] of x.children) if (c === name) return n;
	return null;
};
const fmt = (n) => (n === null ? "—" : Number(n).toLocaleString("en-US"));
const change = (name) => {
	if (!props.changes) return "";
	const c = CHANGES.find((x) => x.doctype === name);
	if (!c) return "";
	const parts = [];
	if (c.gone) parts.push(__("{0} gone", [c.gone.join(", ")]));
	if (c.added) parts.push(__("{0} new", [c.added.join(", ")]));
	if (c.renamed) parts.push(c.renamed.map(([a, b]) => `${a} → ${b}`).join(", "));
	return parts.join(" · ");
};
</script>

<template>
	<div class="flex flex-col text-base" data-datasets10>
		<div
			class="grid h-8 items-center gap-3 rounded-3 bg-surface-gray-2 px-3 text-sm text-ink-gray-5"
			:class="
				changes
					? 'grid-cols-[minmax(0,1fr)_6rem_minmax(0,1.3fr)]'
					: 'grid-cols-[minmax(0,1fr)_6rem]'
			"
		>
			<span>{{ __("Dataset") }}</span>
			<span class="text-right">{{ __("Rows") }}</span>
			<span v-if="changes" />
		</div>
		<div
			v-for="n in names"
			:key="n"
			class="grid h-10 items-center gap-3 border-b border-outline-gray-1 px-3"
			:class="
				changes
					? 'grid-cols-[minmax(0,1fr)_6rem_minmax(0,1.3fr)]'
					: 'grid-cols-[minmax(0,1fr)_6rem]'
			"
			:data-dataset-row="n"
		>
			<span class="truncate text-ink-gray-8">{{ n }}</span>
			<span
				class="text-right tabular-nums"
				:class="stale ? 'text-ink-gray-5' : 'text-ink-gray-7'"
				>{{ fmt(rows(n)) }}</span
			>
			<span
				v-if="changes"
				class="flex min-w-0 items-center gap-1.5 text-sm text-ink-amber-6"
			>
				<span v-if="change(n)" class="lucide-triangle-alert size-3.5 shrink-0" />
				<span class="truncate">{{ change(n) }}</span>
			</span>
		</div>
	</div>
</template>
