// The seventh round's sample data (ticket 194), invented, from three kinds of site: a warehouse's
// stock ledger (every row a quantity in or out), a club's memberships (every row a member, the day
// they joined and, if they left, the day they left), and a help desk's tickets (opened, closed).
// Twelve months, Dec 2025 to Nov 2026, and the same months a year before.
import { months, open_at_end, running } from "./run7.js";

export const MONTHS = months({ year: 2026, month: 10 });

// -- a stock ledger: Stock Moves, Quantity Change (+ in, − out)
const STOCK_MOVES = [120, -40, 60, -90, 150, -30, 20, -60, 110, -20, -80, 140];
const STOCK_OPENING = 800;
// units shipped out each month, and a year before
const SHIPPED = [310, 260, 280, 300, 330, 350, 340, 320, 360, 390, 420, 460];
const SHIPPED_BEFORE = [290, 240, 270, 260, 300, 330, 300, 310, 340, 350, 380, 400];

// -- memberships: Memberships, Joined On, Left On
const JOINED = [64, 92, 81, 70, 75, 58, 49, 55, 88, 96, 83, 71];
const JOINED_BEFORE = [52, 80, 77, 72, 60, 51, 46, 50, 70, 84, 79, 66];
const LEFT = [21, 30, 26, 24, 22, 19, 25, 28, 27, 31, 29, 23];
const MEMBERS_OPENING = 1860;

// -- a help desk: Tickets, Opened On, Closed On
const OPENED = [212, 240, 228, 251, 236, 219, 205, 214, 262, 270, 258, 244];
const OPENED_BEFORE = [190, 230, 204, 220, 231, 212, 188, 196, 240, 236, 250, 232];
const CLOSED = [205, 236, 239, 244, 240, 222, 210, 208, 249, 266, 263, 240];
const OPEN_BEFORE_FIRST = 42;

export const SAMPLES = {
	stock: {
		key: "stock",
		site: "A warehouse",
		source: "Stock Moves",
		source_icon: "lucide-arrow-left-right",
		metric: "Stock on hand",
		flow: "Stock moved",
		value: "Sum of Quantity Change",
		date: "Posted On",
		unit: "units",
		balance: running(STOCK_MOVES, STOCK_OPENING),
		moves: STOCK_MOVES,
		// a year before, on a chart and a card: units shipped
		yearly: { name: "Units shipped", now: SHIPPED, before: SHIPPED_BEFORE, better: "Higher" },
		rows: [
			["Posted On", "Item", "Quantity Change"],
			["30 Nov 2026", "Oak shelf, 90 cm", "+40"],
			["29 Nov 2026", "Desk lamp", "−12"],
			["28 Nov 2026", "Oak shelf, 90 cm", "−6"],
		],
	},
	members: {
		key: "members",
		site: "A club",
		source: "Memberships",
		source_icon: "lucide-id-card",
		metric: "Members",
		flow: "New members",
		value: "Count of memberships",
		date: "Joined On",
		unit: "members",
		end_date: "Left On",
		balance: open_at_end(JOINED, LEFT, MEMBERS_OPENING),
		moves: JOINED,
		started: "Joined",
		ended: "Left",
		yearly: { name: "New members", now: JOINED, before: JOINED_BEFORE, better: "Higher" },
		rows: [
			["Joined On", "Member", "Plan"],
			["30 Nov 2026", "Asha Rao", "Yearly"],
			["29 Nov 2026", "Tom Becker", "Monthly"],
			["29 Nov 2026", "Lina Ortiz", "Yearly"],
		],
	},
	tickets: {
		key: "tickets",
		site: "A help desk",
		source: "Tickets",
		source_icon: "lucide-ticket",
		metric: "Open tickets",
		flow: "Tickets opened",
		value: "Count of tickets",
		date: "Opened On",
		end_date: "Closed On",
		unit: "tickets",
		balance: open_at_end(OPENED, CLOSED, OPEN_BEFORE_FIRST),
		moves: OPENED,
		started: "Opened",
		ended: "Closed",
		opened_so_far: running(OPENED),
		closed_so_far: running(CLOSED),
		yearly: { name: "Tickets opened", now: OPENED, before: OPENED_BEFORE, better: "" },
		rows: [
			["Opened On", "Subject", "Status"],
			["30 Nov 2026", "Cannot reset my password", "Open"],
			["30 Nov 2026", "Invoice shows the wrong address", "Closed"],
			["29 Nov 2026", "App crashes on upload", "Open"],
		],
	},
};

export const SAMPLE_TABS = [
	{ value: "stock", label: "Stock on hand" },
	{ value: "members", label: "Members" },
	{ value: "tickets", label: "Open tickets" },
];
