// A result of two groupings laid out as a table of rows by columns (choice 20): the drawing of what
// the Table would do with `options.Table.across` (the grouping that becomes columns). The engine's
// result is the same long rows either way; only the table reshapes them.
//   rows      [{ [down]: "Agra Builders", [across]: "Jun", [value]: 120000, currency?: "INR" }]
//   down      the grouping read down (a row each)
//   across    the grouping read across (a column each), in the order its values first come
//   value     the number in each cell
// A row's total adds its cells; a row is of one currency, since a currency grouping is part of
// `down` when the result holds two (grammar U1: never one sum of two currencies). The total row
// adds a column down, so with two currencies it is one total row per currency.

export function pivot(rows, { down, across, value, currency = null }) {
	const columns = [];
	const by_row = new Map();
	for (const r of rows) {
		const col = r[across];
		if (!columns.includes(col)) columns.push(col);
		const cur = currency ? r[currency] ?? null : null;
		const key = JSON.stringify([r[down], cur]);
		if (!by_row.has(key))
			by_row.set(key, { key, label: r[down], currency: cur, cells: {}, total: 0 });
		const row = by_row.get(key);
		const v = Number(r[value]) || 0;
		row.cells[col] = (row.cells[col] || 0) + v;
		row.total += v;
	}
	const out_rows = [...by_row.values()];
	const currencies = [...new Set(out_rows.map((r) => r.currency))];
	const totals = currencies.map((cur) => {
		const cells = {};
		let total = 0;
		for (const r of out_rows.filter((x) => x.currency === cur))
			for (const col of columns) {
				// a column with no row of this currency has no total in it, not a 0
				if (r.cells[col] === undefined) continue;
				cells[col] = (cells[col] || 0) + r.cells[col];
				total += r.cells[col];
			}
		return { key: "total:" + cur, currency: cur, cells, total };
	});
	return { columns, rows: out_rows, totals };
}

// the currencies a result's rows are in: more than one refuses a sum across them (U1)
export function currencies_of(rows, currency) {
	return [...new Set(rows.map((r) => r[currency]).filter(Boolean))];
}
