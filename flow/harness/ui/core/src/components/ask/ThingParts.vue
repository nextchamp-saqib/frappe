<template>
	<!-- what a thing holds, as its app says it: rows of label and value, a table with its totals, a mail, words -->
	<div class="flex flex-col gap-3 text-base text-ink-gray-8">
		<template v-for="(part, i) in parts" :key="i">
			<!-- `numbered`: the labels are short numbers, in a narrow column. `quiet`: each row is one grey line, cut where it
			     does not fit, for what is listed only to be looked up -->
			<dl v-if="part.kind === 'rows'" class="m-0 grid gap-y-1.5" :class="part.numbered ? 'grid-cols-[2.5rem_minmax(0,1fr)] gap-x-2' : 'grid-cols-[minmax(4rem,8rem)_1fr] gap-x-6'">
				<template v-for="(row, j) in part.rows" :key="j">
					<dt v-if="row.label" class="text-sm tabular-nums leading-6" :class="part.quiet ? 'text-ink-gray-5' : 'text-ink-gray-6'">{{ row.label }}</dt>
					<dd class="m-0 min-w-0 leading-6" :class="[row.label ? '' : 'col-span-2', part.quiet ? 'truncate text-ink-gray-6' : '']" :title="part.quiet && typeof row.value === 'string' ? row.value : null">
						<ThingValue :value="row.value" show-taken />
					</dd>
				</template>
			</dl>

			<div v-else-if="part.kind === 'table'" class="min-w-0 overflow-x-auto">
				<table class="w-full border-collapse text-base">
					<thead v-if="part.columns">
						<tr class="border-b border-outline-gray-1 text-sm text-ink-gray-6">
							<th
								v-for="(c, k) in part.columns"
								:key="k"
								class="pb-1.5 font-normal"
								:class="k === 0 ? 'text-left' : 'whitespace-nowrap pl-4 text-right'"
							>
								{{ c }}
							</th>
						</tr>
					</thead>
					<tbody>
						<tr v-for="(row, j) in part.rows" :key="j" class="border-b border-outline-gray-1 align-top">
							<td
								v-for="(c, k) in row"
								:key="k"
								class="py-1.5"
								:class="k === 0 ? 'text-left' : 'whitespace-nowrap pl-4 text-right tabular-nums'"
							>
								<ThingValue :value="c" in-table />
							</td>
						</tr>
					</tbody>
				</table>
				<div v-if="part.more" class="pt-1.5 text-sm text-ink-gray-6">{{ part.more }}</div>
				<dl v-if="part.totals?.length" class="m-0 mt-1.5 grid grid-cols-[1fr_auto] justify-items-end gap-x-6 gap-y-0.5">
					<template v-for="(t, k) in part.totals" :key="k">
						<dt :class="t.strong ? 'text-base-medium text-ink-gray-8' : 'text-sm text-ink-gray-6'">{{ t.label }}</dt>
						<dd class="m-0 tabular-nums" :class="t.strong ? 'text-base-medium text-ink-gray-9' : 'text-sm text-ink-gray-6'">
							{{ t.value }}
						</dd>
					</template>
				</dl>
			</div>

			<div v-else-if="part.kind === 'mail'" class="flex flex-col gap-2">
				<dl v-if="part.to?.length || part.subject" class="m-0 grid grid-cols-[minmax(4rem,8rem)_1fr] gap-x-6 gap-y-1">
					<template v-if="part.to?.length">
						<dt class="text-sm leading-6 text-ink-gray-6">{{ __("To") }}</dt>
						<dd class="m-0 min-w-0 break-words leading-6">{{ part.to.join(", ") }}</dd>
					</template>
					<template v-if="part.subject">
						<dt class="text-sm leading-6 text-ink-gray-6">{{ __("Subject") }}</dt>
						<dd class="m-0 min-w-0 break-words leading-6">{{ part.subject }}</dd>
					</template>
				</dl>
				<p
					v-if="part.words"
					class="m-0 whitespace-pre-line break-words leading-relaxed"
					:class="part.to?.length || part.subject ? 'border-t border-outline-gray-1 pt-2' : ''"
				>{{ part.words }}</p>
				<div v-if="part.attached?.length" class="flex flex-wrap gap-1.5">
					<span
						v-for="(a, k) in part.attached"
						:key="k"
						class="inline-flex items-center gap-1.5 rounded-6 border border-outline-gray-2 px-2 py-1 text-sm text-ink-gray-7"
					>
						<span class="lucide-file-text size-3.5 text-ink-gray-6" aria-hidden="true" />
						<span>{{ a.name }}</span>
						<span v-if="a.note" class="text-ink-gray-6">{{ a.note }}</span>
					</span>
				</div>
			</div>

			<p v-else-if="part.kind === 'text'" class="m-0 whitespace-pre-line leading-relaxed">{{ part.text }}</p>
		</template>
	</div>
</template>

<script setup>
import ThingValue from "./ThingValue.vue"
import { __ } from "../../translate.js"

defineProps({ parts: { type: Array, default: () => [] } })
</script>
