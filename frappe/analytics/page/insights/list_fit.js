// How the one table (list_table.vue) shares its width among columns. One rule for every table:
// - a figure (a number, an amount, a date) and a text read whole (an ID, a code, a short status:
//   `read_whole`) are never cut, at any width: the column is as wide as its widest value;
// - a head is never narrower than its words: it is cut, if at all, after a word ("Posting…",
//   never "Posti…"), and heads are made whole before any text is (critic 6 #19), except the head
//   of a column of codes ("INR"), which is made whole last: a long head over short codes gives
//   way before the names (critic 7 #13);
// - a text is not cut so far that two of its values read alike ("Belgaum…" twice: `distinct`,
//   the least width at which every value's cut differs) while other room can be had (critic 7 #13);
// - a text with a part that is never cut (`keep`: a period's own date before its "(to date)")
//   gives way down to that part, not below it (critic 6 #17);
// - when the table fits by squeezing, the heads are made whole first; the other texts give way, down to a least width, cut at a
//   word and whole on hover; room left makes as many texts whole as it can, the cheapest first,
//   and the cut ones share the rest; what is left after that goes to the first text column, so
//   the table fills its box and no blank grows after the last;
// - when even the least widths do not fit, the table scrolls sideways and squeezing gains
//   nothing: each text keeps its own width up to half the box (at least `cap[0]`, at most
//   `cap[1]`), so a name reads whole beside the columns it scrolls past, and two columns show;
//   the first text gives way so that no column stands across the box's edge at the start.
// Widths are in px, measured by the caller (list_table.vue measures with the cells' own fonts).

// [{ figure: bool, value: px (widest value), head: px (its head), fixed?: px, extra?: px of the
//   value that is not text (an icon), so a text's least width is its own, keep?: px of the part
//   of its values never cut, head_word?: px of its head's words cut after the first, sort?: its
//   head's sort mark, "shown" or "resting" (mark_of), code?: a column of codes read whole (its
//   head gives way first), distinct?: px a text needs so that no two of its values read alike,
//   name?: px of the first two words of the row's name (the first column of a list), lead?: a text
//   read whole as a figure is, which grows when no other text does }]
// room: the box's width; gap: between columns; pad: the row's padding, both sides; least: the
// narrowest a text column gives way to; ease: what a text is raised to once the heads are whole,
// before any text is made whole (`tight` says one is under it); cap: [least, most] px a text grows to in a table that
// scrolls, half the box between them; extra: tracks after the columns (a row's ⋯); shade: px of
// the fade over the right edge of a table that scrolls
export function plan_columns(
	columns,
	room,
	{ gap = 16, pad = 24, least = 64, ease = least, cap = [128, 256], extra = 0, shade = 0 } = {}
) {
	const n = columns.length;
	const head = (c) => Math.ceil((c.head || 0) + mark_of(c));
	// the narrowest a column goes: its head cut after its first word ("Posting…", never
	// "Posti…"), and the part of its values that is never cut
	// a row's name (`name`: px of its first two words) keeps them, or a third of the box if that
	// is less: names cut to their first word ("Agra…", "Om…") no longer tell rows apart, and the
	// table scrolls before it cuts them further (critic 7 #15, second round)
	const floor = (c) =>
		Math.max(
			Math.ceil((c.head_word ?? c.head ?? 0) + mark_of(c)),
			Math.ceil(c.keep || 0),
			c.name ? Math.ceil(Math.min(c.name, Math.floor(room / 3))) : 0
		);
	const whole = columns.map((c) =>
		c.fixed != null ? Math.ceil(c.fixed) : Math.max(Math.ceil(c.value), head(c), floor(c))
	);
	const width = columns.map((c, i) =>
		c.fixed != null
			? whole[i]
			: c.figure
			? Math.max(Math.ceil(c.value), floor(c))
			: Math.max(Math.min(whole[i], least + (c.extra || 0)), floor(c))
	);
	const most = Math.min(cap[1], Math.max(cap[0], Math.floor(room / 2)));
	const chrome = gap * Math.max(n - 1, 0) + pad + extra;
	const sum = () => width.reduce((a, b) => a + b, 0) + chrome;
	const texts = columns
		.map((c, i) => i)
		.filter((i) => !columns[i].figure && columns[i].fixed == null);
	let free = Math.floor(room) - sum();
	if (free < 0) {
		// it scrolls: every head whole but a code's, every figure whole, each text up to `most`
		const widths = columns.map((c, i) =>
			c.code
				? width[i]
				: c.fixed != null || c.figure
				? whole[i]
				: Math.max(Math.min(whole[i], most + (c.extra || 0)), head(c), floor(c))
		);
		// a column the box's edge would cut in two reads as a cut head and a cut figure ("Net Sale",
		// "24-11-202"): the first text gives way, down to its least, so that the columns it shows
		// at the start end inside the box (critic 7, dashboards #14)
		const t = texts[0];
		if (t !== undefined && t < n - 1) {
			const low = Math.max(floor(columns[t]), Math.min(whole[t], least));
			// the fade at the edge of a table that scrolls (`shade`) lies over what is under it
			let end = Math.floor(room) - pad / 2 - shade;
			for (let i = 0; i < t; i++) end -= widths[i] + gap;
			let fits = -1;
			for (let i = t + 1; i < n; i++) {
				end -= gap + widths[i];
				if (end < low) break;
				fits = end;
			}
			if (fits >= 0) widths[t] = Math.min(widths[t], fits);
		}
		const total = widths.reduce((a, b) => a + b, 0) + chrome;
		return { widths, grow: -1, total, scroll: true };
	}
	// each text first so that no two of its values read alike, then up to `ease`, so a name reads
	// ("Sacramento…"): a head is already at least its first word ("Outstanding…"), and every name
	// of a table cut to its first word hides more than a head's last words (critic 7, dashboards
	// #14 (d))
	// the row's name (`name`) first, whole up to `most`: it tells the rows apart, and is cut after
	// the other texts, a long description's too (216's ux 3)
	const named = texts.find((i) => columns[i].name);
	if (named !== undefined) {
		const up_to = Math.min(
			whole[named],
			Math.max(width[named], most + (columns[named].extra || 0))
		);
		const take = Math.max(0, Math.min(up_to - width[named], free));
		width[named] += take;
		free -= take;
	}
	const apart = columns.map((c, i) => Math.min(whole[i], Math.max(width[i], c.distinct || 0)));
	free = fill(width, apart, texts, free);
	const eased = columns.map((c, i) =>
		Math.min(whole[i], Math.max(width[i], ease + (c.extra || 0)))
	);
	free = fill(width, eased, texts, free);
	// then the heads whole: a cut head hides what a column is; a code's head only up to its
	// values, the rest of it last
	const heads = columns.map((c, i) =>
		c.fixed != null ? width[i] : Math.max(width[i], c.code ? width[i] : head(c))
	);
	free = fill(
		width,
		heads,
		columns.map((c, i) => i),
		free
	);
	const tight = texts.some((i) => width[i] < eased[i]);
	// then as many texts whole as the room allows, the cheapest first; the rest share what is left
	for (const i of [...texts].sort((a, b) => whole[a] - width[a] - (whole[b] - width[b]))) {
		const need = whole[i] - width[i];
		if (need > free) break;
		width[i] = whole[i];
		free -= need;
	}
	free = fill(width, whole, texts, free);
	// last, a code's head whole
	fill(
		width,
		columns.map((c, i) => (c.code ? whole[i] : width[i])),
		columns.map((c, i) => i),
		free
	);
	const cut = texts.find((i) => width[i] < whole[i]);
	// with every text read whole, the first text (`lead`) takes what is left, so a leading figure
	// ("Id") does not stand right of a blank
	const lead = columns.findIndex((c) => c.lead);
	// else the first without a width of its own: a row number keeps its width
	const loose = columns.findIndex((c) => c.fixed == null);
	const grow = cut ?? texts[0] ?? (lead >= 0 ? lead : loose >= 0 ? loose : n ? 0 : -1);
	return { widths: width, grow, total: sum(), scroll: sum() > Math.floor(room), tight };
}

// the room a head's sort mark takes beside its words: a sort head's arrow and its gap (14px and
// 4px) when the arrow shows (the column sorted by, a number's head where it leads); only the gap
// when it shows on hover alone, over the gap after the head ("resting", list_table.vue): an arrow
// nobody sees does not cut a head or make a table scroll (critic 6 #17); none on a plain head
export function mark_of(c) {
	return c.sort === "shown" ? 18 : c.sort === "resting" ? 4 : 0;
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

// the least width at which no two values of a text column read alike once cut at a word
// (`cut_at_word`), up to the widest value; at most `most` values are compared
export function distinct_width(values, width, { most = 200 } = {}) {
	const texts = [...new Set(values.filter((v) => v != null && v !== "").map(String))].slice(
		0,
		most
	);
	if (texts.length < 2) return 0;
	const as_cut = (v, room) => cut_at_word(v, room, width) ?? (width(v) <= room ? v : "…");
	// the widths where a cut changes: each value's words with "…", and each value whole
	const stops = new Set();
	for (const v of texts) {
		stops.add(Math.ceil(width(v)));
		let kept = "";
		for (const word of v.split(/(?<=\s)/)) {
			kept += word;
			stops.add(Math.ceil(width(`${kept.trimEnd()}…`)));
		}
	}
	// more room never makes two cuts alike: the least stop where they differ, by halves
	const sorted = [...stops].sort((a, b) => a - b);
	const apart = (room) => new Set(texts.map((v) => as_cut(v, room))).size === texts.length;
	let [lo, hi] = [0, sorted.length - 1];
	if (!apart(sorted[hi])) return sorted[hi];
	while (lo < hi) {
		const mid = (lo + hi) >> 1;
		if (apart(sorted[mid])) hi = mid;
		else lo = mid + 1;
	}
	return sorted[lo];
}

// a text read whole, as a figure: one word each (an ID, a code) up to 32 letters, or short (a
// status) up to 14; cut, it says nothing (ticket 142, F-40)
export function read_whole(values) {
	return whole_kind(values) != null;
}

// which kind of text read whole: "code" (one word each, up to 32 letters: never cut) or "short"
// (up to 14 letters: a status, but also a short name, "Kaveri Traders"; whole while the table
// fits, a text that gives way before the table would scroll, critic 6 #17), else null
export function whole_kind(values) {
	const texts = values.filter((v) => v != null && v !== "").map((v) => String(v).trim());
	if (!texts.length) return null;
	const longest = Math.max(...texts.map((v) => v.length));
	if (longest <= 32 && texts.every((v) => !/\s/.test(v))) return "code";
	return longest <= 14 ? "short" : null;
}
