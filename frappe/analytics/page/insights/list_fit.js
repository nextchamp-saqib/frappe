// How the one table (list_table.vue) shares its width among columns. One rule for every table:
// - a figure (a number, an amount, a date) and a text read whole (an ID, a code, a short status:
//   `read_whole`) are never cut, at any width: the column is as wide as its widest value;
// - when the table fits by squeezing, the other texts give way, down to a least width, cut at a
//   word and whole on hover; room left makes as many texts whole as it can, the cheapest first,
//   and the cut ones share the rest; then it goes to heads that are cut; what is left after that
//   goes to the first text column, so the table fills its box and no blank grows after the last;
// - when even the least widths do not fit, the table scrolls sideways and squeezing gains
//   nothing: each text keeps its own width up to `cap`, and no head is cut.
// Widths are in px, measured by the caller (list_table.vue measures with the cells' own fonts).

// [{ figure: bool, value: px (widest value), head: px (its head), fixed?: px, extra?: px of the
//   value that is not text (an icon), so a text's least width is its own }]
// room: the box's width; gap: between columns; pad: the row's padding, both sides; least: the
// narrowest a text column gives way to; head_least: the narrowest a head is cut to; cap: the
// widest a text grows to in a table that scrolls; extra: tracks after the columns (a row's ⋯)
export function plan_columns(
	columns,
	room,
	{ gap = 16, pad = 24, least = 64, head_least = 64, cap = 128, extra = 0 } = {}
) {
	const n = columns.length;
	// a head keeps a few letters however narrow its values ("Sales I…", not "S…")
	const said = (c) => Math.min(Math.ceil(c.head || 0), head_least);
	const whole = columns.map((c) =>
		Math.max(Math.ceil(c.fixed ?? c.value), c.fixed != null ? 0 : said(c))
	);
	const width = columns.map((c, i) =>
		c.fixed != null || c.figure
			? whole[i]
			: Math.max(Math.min(whole[i], least + (c.extra || 0)), said(c))
	);
	const chrome = gap * Math.max(n - 1, 0) + pad + extra;
	const sum = () => width.reduce((a, b) => a + b, 0) + chrome;
	const texts = columns
		.map((c, i) => i)
		.filter((i) => !columns[i].figure && columns[i].fixed == null);
	let free = Math.floor(room) - sum();
	if (free < 0) {
		const widths = columns.map((c, i) =>
			c.fixed != null
				? whole[i]
				: Math.max(
						c.figure ? whole[i] : Math.min(whole[i], cap + (c.extra || 0)),
						Math.ceil(c.head || 0)
				  )
		);
		const total = widths.reduce((a, b) => a + b, 0) + chrome;
		return { widths, grow: -1, total, scroll: true };
	}
	// as many texts whole as the room allows, the cheapest first; the rest share what is left
	for (const i of [...texts].sort((a, b) => whole[a] - width[a] - (whole[b] - width[b]))) {
		const need = whole[i] - width[i];
		if (need > free) break;
		width[i] = whole[i];
		free -= need;
	}
	free = fill(width, whole, texts, free);
	const heads = columns.map((c, i) => Math.max(whole[i], c.fixed ?? Math.ceil(c.head || 0)));
	free = fill(
		width,
		heads,
		columns.map((c, i) => i).filter((i) => columns[i].fixed == null),
		free
	);
	const cut = texts.find((i) => width[i] < whole[i]);
	const grow = cut ?? texts[0] ?? (n ? 0 : -1);
	return { widths: width, grow, total: sum(), scroll: sum() > Math.floor(room) };
}

// raise the narrowest of `which` together, each up to its target, while there is room
function fill(width, target, which, free) {
	for (;;) {
		const open = which.filter((i) => width[i] < target[i]);
		if (free <= 0 || !open.length) return free;
		const low = Math.min(...open.map((i) => width[i]));
		const group = open.filter((i) => width[i] === low);
		const above = open.map((i) => width[i]).filter((w) => w > low);
		const cap = Math.min(...group.map((i) => target[i]), ...above);
		const step = Math.min(cap - low, Math.floor(free / group.length));
		if (step <= 0) return free;
		for (const i of group) width[i] = Math.min(width[i] + step, target[i]);
		free -= step * group.length;
	}
}

// the grid's tracks: each column its width, and the one that grows takes what is left
export function plan_tracks({ widths, grow }) {
	return widths.map((w, i) => (i === grow ? `minmax(${w}px, 1fr)` : `${w}px`));
}

// a text cut at a word to fit `room` px, with an ellipsis; null when it fits whole. A first word
// wider than the room is left to the cell's own ellipsis
export function cut_at_word(text, room, width) {
	if (width(text) <= room) return null;
	const words = String(text).split(/(?<=\s)/);
	let kept = "";
	for (const word of words) {
		const next = (kept + word).replace(/[\s,;:&·\-–—(/]+$/, "");
		if (width(`${next}…`) > room) break;
		kept += word;
	}
	const head = kept.replace(/[\s,;:&·\-–—(/]+$/, "");
	return head ? `${head}…` : null;
}

// a text read whole, as a figure: one word each (an ID, a code) up to 32 letters, or short (a
// status) up to 14; cut, it says nothing (ticket 142, F-40)
export function read_whole(values) {
	const texts = values.filter((v) => v != null && v !== "").map((v) => String(v).trim());
	if (!texts.length) return false;
	const longest = Math.max(...texts.map((v) => v.length));
	return longest <= 14 || (longest <= 32 && texts.every((v) => !/\s/.test(v)));
}
