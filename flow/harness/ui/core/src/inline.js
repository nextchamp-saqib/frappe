import { marked } from "marked"

const LEADING = /^\s*(?:#{1,6}\s+|>\s*|[-*+]\s+(?:\[[ xX]\]\s+)?)+/
const ESCAPES = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }

export const escapeHtml = (text) => text.replace(/[&<>"]/g, (c) => ESCAPES[c])

// what is left of a mark whose other half was cut away; `2**3` is none
const CUT_LINK = /\[([^\]]*)\]\([^)]*$/
const cutMarks = (text) => text.replace(/(^|[\s(])\*\*(?=\S)|\*\*(?=\s|$)|`+/g, "$1")

// `__init__` and `~/a:~/b` are names, not marks
export const isName = ({ type, raw }) => (type === "strong" && /^__\w+__$/.test(raw)) || (type === "del" && !raw.startsWith("~~"))

function walk(tokens, tag, text) {
	return tokens
		.map((token) => {
			if (token.type === "codespan") return tag("code", text(token.text))
			if (token.type === "br") return " "
			if (token.type === "escape") return text(token.text)
			const inner = () => walk(token.tokens ?? [], tag, text)
			if (isName(token)) return text(token.raw)
			if (token.type === "strong" || token.type === "em" || token.type === "del") return tag(token.type, inner())
			if (token.type === "link") return inner()
			if (token.type === "image") return text(token.text || token.href)
			return text(token.type === "html" ? token.raw : cutMarks(token.raw))
		})
		.join("")
}

function inline(text, tag, plain) {
	const line = String(text ?? "")
		.split("\n")
		.map((part) => part.replace(LEADING, "").trim())
		.filter(Boolean)
		.join(" ")
		.replace(CUT_LINK, "$1")
	return walk(marked.Lexer.lexInline(line), tag, plain)
}

// Text for a title or a row of one line, as HTML: code, bold and emphasis, nothing else. A link is its
// words, and half a mark left by a cut is not shown. Every other character is escaped.
export function renderInline(text) {
	return inline(text, (tag, inner) => `<${tag}>${inner}</${tag}>`, escapeHtml)
}

// the same words without any form, for a tooltip, a label or the window's title
export function inlineText(text) {
	return inline(text, (_, inner) => inner, (words) => words)
}

// Markdown as text to paste where it is not read, such as a mail: lists keep their dashes, a link
// its address, code its words.
export function plainText(markdown) {
	return blocks(marked.lexer(String(markdown ?? ""))).trim()
}

const indent = (text, by) => text.replace(/\n(?=[^\n])/g, `\n${by}`)

function blocks(tokens, gap = "\n\n") {
	return tokens
		.map((token) => {
			if (token.type === "space" || token.type === "def") return null
			if (token.type === "code") return token.text
			if (token.type === "hr") return "---"
			if (token.type === "blockquote") return `> ${blocks(token.tokens).replaceAll("\n", "\n> ")}`
			if (token.type === "list") {
				return token.items
					.map((item, at) => {
						const mark = token.ordered ? `${(token.start || 1) + at}. ` : "- "
						return mark + indent(blocks(item.tokens, "\n"), " ".repeat(mark.length))
					})
					.join(token.loose ? "\n\n" : "\n")
			}
			if (token.type === "table") {
				const row = (cells) => cells.map((cell) => spans(cell.tokens)).join(" | ")
				return [token.header, ...token.rows].map(row).filter((line) => line.replaceAll(/[ |]/g, "")).join("\n")
			}
			return token.tokens ? spans(token.tokens) : token.raw.trim()
		})
		.filter((block) => block !== null)
		.join(gap)
}

function spans(tokens) {
	return tokens
		.map((token) => {
			if (token.type === "br") return "\n"
			if (token.type === "codespan" || token.type === "escape") return token.text
			if (token.type === "link") {
				const words = spans(token.tokens)
				return words === token.href || token.href === `mailto:${words}` || token.href === `http://${words}` ? words : `${words} (${token.href})`
			}
			if (token.type === "image") return token.text ? `${token.text} (${token.href})` : token.href
			return token.tokens && !isName(token) ? spans(token.tokens) : token.raw
		})
		.join("")
}
