// The ninth round's sample (ticket 238): an invented outdoor-gear company, Fernhill Outdoor, with
// two Frappe sites: its ERP and its support desk. Every name and number here is made up.

export const SITES = {
	erp: { title: "Fernhill ERP", host: "erp.fernhill.example", apps: ["frappe", "erpnext"] },
	desk: {
		title: "Fernhill Support",
		host: "support.fernhill.example",
		apps: ["frappe", "helpdesk"],
	},
};

// the ERP site's DocTypes: app, module, rows, child tables, the DocTypes it links to
export const ERP = [
	{ name: "Customer", module: "Selling", rows: 412, links: ["Customer Group", "Territory"] },
	{
		name: "Quotation",
		module: "Selling",
		rows: 1830,
		children: [["Quotation Item", 6120]],
		links: ["Customer", "Company"],
	},
	{
		name: "Sales Order",
		module: "Selling",
		rows: 1544,
		children: [
			["Sales Order Item", 5210],
			["Payment Schedule", 1544],
		],
		links: ["Customer", "Company", "Warehouse"],
	},
	{ name: "Customer Group", module: "Selling", rows: 5 },
	{ name: "Territory", module: "Selling", rows: 9 },
	{
		name: "Sales Invoice",
		module: "Accounts",
		rows: 2210,
		children: [
			["Sales Invoice Item", 7900],
			["Sales Taxes and Charges", 2210],
		],
		links: ["Customer", "Company", "Cost Center"],
	},
	{
		name: "Payment Entry",
		module: "Accounts",
		rows: 1977,
		children: [["Payment Entry Reference", 2405]],
		links: ["Company"],
	},
	{ name: "Company", module: "Setup", rows: 2 },
	{ name: "Cost Center", module: "Accounts", rows: 6 },
	{
		name: "Item",
		module: "Stock",
		rows: 340,
		children: [["Item Barcode", 120]],
		links: ["Item Group"],
	},
	{ name: "Item Group", module: "Stock", rows: 14 },
	{ name: "Warehouse", module: "Stock", rows: 4 },
	{
		name: "Delivery Note",
		module: "Stock",
		rows: 1381,
		children: [["Delivery Note Item", 4800]],
		links: ["Customer", "Warehouse"],
	},
	{ name: "Employee", module: "Setup", rows: 64, links: ["Company", "Department"] },
	{ name: "Department", module: "Setup", rows: 8 },
	{ name: "Leave Application", module: "HR", rows: 290, links: ["Employee"] },
	{
		name: "Expense Claim",
		module: "HR",
		rows: 175,
		children: [["Expense Claim Detail", 410]],
		links: ["Employee"],
	},
].map((d) => ({ app: d.module === "HR" ? "hrms" : "erpnext", children: [], links: [], ...d }));

// the support site's
export const DESK = [
	{
		name: "HD Ticket",
		module: "Helpdesk",
		rows: 6400,
		children: [["HD Ticket Comment", 9100]],
		links: ["HD Customer", "HD Team"],
	},
	{ name: "HD Customer", module: "Helpdesk", rows: 380 },
	{ name: "HD Team", module: "Helpdesk", rows: 4 },
	{ name: "HD Agent", module: "Helpdesk", rows: 22, links: ["HD Team"] },
].map((d) => ({ app: "helpdesk", children: [], links: [], ...d }));

// "What do you want to look at": a plain word for a group of DocTypes, across modules
export const TOPICS = [
	{
		name: "Sales",
		icon: "lucide-receipt",
		doctypes: [
			"Sales Invoice",
			"Sales Order",
			"Quotation",
			"Customer",
			"Customer Group",
			"Territory",
		],
	},
	{
		name: "Money in",
		icon: "lucide-wallet",
		doctypes: ["Payment Entry", "Sales Invoice", "Customer"],
	},
	{
		name: "Stock",
		icon: "lucide-package",
		doctypes: ["Item", "Item Group", "Warehouse", "Delivery Note"],
	},
	{
		name: "People",
		icon: "lucide-users",
		doctypes: ["Employee", "Department", "Leave Application", "Expense Claim"],
	},
];

// a Data Source's Datasets once made, and who reads them
export const READERS = ["System Manager"];
export const ROLES = ["Sales Manager", "Sales User", "Accounts User", "Support Team"];

// the two sites' customers: support's HD Customer names, most of them ERP's Customer names
export const MATCH = {
	left: "HD Customer",
	right: "Customer",
	met: 362,
	of: 380,
	sample: ["Pinecrest Guides", "Ridgeway Scouts", "Otter Bay Kayaks"],
	unmet: ["Walk-in", "Trail Club (old)"],
};

// a chart of both: tickets beside net sales by customer group (part 1's shape)
export const BOTH = [
	{ group: "Retail", tickets: 3120, sales: 18_400_000 },
	{ group: "Clubs", tickets: 1904, sales: 9_150_000 },
	{ group: "Schools", tickets: 860, sales: 4_020_000 },
	{ group: "Outfitters", tickets: 448, sales: 12_600_000 },
	{ group: null, tickets: 68, sales: null },
];
