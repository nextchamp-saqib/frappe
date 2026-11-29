// Fixed sample data for the mockups (ticket 79). Nothing here is read from the site: the
// mockups must look the same on every load, so the picking page compares ideas, not data.

export const ICON = {
	Date: "lucide-calendar",
	Datetime: "lucide-calendar",
	Currency: "lucide-hash",
	Float: "lucide-hash",
	Int: "lucide-hash",
	Link: "lucide-link",
	Select: "lucide-list",
	Check: "lucide-square-check",
	Data: "lucide-type",
	Table: "lucide-table-2",
};

const f = (fieldname, label, fieldtype, extra = {}) => ({
	fieldname,
	label,
	fieldtype,
	icon: ICON[fieldtype] || "lucide-type",
	...extra,
});

// Sales Invoice, in the order a person looks for its fields: the list view's first
export const SALES_INVOICE_FIELDS = [
	f("customer", "Customer", "Link", { options: "Customer", common: true }),
	f("posting_date", "Posting Date", "Date", { common: true }),
	f("status", "Status", "Select", {
		common: true,
		choices: [
			"Draft",
			"Return",
			"Credit Note Issued",
			"Submitted",
			"Paid",
			"Partly Paid",
			"Unpaid",
			"Overdue",
			"Cancelled",
		],
	}),
	f("company", "Company", "Link", { options: "Company", common: true }),
	f("territory", "Territory", "Link", { options: "Territory", common: true }),
	f("customer_group", "Customer Group", "Link", { options: "Customer Group", common: true }),
	f("grand_total", "Grand Total", "Currency", { common: true, currency: "document" }),
	f("base_grand_total", "Grand Total (Company Currency)", "Currency", {
		currency: "company",
	}),
	f("net_total", "Net Total", "Currency", { currency: "document" }),
	f("base_net_total", "Net Total (Company Currency)", "Currency", { currency: "company" }),
	f("outstanding_amount", "Outstanding Amount", "Currency", { currency: "company" }),
	f("due_date", "Payment Due Date", "Date"),
	f("currency", "Currency", "Link", { options: "Currency" }),
	f("sales_partner", "Sales Partner", "Link", { options: "Sales Partner" }),
	f("project", "Project", "Link", { options: "Project" }),
	f("cost_center", "Cost Center", "Link", { options: "Cost Center" }),
	f("is_return", "Is Return (Credit Note)", "Check"),
	f("is_pos", "Include Payment (POS)", "Check"),
	f("update_stock", "Update Stock", "Check"),
	f("total_qty", "Total Quantity", "Float"),
	f("discount_amount", "Additional Discount Amount", "Currency", { currency: "document" }),
	f("total_taxes_and_charges", "Total Taxes and Charges", "Currency", {
		currency: "document",
	}),
	f("rounded_total", "Rounded Total", "Currency", { currency: "document" }),
	f("paid_amount", "Paid Amount", "Currency", { currency: "document" }),
	f("write_off_amount", "Write Off Amount", "Currency", { currency: "document" }),
	f("loyalty_points", "Loyalty Points", "Int"),
	f("po_no", "Customer's Purchase Order", "Data"),
	f("po_date", "Customer's Purchase Order Date", "Date"),
	f("selling_price_list", "Price List", "Link", { options: "Price List" }),
	f("tax_category", "Tax Category", "Link", { options: "Tax Category" }),
	f("payment_terms_template", "Payment Terms Template", "Link", {
		options: "Payment Terms Template",
	}),
	f("letter_head", "Letter Head", "Link", { options: "Letter Head" }),
	f("remarks", "Remarks", "Data"),
	f("amended_from", "Amended From", "Link", { options: "Sales Invoice" }),
	f("owner", "Created By", "Link", { options: "User" }),
	f("creation", "Created On", "Datetime"),
	f("modified", "Last Updated On", "Datetime"),
];

// one Link further: a Link field's own row opens these
export const LINKED_FIELDS = {
	Territory: [
		f("territory.parent_territory", "Parent Territory", "Link", { options: "Territory" }),
		f("territory.territory_manager", "Territory Manager", "Link", { options: "Sales Person" }),
	],
	"Customer Group": [
		f("customer_group.parent_customer_group", "Parent Customer Group", "Link", {
			options: "Customer Group",
		}),
	],
	Customer: [
		f("customer.customer_group", "Customer Group", "Link", { options: "Customer Group" }),
		f("customer.territory", "Territory", "Link", { options: "Territory" }),
		f("customer.customer_type", "Customer Type", "Select", {
			choices: ["Company", "Individual", "Partnership"],
		}),
		f("customer.default_currency", "Billing Currency", "Link", { options: "Currency" }),
		f("customer.creation", "Created On", "Datetime"),
	],
	Company: [
		f("company.default_currency", "Default Currency", "Link", { options: "Currency" }),
		f("company.country", "Country", "Link", { options: "Country" }),
	],
};

export const RELATED = [
	{ label: "Sales Invoice Item", kind: "child", icon: "lucide-table-2" },
	{ label: "Sales Team", kind: "child", icon: "lucide-table-2" },
	{ label: "Payment Entry", kind: "linked", icon: "lucide-file-text" },
];

// the Source picker: the DocTypes a sales user reads, by module, and the saved metrics
export const SOURCES = {
	metrics: [
		{ label: "Net Sales", hint: "Sales Invoice", certified: true },
		{ label: "Invoices", hint: "Sales Invoice", certified: true },
		{ label: "Outstanding Amount", hint: "Sales Invoice", certified: true },
		{ label: "Average Invoice Value", hint: "Formula", certified: true },
		{ label: "Orders Booked", hint: "Sales Order", certified: true },
		{ label: "Quotations Sent", hint: "Quotation" },
	],
	often: ["Sales Invoice", "Sales Order", "Quotation", "Customer", "Payment Entry"],
	modules: {
		Selling: [
			"Customer",
			"Customer Group",
			"Quotation",
			"Sales Order",
			"Sales Partner",
			"Sales Person",
			"Territory",
			"Product Bundle",
			"Installation Note",
		],
		Accounts: [
			"Sales Invoice",
			"Purchase Invoice",
			"Payment Entry",
			"Journal Entry",
			"GL Entry",
			"Payment Request",
			"POS Invoice",
			"Dunning",
			"Bank Transaction",
			"Budget",
			"Cost Center",
			"Account",
		],
		Stock: [
			"Item",
			"Delivery Note",
			"Purchase Receipt",
			"Stock Entry",
			"Material Request",
			"Stock Ledger Entry",
			"Warehouse",
			"Batch",
			"Serial No",
			"Pick List",
		],
		Buying: ["Supplier", "Purchase Order", "Request for Quotation", "Supplier Quotation"],
		CRM: ["Lead", "Opportunity", "Contract", "Appointment"],
		Core: ["User", "ToDo", "Event", "Communication", "File"],
	},
};

export const ROW_COUNTS = {
	"Sales Invoice": 1688,
	"Sales Order": 1495,
	Quotation: 1240,
	Customer: 86,
	"Payment Entry": 1977,
	"Delivery Note": 1381,
	"Purchase Invoice": 369,
};

export const MONTHS = [
	"Dec 2025",
	"Jan 2026",
	"Feb 2026",
	"Mar 2026",
	"Apr 2026",
	"May 2026",
	"Jun 2026",
	"Jul 2026",
	"Aug 2026",
	"Sep 2026",
	"Oct 2026",
	"Nov 2026",
];

// SQ02: quotations, orders and invoices by month (Oct 2026 = 76, 71, 76 as on the demo)
const Q = [88, 95, 81, 102, 97, 90, 84, 99, 93, 87, 76, 64];
const O = [79, 84, 77, 91, 88, 82, 80, 90, 85, 81, 71, 58];
const I = [82, 90, 75, 96, 92, 85, 83, 94, 88, 84, 76, 61];
export const THREE_SOURCES = MONTHS.map((m, k) => ({
	month: m,
	quotations: Q[k],
	orders: O[k],
	invoices: I[k],
}));

// SQ03/SQ04: net sales by month in two currencies
const INR = [212, 236, 198, 251, 244, 230, 219, 262, 240, 228, 241, 252.584114].map(
	(v) => v * 1e5
);
const USD = [61, 72, 58, 77, 70, 66, 64, 80, 74, 69, 78, 63.4].map((v) => v * 1e3);
export const TWO_CURRENCIES = MONTHS.map((m, k) => ({ month: m, inr: INR[k], usd: USD[k] }));
// November 2026, the month the number cards read: Kaveri's is SQ03's answer
export const TWO_CURRENCY_TOTALS = {
	inr: 25258411.4,
	usd: 63400,
	inr_before: 24100000,
	usd_before: 78000,
};

// SQ01: Sales Orders by status, in the order the process runs
export const ORDER_STATUSES = [
	{ status: "To Deliver and Bill", count: 42 },
	{ status: "To Bill", count: 9 },
	{ status: "On Hold", count: 1 },
	{ status: "Completed", count: 969 },
	{ status: "Closed", count: 46 },
];

export const TOP_CUSTOMERS = [
	["Agra Builders", 18.4],
	["Konark Facility Services", 16.9],
	["Orchid Hospitality Group", 15.2],
	["Jaipur Timber Works", 14.8],
	["Northern Railway Works", 13.1],
	["Goa Marine Contractors", 12.7],
	["Balaji Construction Co", 11.9],
	["Sunrise Cables", 10.4],
	["Om Electricals & Hardware", 9.8],
	["Metro Build Supplies", 9.1],
].map(([customer, lakh]) => ({ customer, net_sales: lakh * 1e5 }));

// the second step: customers in ranges of their invoice count
export const RANGES = [
	{ range: "1 to 5", customers: 14 },
	{ range: "6 to 20", customers: 33 },
	{ range: "More than 20", customers: 19 },
];

export const PERIODS = [
	{ group: "Days", items: ["Today", "Yesterday", "Last 7 days", "Last 30 days"] },
	{ group: "Months", items: ["This month", "Last month", "Last 3 months", "Last 12 months"] },
	{ group: "Quarters", items: ["This quarter", "Last quarter"] },
	{
		group: "Years",
		items: ["This year", "Last year", "This fiscal year", "Last fiscal year"],
	},
	{ group: "", items: ["Any time", "Between…"] },
];

/** ₹ in the Indian grouping, short: 2.52 Cr, 4.7 L */
export function inr(v, short = true) {
	if (!short) return "₹ " + v.toLocaleString("en-IN", { maximumFractionDigits: 2 });
	if (Math.abs(v) >= 1e7) return "₹ " + (v / 1e7).toFixed(2) + " Cr";
	if (Math.abs(v) >= 1e5) return "₹ " + (v / 1e5).toFixed(1) + " L";
	return "₹ " + v.toLocaleString("en-IN");
}

export function usd(v, short = true) {
	if (!short) return "$ " + v.toLocaleString("en-US", { maximumFractionDigits: 2 });
	if (Math.abs(v) >= 1e6) return "$ " + (v / 1e6).toFixed(2) + "M";
	if (Math.abs(v) >= 1e3) return "$ " + (v / 1e3).toFixed(1) + "K";
	return "$ " + v;
}
