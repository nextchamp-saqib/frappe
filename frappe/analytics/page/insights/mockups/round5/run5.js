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

// The site's Desk users and their roles, so that who reads a Dataset is counted once per person
// (choice 26). Three are System Managers; ToDo shows everyone else only their own ToDos; three
// Sales Users are held to one Company by User Permissions.
const NAMES = [
	"Meera Iyer",
	"Ravi Menon",
	"Ana Costa",
	"Jon Park",
	"Li Wei",
	"Sara Khan",
	"Omar Haddad",
	"Priya Nair",
	"Tom Berg",
	"Aiko Sato",
	"Lucas Silva",
	"Nina Roy",
	"Dev Patel",
	"Ella Novak",
	"Kofi Mensah",
	"Lena Vogel",
	"Arjun Rao",
	"Maya Cohen",
	"Ivan Petrov",
	"Zara Ahmed",
	"Noah Brooks",
	"Hana Kim",
	"Felix Wong",
	"Ines Duarte",
	"Sam Okafor",
	"Rhea Kapoor",
	"Leo Martin",
	"Tara Singh",
	"Yusuf Demir",
	"Clara Lind",
	"Raj Malhotra",
	"Eva Horvat",
	"Ben Adler",
	"Mira Shah",
	"Paulo Reis",
	"Asha Pillai",
	"Karl Weber",
	"Lina Haddad",
	"Victor Lam",
	"Grace Liu",
	"Elias Frank",
];
const SPANS = {
	"Projects User": [0, 11],
	"Sales User": [10, 23],
	"Accounts User": [20, 25],
	"Support Team": [26, 33],
	"Report Manager": [34, 36],
	"Dashboard Manager": [37, 38],
};
const SYSTEM_MANAGERS = new Set([0, 39, 40]);
const ONE_COMPANY = new Set([10, 12, 20]);
export const ROSTER = NAMES.map((name, i) => ({
	name,
	roles: [
		"Desk User",
		...Object.entries(SPANS)
			.filter(([, [a, b]]) => i >= a && i <= b)
			.map(([r]) => r),
		...(SYSTEM_MANAGERS.has(i) ? ["System Manager"] : []),
	],
	// what limits them on the DocTypes each sample Dataset reads
	limited: { assignments: !SYSTEM_MANAGERS.has(i), invoices: ONE_COMPANY.has(i) },
}));

/** The people who hold any of `roles`, each once. */
export function readers_of(roles, roster = ROSTER) {
	return roster.filter((p) => p.roles.some((r) => roles.includes(r)));
}
/** Of `people`, those whom the DocTypes Dataset `key` reads show fewer rows than it gives. */
export function limited_of(people, key) {
	return people.filter((p) => p.limited[key]);
}
