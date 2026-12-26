import assert from "node:assert/strict"
import test from "node:test"

import { inlineText, plainText, renderInline } from "../src/inline.js"

test("a title keeps code, bold and emphasis, and nothing else", () => {
	assert.equal(renderInline("## Fix `a<b>` in **charts**, *now*"), "Fix <code>a&lt;b&gt;</code> in <strong>charts</strong>, <em>now</em>")
	assert.equal(renderInline('- [the page](javascript:alert(1)) <img src=x onerror="y">'), 'the page &lt;img src=x onerror=&quot;y&quot;&gt;')
	assert.equal(renderInline("![shot](http://x/y.png)"), "shot")
	assert.equal(renderInline("one\n- two\n\n> three"), "one two three")
	assert.equal(renderInline(null), "")
})

test("half a mark left by a cut does not show, and a name is no mark", () => {
	assert.equal(inlineText("Keep **the old na…"), "Keep the old na…")
	assert.equal(inlineText("Run `bench mig…"), "Run bench mig…")
	assert.equal(inlineText("See [the pull request](https://github.com/fr…"), "See the pull request")
	assert.equal(inlineText("`x` in __init__.py, 2**3, snake_case_name"), "x in __init__.py, 2**3, snake_case_name")
	assert.equal(inlineText("R&D: 1 < 2"), "R&D: 1 < 2")
})

test("Markdown becomes text to paste where it is not read", () => {
	const text = "Hello,\n\nthe **fix** is in `v15`:\n\n1. Open [the page](https://x.io/a)\n2. Run\n   ```\n   bench migrate\n   ```\n\n- one\n  - two\n\n| a | b |\n| --- | --- |\n| 1 | 2 |\n\nhttps://x.io"
	assert.equal(
		plainText(text),
		"Hello,\n\nthe fix is in v15:\n\n1. Open the page (https://x.io/a)\n2. Run\n   bench migrate\n\n- one\n  - two\n\na | b\n1 | 2\n\nhttps://x.io",
	)
	assert.equal(plainText("Dear all,\nthanks & bye"), "Dear all,\nthanks & bye")
})
