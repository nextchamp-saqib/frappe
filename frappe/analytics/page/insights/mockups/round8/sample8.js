// The eighth round's sample data (ticket 229): three invented sites, a shop, a help desk and a
// club, each with what its home page lists, and rows a chart of each groups. Every name and number
// is made up.

// -- the home page of each site: what a person opens, their dashboards, recent charts, metrics
export const HOMES = {
	shop: {
		label: "A shop",
		sources: [
			{ name: "Sales Invoice", rows: "1,000+", used: 41 },
			{ name: "Sales Order", rows: "1,000+", used: 22 },
			{ name: "Customer", rows: "86", used: 14 },
			{ name: "Payment Entry", rows: "1,000+", used: 9 },
			{ name: "Purchase Invoice", rows: "380", used: 7 },
			{ name: "Item", rows: "20", used: 5 },
			{ name: "Sales by Region", rows: "120", used: 4, dataset: true },
			{ name: "Delivery Note", rows: "1,000+", used: 3 },
		],
		more_sources: 214,
		dashboards: [
			["Selling at a Glance", 7],
			["Cash and Payments", 4],
			["Buying Overview", 5],
			["Stock", 6],
		],
		all_dashboards: 11,
		charts: [
			["Net sales by month", "Bar", "lucide-chart-column"],
			["Top customers this year", "Row", "lucide-chart-bar"],
			["Unpaid invoices", "Number", "lucide-hash"],
			["Orders by region", "Table", "lucide-table"],
		],
		all_charts: 46,
		metrics: [
			{
				title: "Net Sales",
				// two companies, two currencies: one figure in the site's currency, the parts on hover
				value: 7334104,
				currency: "₹",
				parts: [
					["₹ 4,78,376.50", "Kaveri"],
					["$ 30,547.75", "Harbor"],
				],
				change: 8.4,
				better: "Higher",
				spark: [52, 61, 58, 66, 70, 64, 72, 75, 69, 78, 80, 84],
			},
			{
				title: "Purchases",
				value: null,
				currency: "₹",
				change: null,
				better: "",
				spark: [30, 34, 28, 36, 31, 40, 33, 38, 35, 37, 41, null],
			},
			{
				title: "Invoices Issued",
				value: 214,
				change: -3.2,
				better: "Higher",
				spark: [180, 190, 205, 198, 220, 230, 210, 225, 240, 232, 221, 214],
			},
			{
				title: "Unpaid Amount",
				value: 1285400,
				currency: "₹",
				change: 12.1,
				better: "Lower",
				level: true,
				spark: [90, 94, 101, 98, 104, 110, 107, 112, 115, 118, 114, 128],
			},
		],
		all_metrics: 12,
	},
	desk: {
		label: "A help desk",
		sources: [
			{ name: "Ticket", rows: "1,000+", used: 52 },
			{ name: "Reply", rows: "1,000+", used: 18 },
			{ name: "Agent", rows: "24", used: 11 },
			{ name: "Customer", rows: "412", used: 8 },
			{ name: "Ticket Timeline", rows: "1,000+", used: 6, dataset: true },
			{ name: "Service Level", rows: "6", used: 2 },
		],
		more_sources: 131,
		dashboards: [
			["Support Today", 6],
			["Agents", 5],
		],
		all_dashboards: 2,
		charts: [
			["Tickets opened by week", "Line", "lucide-chart-line"],
			["Open tickets by team", "Bar", "lucide-chart-column"],
			["First reply time", "Number", "lucide-hash"],
		],
		all_charts: 9,
		metrics: [
			{
				title: "Tickets Opened",
				value: 412,
				change: 6.2,
				better: "",
				spark: [380, 402, 395, 410, 388, 420, 431, 405, 398, 415, 388, 412],
			},
			{
				title: "Open Tickets",
				value: 39,
				change: -11.4,
				better: "Lower",
				level: true,
				spark: [61, 58, 55, 57, 52, 49, 51, 47, 45, 44, 44, 39],
			},
			{
				title: "First Reply, Hours",
				value: 3.4,
				change: -8.1,
				better: "Lower",
				spark: [5.1, 4.8, 4.9, 4.6, 4.2, 4.4, 4.0, 3.9, 3.8, 3.7, 3.7, 3.4],
			},
			{
				title: "Tickets Reopened",
				value: null,
				change: null,
				better: "Lower",
				spark: [12, 9, 11, 8, 10, 7, 9, 6, 8, 5, 7, null],
			},
		],
		all_metrics: 4,
	},
	club: {
		label: "A club",
		sources: [
			{ name: "Membership", rows: "1,000+", used: 30 },
			{ name: "Member", rows: "2,463", used: 21 },
			{ name: "Class Booking", rows: "1,000+", used: 12 },
			{ name: "Payment", rows: "1,000+", used: 10 },
			{ name: "Event", rows: "58", used: 3 },
		],
		more_sources: 97,
		dashboards: [
			["Members", 5],
			["Classes", 4],
			["Money", 3],
		],
		all_dashboards: 3,
		charts: [
			["New members by month", "Bar", "lucide-chart-column"],
			["Bookings by class", "Row", "lucide-chart-bar"],
		],
		all_charts: 2,
		metrics: [
			{
				title: "Members",
				value: 2463,
				change: 0.3,
				better: "Higher",
				level: true,
				spark: [2180, 2210, 2236, 2270, 2301, 2330, 2362, 2390, 2412, 2430, 2455, 2463],
			},
			{
				title: "Monthly Dues",
				value: 41280,
				currency: "$",
				change: 1.9,
				better: "Higher",
				level: true,
				spark: [36, 36.8, 37.5, 38.1, 38.4, 38.9, 39.3, 39.8, 40.1, 40.4, 40.5, 41.3],
			},
			{
				title: "New Members",
				value: 19,
				change: 11.8,
				better: "Higher",
				spark: [24, 31, 28, 35, 33, 30, 32, 29, 26, 22, 17, 19],
			},
			{
				title: "Members Who Left",
				value: 6,
				change: -33.3,
				better: "Lower",
				spark: [9, 7, 10, 8, 6, 9, 8, 7, 9, 8, 9, 6],
			},
		],
		all_metrics: 7,
	},
};
export const HOME_TABS = Object.entries(HOMES).map(([value, h]) => ({ value, label: h.label }));

// -- rows a chart groups: a shop's customers, a help desk's agents
export const GROUPED = {
	shop: {
		label: "A shop",
		source: ["Sales Invoice", "lucide-file-text"],
		label_key: "customer",
		columns: [
			{ key: "customer", label: "Customer", kind: "text" },
			{ key: "region", label: "Region", kind: "text" },
			{ key: "revenue", label: "Revenue", kind: "number", money: "₹", sum: true },
			{ key: "invoices", label: "Invoices", kind: "number", sum: true },
		],
		value: "revenue",
		groups: ["customer", "region"],
		rows: [
			{ customer: "Asha Textiles", region: "South", revenue: 482300, invoices: 41 },
			{ customer: "Bluebell Foods", region: "North", revenue: 391200, invoices: 36 },
			{ customer: "Coastline Traders", region: "South", revenue: 356800, invoices: 22 },
			{ customer: "Deccan Hardware", region: "West", revenue: 288400, invoices: 30 },
			{ customer: "Evergreen Stores", region: "North", revenue: 254100, invoices: 19 },
			{ customer: "Fernhill Cafe", region: "East", revenue: 198700, invoices: 27 },
			{ customer: "Granite & Co", region: "West", revenue: 176200, invoices: 12 },
			{ customer: "Harbor Mills", region: "East", revenue: 154900, invoices: 15 },
			{ customer: "Indigo Prints", region: "South", revenue: 121500, invoices: 9 },
			{ customer: "Juniper Labs", region: "North", revenue: 98400, invoices: 11 },
			{ customer: "Kite Sports", region: "West", revenue: 61300, invoices: 6 },
			{ customer: "Lotus Pharma", region: "East", revenue: 24800, invoices: 3 },
		],
	},
	desk: {
		label: "A help desk",
		source: ["Ticket", "lucide-ticket"],
		label_key: "agent",
		columns: [
			{ key: "agent", label: "Agent", kind: "text" },
			{ key: "team", label: "Team", kind: "text" },
			{ key: "closed", label: "Tickets Closed", kind: "number", sum: true },
			{ key: "reopened", label: "Reopened", kind: "number", sum: true },
		],
		value: "closed",
		groups: ["agent", "team"],
		rows: [
			{ agent: "Meera", team: "Billing", closed: 188, reopened: 6 },
			{ agent: "Tomás", team: "Product", closed: 171, reopened: 11 },
			{ agent: "Aiko", team: "Billing", closed: 164, reopened: 4 },
			{ agent: "Ravi", team: "Product", closed: 152, reopened: 9 },
			{ agent: "Lena", team: "Onboarding", closed: 139, reopened: 3 },
			{ agent: "Omar", team: "Product", closed: 127, reopened: 12 },
			{ agent: "Sofia", team: "Onboarding", closed: 98, reopened: 2 },
			{ agent: "Jun", team: "Billing", closed: 87, reopened: 5 },
			{ agent: "Priya", team: "Onboarding", closed: 64, reopened: 1 },
			{ agent: "Ben", team: "Product", closed: 41, reopened: 7 },
		],
	},
};
export const GROUPED_TABS = Object.entries(GROUPED).map(([value, g]) => ({
	value,
	label: g.label,
}));
