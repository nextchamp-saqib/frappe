// What a run of a query gives on the fifth round's sample, and how a column and a cell are said
// (ticket 179). No imports, so the node tests read it as it is.

/** What an item, a head or a cell says a column is: "Link · User", "Currency · company_currency". */
export function type_words(c) {
	if (c.fieldtype === "Link") return c.options ? `Link · ${c.options}` : "Link";
	if (c.fieldtype === "Currency") return c.options ? `Currency · ${c.options}` : "Currency";
	return c.fieldtype;
}

/**
 * What running a query gives, on the sample: { refused } with a REFUSALS key, { empty: true }, or
 * { dataset } with the key of the Dataset whose rows it gives. A query the sample does not know
 * gives { unknown: true }.
 */
export function run(sql) {
	const text = String(sql || "")
		.replace(/--[^\n]*/g, "")
		.trim();
	if (!text) return { empty: true };
	if (/^(update|delete|insert|replace|alter|drop|create|truncate|rename|grant)\b/i.test(text))
		return { refused: "write" };
	if (/^with\b/i.test(text)) return { refused: "with" };
	if (!/^select\b/i.test(text)) return { refused: "write" };
	if (/`tabVersion`\s+\w+\s+join/i.test(text)) return { refused: "timeout" };
	if (/from\s+`tabVersion`/i.test(text) && !/\b(where|group\s+by|limit)\b/i.test(text))
		return { refused: "row_cap" };
	if (/`tabToDo`/i.test(text)) return { dataset: "assignments" };
	if (/`tabSales Invoice`/i.test(text)) return { dataset: "invoices" };
	if (/`tabActivity Log`/i.test(text)) return { dataset: "sign_ins" };
	return { unknown: true };
}

/** A cell as the result shows it: an amount in its row's currency, a date as the site writes it. */
export function cell(column, row) {
	const v = row[column.fieldname];
	if (v === null || v === undefined || v === "") return "";
	if (column.fieldtype === "Currency") {
		const code = row[column.options] || column.options;
		const sign = { INR: "₹", USD: "$", EUR: "€" }[code] || "";
		const locale = code === "INR" ? "en-IN" : "en-US";
		return `${sign} ${Number(v).toLocaleString(locale, {
			minimumFractionDigits: 2,
			maximumFractionDigits: 2,
		})}`.trim();
	}
	if (column.fieldtype === "Date") {
		const [y, m, d] = String(v).split("-");
		return `${d}-${m}-${y}`;
	}
	if (column.fieldtype === "Int" || column.fieldtype === "Float")
		return Number(v).toLocaleString("en-IN");
	return String(v);
}
