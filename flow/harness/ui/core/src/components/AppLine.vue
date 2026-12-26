<template>
	<!-- a line of the host's own work: an icon in the slot the thread keeps for them, one quiet fact, a link only where it opens something.
	     A source with `more` opens to it, and so do words written for an agent where the line opens nothing else, and the host's own
	     `words`: the whole line is the press, but for a `lead` before it. -->
	<div class="min-w-0" :data-line-open="open || null">
		<div class="flow-line flex min-w-0 items-center text-ink-gray-5">
			<ThreadLine
				:class="link && !line.gist && line.text.length <= 40 && 'flex-none'"
				:icon="[line.icon ?? source.icon ?? 'lucide-corner-down-right', line.tone].filter(Boolean).join(' ')"
				:open="body ? open : null"
				:name="line.lead ? `${line.lead}${said}` : null"
				@click="body && (open = !open)"
			>
				<template v-if="line.lead" #lead>
					<button
						type="button"
						class="max-w-[24ch] truncate rounded-4 text-ink-gray-7 underline decoration-outline-gray-3 underline-offset-2 hover:text-ink-gray-9 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-outline-gray-3"
						:title="line.hover ?? null"
						@click.stop="flow.options.openSource?.(source)"
					>
						{{ line.lead }}
					</button>
				</template>
				<span class="min-w-0 truncate whitespace-pre">{{ said }}</span>
			</ThreadLine>
			<button
				v-if="link"
				type="button"
				class="min-w-0 truncate rounded-4 text-left text-ink-gray-7 underline decoration-outline-gray-3 underline-offset-2 hover:text-ink-gray-9 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-outline-gray-3"
				:class="line.text.length > 40 && 'shrink-0'"
				:title="line.hover ?? null"
				:aria-expanded="opens ? null : open"
				@click="press"
			>
				{{ link }}<span v-if="opens && line.ext" class="lucide-arrow-up-right ml-0.5 inline-block size-3" aria-hidden="true" />
			</button>
			<span v-else-if="line.link && !line.words">{{ line.link }}</span>
		</div>
		<MarkdownContent v-if="open && line.words" :text="line.words" class="flow-line-words flow-slot-under mt-1 pl-6 text-p-sm text-ink-gray-6" />
		<p v-else-if="open" class="flow-slot-under m-0 mt-1 whitespace-pre-line break-words pl-6 text-p-sm text-ink-gray-6">{{ source.more || source.text }}</p>
	</div>
</template>

<script setup>
import { computed, inject, ref } from "vue"
import MarkdownContent from "./MarkdownContent.vue"
import ThreadLine from "./ThreadLine.vue"

const props = defineProps({
	source: { type: Object, required: true },
	ts: { type: [Number, String], default: null },
})
const flow = inject("flow")
const open = ref(false)
// the host words a line as a string, or as an object (the store's host options say what it holds)
const line = computed(() => {
	const said = flow.options?.sourceLine?.(props.source, props.ts)
	return said && typeof said === "object" ? said : { text: said || props.source.line }
})
const opens = computed(() => Boolean(flow.options?.openSource && flow.options?.sourceOpens?.(props.source)))
// words written for the agent are read here where the line opens nothing else
const forAgent = computed(() => !opens.value && Boolean(props.source.text))
// with the host's `words` the line is theirs to open, and `link` is only text in it
const link = computed(() => (!line.value.words && (opens.value || forAgent.value) ? line.value.link : null))
// what a press on the whole line opens: the host's `words`, else the app's `more`, else the agent's words where no link of the line opens them
const body = computed(() => line.value.words || props.source.more || (forAgent.value && !line.value.link ? props.source.text : ""))
const said = computed(() => {
	const { lead, text, gist, words, link } = line.value
	const space = lead && !/^[\s’']/.test(text) ? " " : ""
	const linked = words ? (link ?? "") : ""
	const first = gist && !open.value ? `: ${gist.replace(/\s+/g, " ")}` : ""
	return `${space}${text}${linked}${first}`
})

function press() {
	if (opens.value) flow.options.openSource(props.source)
	else open.value = !open.value
}
</script>
