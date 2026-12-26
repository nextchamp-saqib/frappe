import DOMPurify from "dompurify"
import hljs from "highlight.js/lib/common"
import { Marked, marked, Parser, Renderer } from "marked"

import { escapeHtml, isName } from "./inline.js"

const table = {
	table(token) {
		let html = Renderer.prototype.table.call(this, token)
		// a header-less table arrives as `| | |`: skip the empty strip
		if (token.header.every((cell) => !cell.text.trim())) html = html.replace(/<thead>[\s\S]*?<\/thead>\n?/, "")
		// a table segment's wrapper is drawn by MarkdownContent
		return token.segment ? html : `<div class="flow-md-table">${html}</div>\n`
	},
}

marked.setOptions({ gfm: true, breaks: false })
marked.use({ renderer: table })

// Text somebody typed: each of its lines is a line, and nothing of it is lost to the form. A tag shows
// as it was typed, and so does a name such as `__init__`.
const typed = new Marked({ gfm: true, breaks: true })
const unlessName = (kind) =>
	function (token) {
		return isName(token) ? escapeHtml(token.raw) : Renderer.prototype[kind].call(this, token)
	}
typed.use({
	renderer: {
		...table,
		html(token) {
			const text = escapeHtml(token.raw.trimEnd()).replaceAll("\n", "<br>")
			return token.block ? `<p>${text}</p>\n` : text
		},
		strong: unlessName("strong"),
		del: unlessName("del"),
	},
})

// a skill command in typed text, which shows in blue
export const markSkill = (command) => `\uE000${command}\uE001`
const drawSkills = (html) => html.replace(/\uE000(\/skill:[^\s<>"&]+)\uE001/g, '<span class="text-ink-blue-6">$1</span>').replace(/[\uE000\uE001]/g, "")

// only the renderer's own class: the model's could pull in the app's styles (a fixed overlay)
DOMPurify.addHook("uponSanitizeAttribute", (node, data) => {
	if (data.attrName === "class") data.keepAttr = data.attrValue === "flow-md-table"
})

DOMPurify.addHook("afterSanitizeAttributes", (node) => {
	// an image loads as soon as it renders, sending whatever its URL carries: it becomes a link
	const src = node.tagName === "IMG" ? node.getAttribute("src") : null
	if (src && !/^data:/i.test(src)) {
		const label = node.getAttribute("alt") || src
		// links don't nest: inside one, the image leaves just its label
		if (node.closest("a")) return node.replaceWith(label)
		const link = node.ownerDocument.createElement("a")
		link.setAttribute("href", src)
		link.textContent = label
		node.replaceWith(link)
		node = link
	}
	if (node.tagName === "A") {
		node.setAttribute("target", "_blank")
		node.setAttribute("rel", "noopener noreferrer")
	}
})

// model text can carry injected HTML: nothing in it may restyle the page or fetch on render
function sanitize(html) {
	return DOMPurify.sanitize(html, {
		USE_PROFILES: { html: true },
		FORBID_TAGS: ["style", "form", "input", "button", "video", "audio", "source", "track", "picture"],
		FORBID_ATTR: ["style", "srcset", "background"],
	})
}

export function renderMarkdown(text) {
	return sanitize(marked.parse(text ?? ""))
}

// Markdown split at top-level code blocks, so each one can render as a real
// component (header, copy button, highlighting) instead of raw HTML:
//   {type: "html", html}          sanitized rendered markdown
//   {type: "code", code, lang}    fenced or indented code block
//   {type: "table", html}         table without its scroll wrapper
//   {type: "list", ordered, start, items}  a list holding code (or, with `foldLists`, a long one); each item is segments
//   {type: "quote", segments}     a quote holding code
// `asTyped` is for text a person typed, see above.
// `foldLists`: a top-level list longer than this many items is a segment too, so the page can fold it
export function renderMarkdownSegments(text, { asTyped = false, foldLists = 0 } = {}) {
	const reader = asTyped ? typed : marked
	return segmentTokens(reader.lexer(text ?? ""), true, reader, foldLists)
}

const draw = (html, reader) => (reader === typed ? drawSkills(sanitize(html)) : sanitize(html))
const hasCode = (token) => token.type === "code" || (token.items ?? token.tokens ?? []).some(hasCode)

// `top` is false inside a tight list item, whose text marked leaves unwrapped
function segmentTokens(tokens, top, reader, foldLists = 0) {
	const segments = []
	let pending = []
	const flush = () => {
		if (!pending.length) return
		const html = draw(new Parser({ ...reader.defaults }).parse(pending, top), reader)
		pending = []
		// blank-line tokens between code blocks render as whitespace-only chunks
		if (html.trim()) segments.push({ type: "html", html })
	}
	for (const token of tokens) {
		if (token.type === "code") {
			flush()
			segments.push({ type: "code", code: reader === typed ? token.text.replace(/[\uE000\uE001]/g, "") : token.text, lang: token.lang?.split(/\s+/)[0] || null })
		} else if (token.type === "table") {
			flush()
			segments.push({ type: "table", html: draw(new Parser({ ...reader.defaults }).parse([{ ...token, segment: true }]), reader) })
		} else if (token.type === "list" && (hasCode(token) || (foldLists && top && token.items.length > foldLists && !token.items.some((item) => item.task)))) {
			flush()
			const items = token.items.map((item) => segmentTokens(item.tokens, item.loose, reader))
			segments.push({ type: "list", ordered: token.ordered, start: token.start === "" ? 1 : token.start, items })
		} else if (token.type === "blockquote" && hasCode(token)) {
			flush()
			segments.push({ type: "quote", segments: segmentTokens(token.tokens, true, reader) })
		} else {
			pending.push(token)
		}
	}
	flush()
	return segments
}

// hljs escapes the source itself, so the returned HTML is v-html safe.
export function highlightCode(code, lang) {
	if (lang && hljs.getLanguage(lang)) {
		try {
			return hljs.highlight(code, { language: lang }).value
		} catch {
			// unregistered grammar edge case — fall through to plain text
		}
	}
	return escapeHtml(code)
}
