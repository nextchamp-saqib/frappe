// Fixed sample data for the second round of mockups (ticket 84), taken from the cases it opens.
// As sample.js: nothing is read from the site, so the ideas compare alike on every load.
import { ICON, MONTHS } from "./sample.js";

const f = (fieldname, label, fieldtype, extra = {}) => ({
	fieldname,
	label,
	fieldtype,
	icon: ICON[fieldtype] || "lucide-type",
	...extra,
});

// Sales Order, in the order a person looks for its fields (UR16, UR18, UR25, RV08, RP-A3)
export const SALES_ORDER_FIELDS = [
	f("customer", "Customer", "Link", { options: "Customer", common: true }),
	f("transaction_date", "Date", "Date", { common: true }),
	f("delivery_date", "Delivery Date", "Date", { common: true }),
	f("status", "Status", "Select", {
		common: true,
		choices: [
			"To Deliver and Bill",
			"To Bill",
			"To Deliver",
			"On Hold",
			"Completed",
			"Closed",
		],
	}),
	f("territory", "Territory", "Link", { options: "Territory", common: true }),
	f("sales_partner", "Sales Partner", "Link", { options: "Sales Partner", common: true }),
	f("base_grand_total", "Grand Total (Company Currency)", "Currency", {
		common: true,
		currency: "company",
	}),
	f("base_net_total", "Net Total (Company Currency)", "Currency", { currency: "company" }),
	f("grand_total", "Grand Total", "Currency", { currency: "document" }),
	f("total_qty", "Total Quantity", "Float"),
	f("po_no", "Customer's Purchase Order", "Data"),
	f("customer_name", "Customer Name", "Data"),
	f("company", "Company", "Link", { options: "Company" }),
];
export const SO = Object.fromEntries(SALES_ORDER_FIELDS.map((x) => [x.fieldname, x]));
// one Link further, as LINKED_FIELDS: the customer's territory and its parent (UR25)
SO["customer.territory"] = f("customer.territory", "Customer › Territory", "Link", {
	options: "Territory",
});
SO["customer.territory.parent_territory"] = f(
	"customer.territory.parent_territory",
	"Customer › Territory › Parent Territory",
	"Link",
	{ options: "Territory" }
);

// eight Sales Orders, enough to read each new column on real-looking rows
// prettier-ignore
export const ORDER_ROWS = [
	["SAL-ORD-2026-01042", "Agra Builders", "North India", "India", "2026-11-03", "2026-11-12", "", 486000, 411864, "To Deliver and Bill"],
	["SAL-ORD-2026-01043", "Konark Facility Services", "East India", "India", "2026-11-04", "2026-11-18", "Sharma Distributors", 1214500, 1029237, "To Bill"],
	["SAL-ORD-2026-01044", "Harbor Marine Inc", "United States", "Rest Of The World", "2026-11-05", "2026-11-26", "", 3420000, 3420000, "To Deliver and Bill"],
	["SAL-ORD-2026-01045", "Sunrise Cables", "South India", "India", "2026-11-07", "2026-11-14", "Coastal Agencies", 92400, 78305, "Completed"],
	["SAL-ORD-2026-01046", "Orchid Hospitality Group", "West India", "India", "2026-11-10", "2026-11-17", "", 268800, 227797, "To Deliver and Bill"],
	["SAL-ORD-2026-01047", "Gulf Fasteners LLC", "Rest Of The World", "", "2026-11-12", "2026-12-08", "Coastal Agencies", 1876000, 1876000, "On Hold"],
	["SAL-ORD-2026-01048", "Jaipur Timber Works", "North India", "India", "2026-11-14", "2026-11-21", "Sharma Distributors", 154200, 130678, "Completed"],
	["SAL-ORD-2026-01049", "Balaji Construction Co", "South India", "India", "2026-11-18", "2026-11-25", "", 731600, 620000, "To Deliver"],
].map(([name, customer, territory, parent, date, delivery, partner, grand, net, status]) => ({
	name,
	customer,
	"customer.territory": territory,
	"customer.territory.parent_territory": parent,
	territory,
	transaction_date: date,
	delivery_date: delivery,
	sales_partner: partner,
	base_grand_total: grand,
	base_net_total: net,
	grand_total: grand,
	status,
	customer_name: customer,
}));

// RV08: the 42 orders to deliver, oldest delivery first; RP-A3 shows the order's month
const CUSTOMERS = [
	"Agra Builders",
	"Balaji Construction Co",
	"Goa Marine Contractors",
	"Jaipur Timber Works",
	"Konark Facility Services",
	"Metro Build Supplies",
	"Northern Railway Works",
	"Om Electricals & Hardware",
	"Orchid Hospitality Group",
	"Sunrise Cables",
];
const day = (d) => {
	const x = new Date(Date.UTC(2026, 7, 20) + d * 864e5);
	return x.toISOString().slice(0, 10);
};
export const TO_DELIVER = Array.from({ length: 42 }, (_, k) => {
	const ordered = Math.floor(k * 2.3);
	return {
		name: "SAL-ORD-2026-" + String(880 + k * 3).padStart(5, "0"),
		customer: CUSTOMERS[(k * 7) % CUSTOMERS.length],
		transaction_date: day(ordered),
		delivery_date: day(ordered + 9 + ((k * 5) % 13)),
		base_grand_total: Math.round((((k * 37) % 23) + 2) * 41250.5),
		territory: ["North India", "South India", "West India", "East India"][k % 4],
	};
}).sort((a, b) => a.delivery_date.localeCompare(b.delivery_date));

// UR14: invoices overdue, or owing more than a lakh (Kaveri Traders' invoices)
export const ANY_COUNTS = { all: 1688, overdue: 61, owing: 52, both: 16 };

// UR22, UR17: billed and owed each month, in the company's currency
const BILLED = [212, 236, 198, 251, 244, 230, 219, 262, 240, 228, 241, 252.6].map((v) => v * 1e5);
const OWED = [9.1, 11.4, 8.2, 14.6, 12.0, 13.3, 10.9, 17.2, 19.8, 24.1, 33.6, 61.2].map(
	(v) => v * 1e5
);
const NET = BILLED.map((v) => v / 1.18);
export const BILLED_OWED = MONTHS.map((m, k) => ({
	month: m,
	billed: BILLED[k],
	owed: OWED[k],
	net: NET[k],
}));

// part 11: paid and unpaid amounts and the count of invoices, each month (RP-C4, RP-E3, UR36)
const PAID = BILLED.map((v, k) => v - OWED[k]);
const COUNT = [118, 131, 109, 140, 136, 127, 121, 146, 133, 126, 134, 140];
export const PAID_UNPAID = MONTHS.map((m, k) => ({
	month: m,
	paid: PAID[k],
	unpaid: OWED[k],
	invoices: COUNT[k],
}));
export const BY_TERRITORY = [
	{ territory: "North India", paid: 92.4e5 * 10, unpaid: 6.1e5 * 10, invoices: 512 },
	{ territory: "South India", paid: 71.8e5 * 10, unpaid: 9.4e5 * 10, invoices: 401 },
	{ territory: "West India", paid: 54.2e5 * 10, unpaid: 4.3e5 * 10, invoices: 318 },
	{ territory: "East India", paid: 33.0e5 * 10, unpaid: 3.9e5 * 10, invoices: 247 },
	{ territory: "Rest Of The World", paid: 21.5e5 * 10, unpaid: 1.9e5 * 10, invoices: 210 },
];

// UR40, DK18: the dashboard of Kaveri Traders' receivables, its weeks and months
export const WEEKS = [
	"31 Aug",
	"7 Sep",
	"14 Sep",
	"21 Sep",
	"28 Sep",
	"5 Oct",
	"12 Oct",
	"19 Oct",
	"26 Oct",
	"2 Nov",
	"9 Nov",
	"16 Nov",
	"23 Nov",
];
const W_BILLED = [52, 61, 48, 66, 58, 63, 55, 70, 57, 49, 64, 59, 46];
const W_PAID = [44, 50, 52, 47, 61, 49, 58, 52, 63, 41, 50, 61, 38];
export const RECEIVABLES = {
	week: WEEKS.map((w, k) => ({
		period: w,
		billed: W_BILLED[k] * 1e5,
		received: W_PAID[k] * 1e5,
	})),
	month: ["Sep 2026", "Oct 2026", "Nov 2026"].map((m, k) => ({
		period: m,
		billed: [233, 245, 218][k] * 1e5,
		received: [212, 222, 190][k] * 1e5,
	})),
};
// the share of Kaveri's receivables that is Agra Builders', for a customer chosen in the bar
export const ONE_CUSTOMER = 0.083;
