// Fixed sample data for the gallery (ticket 91): the builder's primitives in each state, the
// same on every load, so a pair sheet of a cell can be made again. Not translated: no person
// meets it, as the reference page's.
import { LINKED_FIELDS, SALES_INVOICE_FIELDS, SOURCES } from "../mockups/sample.js";

// two fields of one name are told apart by their hint (P3)
function as_option(f) {
	const company = f.label.endsWith(" (Company Currency)");
	const label = company ? f.label.replace(" (Company Currency)", "") : f.label;
	const hint =
		f.currency === "company"
			? "Company Currency"
			: f.currency === "document"
			? "Invoice Currency"
			: "";
	return { key: f.fieldname, label, icon: f.icon, hint, field: { ...f, label } };
}
export const FIELDS = SALES_INVOICE_FIELDS.map(as_option);
const by_key = Object.fromEntries(FIELDS.map((o) => [o.key, o]));

const WORDS = [
	"Agra",
	"Balaji",
	"Coastal",
	"Deccan",
	"Eastern",
	"Ganga",
	"Harbor",
	"Indus",
	"Jaipur",
	"Kaveri",
	"Konark",
	"Lotus",
	"Malabar",
	"Narmada",
	"Orchid",
	"Pioneer",
	"Quartz",
	"Royal",
	"Sunrise",
	"Teak",
];
const KINDS = [
	"Builders",
	"Traders",
	"Cables",
	"Hardware",
	"Logistics",
	"Foods",
	"Textiles",
	"Motors",
	"Pharma",
	"Electricals",
];
const PLACES = ["", " Pvt Ltd", " & Sons", " LLP", " Co", " Industries"];
// 1,200 customers: a checklist of a Link with more than fits
export const CUSTOMERS = [];
for (const p of PLACES)
	for (const w of WORDS) for (const k of KINDS) CUSTOMERS.push(`${w} ${k}${p}`);

const CHOICES = {
	Customer: CUSTOMERS,
	Territory: [
		"North India",
		"South India",
		"West India",
		"East India",
		"Rest Of The World",
		"United States",
	],
	Company: ["Kaveri Traders", "Harbor Supply"],
	"Customer Group": ["Commercial", "Government", "Individual", "Non Profit"],
	Currency: ["INR", "USD"],
};
export function condition_level(o) {
	const f = o.field;
	return {
		kind: "condition",
		title: f.label,
		field: {
			label: f.label,
			fieldtype: f.fieldtype,
			choices: f.choices || CHOICES[f.options] || [],
			// as the builder's: a Link's and a Select's words, and whether it is set (ticket 112)
			contains: ["Link", "Select"].includes(f.fieldtype),
			set: true,
		},
		or: true,
	};
}

// a Link's own fields, one step deeper (→), and its paths for a search; a pick there does what
// a pick at the top does: a filter goes on to its condition, a grouping is picked
function linked(o, mode) {
	const fields = LINKED_FIELDS[o.field.options] || [];
	if (!fields.length) return null;
	return () => ({
		title: `Fields of ${o.label}`,
		placeholder: `Search the fields of ${o.label}`,
		noun: "field",
		groups: [
			{
				label: o.label,
				items: fields.map((f) => with_steps({ ...as_option(f), label: f.label }, mode)),
			},
		],
	});
}
function with_steps(o, mode) {
	const out = { ...o };
	if (mode === "filter") out.next = () => condition_level(o);
	const into = linked(o, mode);
	if (into && mode !== "value") out.into = into;
	return out;
}
const linked_paths = (mode) =>
	FIELDS.flatMap((o) =>
		(LINKED_FIELDS[o.field.options] || []).map((f) =>
			with_steps(
				{ ...as_option(f), key: f.fieldname, label: `${o.label} › ${f.label}` },
				mode
			)
		)
	);

// the field picker of Filters ("filter": a pick goes on to its condition) or Group By
export function field_level(mode = "filter", { title = "", placeholder } = {}) {
	const often = FIELDS.filter((o) => o.field.common);
	const rest = FIELDS.filter((o) => !o.field.common);
	return {
		title,
		placeholder: placeholder || (mode === "filter" ? "Filter by…" : "Group by…"),
		noun: "field",
		groups: [
			{ label: "Often used", items: often.map((o) => with_steps(o, mode)) },
			{ label: "Sales Invoice", items: rest.map((o) => with_steps(o, mode)) },
		],
		search_only: linked_paths(mode),
	};
}

// 5,000 accounts in five groups: a list of thousands
const ROOTS = ["Assets", "Liabilities", "Equity", "Income", "Expenses"];
const HEADS = [
	"Bank",
	"Cash",
	"Debtors",
	"Stock",
	"Tax",
	"Sales",
	"Freight",
	"Rent",
	"Salary",
	"Interest",
];
export const ACCOUNTS = ROOTS.map((root, r) => ({
	label: root,
	items: Array.from({ length: 1000 }, (_, k) => {
		const n = (r + 1) * 10000 + k;
		return {
			key: `acc-${n}`,
			label: `${n} - ${HEADS[k % HEADS.length]} ${Math.floor(k / 10) + 1} - KT`,
			icon: "lucide-landmark",
		};
	}),
}));
export const account_level = () => ({
	placeholder: "Pick an account",
	noun: "account",
	groups: ACCOUNTS,
});

const LONG =
	"Outstanding amount in the company's currency after every advance and credit note is allocated";
export const long_level = () => ({
	placeholder: "Pick a field",
	noun: "field",
	groups: [
		{
			label: "Sales Invoice",
			items: [
				{ key: "long1", label: LONG, icon: "lucide-hash" },
				{
					key: "long2",
					label: "Grand Total (Company Currency) — the total of every item row, taxes and charges included",
					icon: "lucide-hash",
					hint: "Company Currency",
				},
				{
					key: "long3",
					label: "Grand Total (Company Currency) — the total of every item row, taxes and charges included",
					icon: "lucide-hash",
					hint: "Invoice Currency",
				},
				{ key: "net", label: "Net Total", icon: "lucide-hash" },
			],
		},
	],
});

// a value's own conditions: each row goes by its × or Delete, the list stays open
export function removable_level() {
	const rows = ["Status is Paid", "Grand Total more than 1,00,000.00"];
	const level = () => ({
		title: "Only where…",
		noun: "condition",
		groups: [
			{
				label: "",
				items: [
					...rows.map((label, i) => ({
						key: `where:${i}`,
						label,
						icon: i ? "lucide-hash" : "lucide-list",
						remove: () => {
							rows.splice(i, 1);
							return rows.length ? level() : null;
						},
					})),
					{ key: "where:add", label: "And where…", icon: "lucide-plus" },
				],
			},
		],
	});
	return level();
}
export const disabled_level = () => ({
	placeholder: "Group by…",
	noun: "field",
	groups: [
		{
			label: "Sales Invoice",
			items: [
				{ key: "customer", label: "Customer", icon: "lucide-link" },
				{
					key: "status",
					label: "Status",
					icon: "lucide-list",
					disabled: true,
					title: "Status is grouped already",
				},
				{ key: "territory", label: "Territory", icon: "lucide-link" },
			],
		},
	],
});
export const empty_level = () => ({
	placeholder: "Pick a saved metric",
	noun: "metric",
	empty: "No saved metrics read Sales Invoice yet",
	groups: [],
});
export const loading_level = () => ({
	placeholder: "Filter by…",
	loading: "Loading the fields of Sales Invoice…",
	groups: [],
});
export const failed_level = (retry) => ({
	placeholder: "Filter by…",
	error: "Could not load the fields of Sales Invoice. The site did not answer.",
	retry,
	groups: [],
});

// the Source picker: metrics and the often-explored DocTypes first (T1, P4)
export function source_level() {
	const often = SOURCES.often.map((d) => ({ key: d, label: d, icon: "lucide-file-text" }));
	const metrics = SOURCES.metrics.map((m) => ({
		key: `metric:${m.label}`,
		label: m.label,
		icon: "lucide-gauge",
		hint: m.hint,
	}));
	const modules = Object.entries(SOURCES.modules).map(([label, ds]) => ({
		label,
		items: ds
			.filter((d) => !SOURCES.often.includes(d))
			.map((d) => ({ key: d, label: d, icon: "lucide-file-text" })),
	}));
	return {
		placeholder: "Search DocTypes and metrics",
		noun: "DocType or metric",
		hints: "always",
		groups: [
			{ label: "Often explored", items: often },
			{ label: "Saved metrics", items: metrics },
			...modules,
		],
	};
}

// Values: Count picks at once; "Sum of…" goes on to its field; a formula is an editor step
const numbers = FIELDS.filter((o) => ["Currency", "Float", "Int"].includes(o.field.fieldtype));
export function values_level() {
	const of = (verb) => () => ({
		title: `${verb} of…`,
		placeholder: `${verb} of…`,
		noun: "number field",
		groups: [
			{
				label: "Sales Invoice",
				items: numbers.map((o) => ({ ...o, key: `${verb}:${o.key}` })),
			},
		],
	});
	return {
		placeholder: "Add a value…",
		noun: "value",
		groups: [
			{
				label: "",
				items: [
					{ key: "count", label: "Count of invoices", icon: "lucide-hash" },
					{
						key: "sum",
						label: "Sum of…",
						icon: "lucide-sigma",
						next: of("Sum"),
						// the item a pick makes reads "Sum of Grand Total", with its currency
						name: (f) => `Sum of ${f.label}`,
					},
					{
						key: "avg",
						label: "Average of…",
						icon: "lucide-divide",
						next: of("Average"),
						name: (f) => `Average of ${f.label}`,
					},
					{
						key: "days",
						label: "New column: days between…",
						icon: "lucide-calendar-range",
						next: () => ({ kind: "editor", title: "Days between two dates" }),
					},
				],
			},
		],
	};
}
export const date_fields = () => ({
	title: "Pick a date",
	placeholder: "Search the date fields",
	noun: "date field",
	groups: [
		{
			label: "Sales Invoice",
			items: FIELDS.filter((o) => ["Date", "Datetime"].includes(o.field.fieldtype)),
		},
	],
});

export const field = (key) => by_key[key];

// the site's number formats, as ifw.localhost has them: an Indian site that takes each
// currency's own format (System Settings' use_number_format_from_currency)
export const FORMATS = {
	number_format: "#,##,###.##",
	currencies: { INR: "#,##,###.##", USD: "#,###.##" },
};

// the result table
export const RESULT_COLUMNS = [
	{ key: "customer", label: "Customer", type: "text" },
	{ key: "territory", label: "Territory", type: "text" },
	{ key: "invoices", label: "Invoices", type: "count" },
	{ key: "amount", label: "Net Sales", type: "currency", currency_key: "currency" },
];
export const RESULT_ROWS = [
	{
		name: "1",
		customer: "Agra Builders",
		territory: "North India",
		invoices: 1474,
		amount: 13693670,
		currency: "INR",
	},
	{
		name: "2",
		customer: "Konark Facility Services",
		territory: "East India",
		invoices: 1395,
		amount: 9670512.5,
		currency: "INR",
	},
	{
		name: "3",
		customer: "Harbor Marine Supply Company of the Pacific Northwest, Seattle Branch",
		territory: "United States",
		invoices: 412,
		amount: 88015761.94,
		currency: "USD",
	},
	{
		name: "4",
		customer: "Sunrise Cables",
		territory: "South India",
		invoices: 98,
		amount: 455000,
		currency: "INR",
	},
	{
		name: "5",
		customer: "Jaipur Timber Works",
		territory: "",
		invoices: 7,
		amount: 0,
		currency: "INR",
	},
	{
		name: "6",
		customer: "Om Electricals & Hardware",
		territory: "West India",
		invoices: 1,
		amount: 12500.75,
		currency: "INR",
	},
];
