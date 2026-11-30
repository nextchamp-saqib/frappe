// Which cards of a dashboard stand in a row of numbers only, so they take the row's height: a row
// of numbers stands level, while a number beside a chart stays as tall as its figure. Rows are
// found as the grid flows them: each card where it fits, else on a new row. The grid has 12 columns;
// a Third and a Quarter take half of it below a wide container (dashboard_screen's CSS).
const SPANS = {
	wide: { Full: 12, Half: 6, Third: 4, Quarter: 3 },
	mid: { Full: 12, Half: 6, Third: 6, Quarter: 6 },
};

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
