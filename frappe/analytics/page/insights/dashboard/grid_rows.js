// Which cards of a dashboard stand in a row of numbers only, so they take the row's height: a row
// of numbers stands level, while a number beside a chart stays as tall as its figure. Rows are
// found as the grid flows them: each card where it fits, else on a new row. The grid has 12 columns;
// a Third and a Quarter take half of it below a wide container (dashboard_screen's CSS).
const SPANS = {
	wide: { Full: 12, Half: 6, Third: 4, Quarter: 3 },
	mid: { Full: 12, Half: 6, Third: 6, Quarter: 6 },
};

/** The width a chart takes when it is put on a dashboard, at every door (Add Chart, Add to
 * Dashboard): a number a quarter of the row, as Insights' number cards do; a table or a list the
 * whole row, as the seeded dashboards have theirs, so its columns read whole and a short card beside
 * it leaves no blank under itself (critic 7 #5); any other chart half. */
export function card_width(chart_type) {
	if (chart_type === "Number") return "Quarter";
	if (chart_type === "Table" || chart_type === "List") return "Full";
	return "Half";
}

export function number_rows(items, is_number, layout = "wide") {
	const spans = SPANS[layout];
	const rows = [];
	let row = [];
	let used = 0;
	for (const item of items) {
		const span = spans[item.width] || spans.Half;
		if (used + span > 12) {
			rows.push(row);
			row = [];
			used = 0;
		}
		row.push(item);
		used += span;
	}
	if (row.length) rows.push(row);
	return new Set(
		rows
			.filter((r) => r.length > 1 && r.every(is_number))
			.flat()
			.map((item) => item._key)
	);
}

/** How far down each figure of a row moves so that the row's figures stand on one line: `tops` is
 * where each card's first figure's line ends, below its card's own top (its foot is near its
 * baseline at every size the figure takes); the lowest stays, the others move to it. */
export function figure_pads(tops) {
	const lowest = Math.max(...tops);
	return tops.map((top) => Math.max(0, Math.round((lowest - top) * 2) / 2));
}

// the numbers of a row stand on one line, whatever each card holds above its figure (a subtitle
// of one line or three, a company named over a figure), in a row of numbers (`number_rows`) or
// beside a chart (critic 5 #14, #15). Measured, once a frame, for the whole grid: every card
// starts at its row's top, so a row is the cards that start at one height.
const waiting = new WeakSet();
export function level_figures(grid) {
	if (!grid || waiting.has(grid)) return;
	waiting.add(grid);
	requestAnimationFrame(() => {
		waiting.delete(grid);
		const items = [...grid.children].filter((el) => el.querySelector("[data-number-open]"));
		const figure_of = (el) => el.querySelector("[data-number-open]");
		for (const el of items) figure_of(el).style.paddingTop = "";
		const rows = new Map();
		for (const el of items) {
			if (!el.querySelector("[data-figure]")) continue;
			const top = Math.round(el.getBoundingClientRect().top);
			if (!rows.has(top)) rows.set(top, []);
			rows.get(top).push(el);
		}
		for (const row of rows.values()) {
			if (row.length < 2) continue;
			const feet = row.map(
				(el) =>
					el.querySelector("[data-figure]").getBoundingClientRect().bottom -
					el.getBoundingClientRect().top
			);
			figure_pads(feet).forEach((pad, k) => {
				if (pad) figure_of(row[k]).style.paddingTop = `${pad}px`;
			});
		}
	});
}
