<script setup>
// The result as a table, as the builder's table draws it: a grey head, 32px rows on hairlines,
// numbers at the right in tabular figures. For the mockups only; the rows are given.
import { translate as __ } from "@framework/ui/utils";

defineProps({
	// [{ key, label, align?: "right", fmt?: (v, row) => text, icon? }]
	columns: { type: Array, required: true },
	rows: { type: Array, required: true },
	caption: { type: String, default: "" },
	// a row opens its document: rows show as links
	links: { type: Boolean, default: false },
	total: { type: Object, default: null },
	// { key: (value) => css background } for a colour scale
	shade: { type: Object, default: () => ({}) },
});
const show = (c, r) => {
	const v = r[c.key];
	if (c.fmt) return c.fmt(v, r);
	return v === "" || v == null ? "" : v;
};
</script>

<template>
	<div class="flex min-h-0 flex-col" data-result-table>
		<div v-if="caption" class="flex h-8 shrink-0 items-center px-3 text-sm text-ink-gray-5">
			{{ caption }}
		</div>
		<div class="min-h-0 overflow-auto">
			<table class="w-full border-collapse text-base">
				<thead>
					<tr class="h-8 border-b border-outline-gray-2 text-sm text-ink-gray-5">
						<th
							v-for="c in columns"
							:key="c.key"
							class="whitespace-nowrap px-3 font-normal"
							:class="c.align === 'right' ? 'text-right' : 'text-left'"
						>
							<span class="inline-flex items-center gap-1.5">
								<span
									v-if="c.icon"
									:class="c.icon"
									class="size-3.5 text-ink-gray-4"
								/>
								{{ c.label }}
							</span>
						</th>
					</tr>
				</thead>
				<tbody>
					<tr
						v-for="(r, k) in rows"
						:key="k"
						class="h-8 border-b border-outline-gray-1"
						:class="links ? 'cursor-pointer hover:bg-surface-gray-1' : ''"
					>
						<td
							v-for="(c, ck) in columns"
							:key="c.key"
							class="max-w-[16rem] truncate whitespace-nowrap px-3"
							:class="[
								c.align === 'right' ? 'text-right tabular-nums' : 'text-left',
								links && ck === 0
									? 'text-ink-gray-9 underline decoration-outline-gray-3 underline-offset-2'
									: 'text-ink-gray-8',
								show(c, r) === '' ? 'italic !text-ink-gray-4' : '',
							]"
							:style="shade[c.key] ? { background: shade[c.key](r[c.key]) } : {}"
						>
							{{ show(c, r) === "" ? __("empty") : show(c, r) }}
						</td>
					</tr>
				</tbody>
				<tfoot v-if="total">
					<tr class="h-8 font-medium text-ink-gray-9">
						<td
							v-for="c in columns"
							:key="c.key"
							class="whitespace-nowrap px-3"
							:class="c.align === 'right' ? 'text-right tabular-nums' : 'text-left'"
						>
							{{ total[c.key] ?? "" }}
						</td>
					</tr>
				</tfoot>
			</table>
		</div>
	</div>
</template>
