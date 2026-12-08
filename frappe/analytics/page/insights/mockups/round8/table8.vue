<script setup>
// The one data table's look (quiet-screens rule 5): grey column heads, a hairline under each
// row, numbers at the right. `rows` already ordered and cut; an Others row is in grey.
import { fmt } from "./run8.js";

defineProps({
	columns: { type: Array, required: true },
	rows: { type: Array, required: true },
	// a column head's own trailing mark, by its key (an order's arrow)
	marks: { type: Object, default: () => ({}) },
	max_rows: { type: Number, default: 0 },
});
const cell = (c, r) =>
	c.kind === "number" ? (c.money ? `${c.money} ` : "") + fmt(r[c.key], "en-IN") : r[c.key];
</script>

<template>
	<div class="overflow-hidden rounded-4 border border-outline-gray-1 bg-surface-base" data-table>
		<table class="w-full text-base">
			<thead>
				<tr class="border-b border-outline-gray-1">
					<th
						v-for="c in columns"
						:key="c.key"
						class="h-9 px-3 text-sm font-normal text-ink-gray-5"
						:class="c.kind === 'number' ? 'text-right' : 'text-left'"
					>
						<slot name="head" :column="c">
							<span class="inline-flex items-center gap-1">
								{{ c.label }}
								<span
									v-if="marks[c.key]"
									:class="marks[c.key]"
									class="size-3.5 text-ink-gray-5"
									aria-hidden="true"
								/>
							</span>
						</slot>
					</th>
				</tr>
			</thead>
			<tbody>
				<tr
					v-for="(r, i) in max_rows ? rows.slice(0, max_rows) : rows"
					:key="i"
					class="border-b border-outline-gray-1 last:border-b-0"
					:class="r.others ? 'text-ink-gray-5' : 'text-ink-gray-8'"
					data-row
				>
					<td
						v-for="c in columns"
						:key="c.key"
						class="h-9 whitespace-nowrap px-3 tabular-nums"
						:class="c.kind === 'number' ? 'text-right' : 'text-left'"
					>
						{{ cell(c, r) }}
					</td>
				</tr>
			</tbody>
		</table>
	</div>
</template>
