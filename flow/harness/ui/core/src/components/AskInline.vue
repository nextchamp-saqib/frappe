<template>
	<div class="flex flex-col gap-1.5" :data-ask="item.id">
		<div class="flow-line flex min-h-6 min-w-0 items-center text-ink-gray-5" role="status">
			<ThreadLine
				:icon="receipt.icon"
				:open="opens ? shown : null"
				:title="opens ? null : receipt.title"
				@click="shown = !shown"
			>
				<span class="flex min-w-0">
					<span class="min-w-0 truncate">{{ receipt.label }}</span>
				</span>
			</ThreadLine>
			<span v-if="receipt.record" class="min-w-0 truncate" :title="receipt.record.name">{{ receipt.record.name }}</span>
		</div>
		<div v-if="opens && shown" class="flow-slot-under flex flex-col gap-1.5 pl-6">
			<template v-if="card">
				<p v-if="card.say" class="m-0 text-base leading-relaxed text-ink-gray-6">{{ card.say }}</p>
				<AskThing :card="card" :id="item.id" />
			</template>
			<div v-else>
				<p v-if="what" class="m-0 break-words text-base leading-relaxed text-ink-gray-6">{{ what }}</p>
				<p v-if="asked.reason" class="m-0 text-sm leading-snug text-ink-gray-5">{{ asked.reason }}</p>
				<AskDetails v-bind="details" />
			</div>
			<p v-if="receipt.reply" class="m-0 whitespace-pre-line break-words text-base leading-relaxed text-ink-gray-6">“{{ receipt.reply }}”</p>
		</div>
	</div>
</template>

<script setup>
import { computed, inject, ref } from "vue"
import AskDetails from "./ask/AskDetails.vue"
import AskThing from "./ask/AskThing.vue"
import ThreadLine from "./ThreadLine.vue"
import { __ } from "../translate.js"

const props = defineProps({ item: { type: Object, required: true } })
const flow = inject("flow")
const shown = ref(false)
const card = computed(() => props.item.card)
const call = computed(
	() => props.item.call ?? { id: props.item.id, name: props.item.name, args: props.item.args, prompt: props.item.asked ?? "" },
)
const args = computed(() => call.value.args ?? call.value.arguments ?? {})

// In auto mode the server ends the prompt with why its reviewer held the call. The line says it,
// so the body and a host's view get the prompt without it.
const REASON = "\n\nNot auto-approved: "
const asked = computed(() => {
	const prompt = call.value.prompt ?? ""
	const at = prompt.lastIndexOf(REASON)
	if (at < 0) return { prompt, reason: "" }
	return { prompt: prompt.slice(0, at), reason: prompt.slice(at + REASON.length).trim() }
})

// the record a yes made, from the call's result: the receipt names it
function recordOf(text) {
	if (!text || text[0] !== "{") return null
	try {
		return linkTo(JSON.parse(text))
	} catch {
		return null
	}
}

function linkTo(out) {
	// a record by its name, or the one record a create or an update wrote ({doctype, created: [name]})
	const one = (names) => (Array.isArray(names) && names.length === 1 ? names[0] : null)
	const name = out?.name ?? one(out?.created) ?? one(out?.updated)
	if (typeof out?.doctype !== "string" || typeof name !== "string" || !name) return null
	const slug = out.doctype.toLowerCase().replace(/ /g, "-")
	return { name, url: `/desk/${slug}/${encodeURIComponent(name)}` }
}

// what an answered ask with a card says: the answer, and what it was about
const done = computed(() => {
	const said = props.item.answer
	const words = card.value?.done ?? {}
	// what the receipt names: the record the yes made, else the record asked about, else the thing's own title
	const thing = card.value?.thing
	if (said === "Approve") {
		// the step's own word only once it went through: before its result, or when it was refused, the yes alone
		const ran = props.item.result != null && !props.item.failed
		const text = props.item.failed
			? __("Approved, but it didn't go through")
			: (ran && words.yes) || __("Approved")
		const icon = props.item.failed ? "lucide-circle-alert" : "lucide-check"
		// a receipt whose words name it already (a mail's "Sent by you · to …") says nothing more
		if (words.name === false) return { icon, words: text }
		const record = (ran && recordOf(props.item.result)) || linkTo(thing)
		return { icon, words: text, record, name: record ? null : thing?.title }
	}
	if (said === "Deny")
		return { icon: "lucide-ban", words: words.no || __("Denied"), name: words.name === false ? null : thing?.title }
	return { icon: "lucide-pencil", reply: said ?? "" }
})

// a host's own tools may name the action better than the server prompt does
const presentation = computed(() => flow.options?.presentTool?.(call.value.name, args.value) ?? {})

// a view that declares a `call` prop reads the call itself, such as the server's prompt
const takesCall = computed(() => {
	const declared = presentation.value.argsComponent?.props
	return Array.isArray(declared) ? declared.includes("call") : !!declared?.call
})

const title = computed(() => {
	const a = args.value
	const custom = presentation.value.title
	if (custom != null) return custom
	const path = a.path ?? __("file")
	switch (call.value.name) {
		case "bash":
			return a.description || __("Run this command?")
		case "edit": {
			const n = a.edits?.length ?? 1
			return n === 1 ? __("Apply 1 edit to {0}?", [path]) : __("Apply {0} edits to {1}?", [n, path])
		}
		case "write":
			return __("Write {0}?", [path])
		default:
			return asked.value.prompt.split("\n")[0] || __("Approve {0}?", [call.value.name])
	}
})

const edits = computed(() => {
	if (call.value.name !== "edit") return null
	const list = args.value.edits
	if (!Array.isArray(list)) return null
	return list.map((r) => ({ old: r.old ?? "", new: r.new ?? "" }))
})

const body = computed(() => {
	const a = args.value
	const custom = presentation.value.body
	if (custom != null) return custom
	if (call.value.name === "bash") return a.command ?? ""
	if (call.value.name === "write") return a.content ?? ""
	if (call.value.name === "edit") return null
	// generic: the server's prompt already includes the argument JSON
	const rest = asked.value.prompt.split("\n").slice(1).join("\n").trim()
	const dump = JSON.stringify(a, null, 2)
	// a call with no arguments has nothing to show, unless its tool wrote a prompt
	if (!Object.keys(a).length && (!rest || rest === dump)) return ""
	return rest || dump
})

const hasDetails = computed(() => !!(presentation.value.argsComponent || body.value || edits.value))


// the call an ask without a card was about, where the item still says it
const what = computed(() => (props.item.call || props.item.asked ? title.value.replace(/\?$/, "") : ""))

const bare = computed(() => {
	const said = props.item.answer
	if (said === "Approve") return { icon: "lucide-check", words: __("Approved"), name: what.value }
	if (said === "Deny") return { icon: "lucide-ban", words: __("Denied"), name: what.value }
	return { icon: "lucide-pencil", reply: said ?? "" }
})

// what stays of the ask once answered, as one line
const receipt = computed(() => {
	const one = card.value ? done.value : bare.value
	const { words, name, record, reply } = one
	let label = name ? __("{0}: {1}", [words, name]) : words
	if (record) label = __("{0}:", [words])
	if (reply != null) label = __("Changes asked: {0}", [reply])
	const title = [label, record?.name].filter(Boolean).join(" ")
	return { ...one, label, title }
})

// a view that answers the call itself is a form to answer it with, not something to read again
const opens = computed(() => (card.value ? !!card.value.thing : hasDetails.value && !presentation.value.ownAnswers))

const details = computed(() => ({
	view: presentation.value.argsComponent ?? null,
	args: args.value,
	call: takesCall.value ? { ...call.value, prompt: asked.value.prompt } : null,
	body: body.value,
	edits: edits.value,
}))
</script>
