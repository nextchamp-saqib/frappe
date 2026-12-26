// What a thing asked about holds, read the same way by the thread and the panel beside it.

// every value of a thing's parts, as {text, taken, doubt} objects or strings
function* values(thing) {
	for (const part of thing?.parts ?? []) {
		if (part.kind === "rows") for (const row of part.rows ?? []) yield row.value
		if (part.kind === "table") for (const row of part.rows ?? []) yield* row
	}
}

// how many of its values are in doubt
export function doubts(thing) {
	let n = 0
	for (const v of values(thing)) if (v && typeof v === "object" && v.doubt) n++
	return n
}

// the closed line's second half: its state and amount, as many as it has
export function standing(thing) {
	return [thing?.state, thing?.amount].filter(Boolean).join(" · ")
}

export const ICONS = { mail: "lucide-mail", document: "lucide-file-text", file: "lucide-paperclip" }
