// The sixth round's sample (ticket 185): two other databases as any site might read them, a
// support system's MariaDB and a web shop's Postgres, their tables, and the Datasets on them.
// Every host, account, name and number is invented; nothing is read.
import { translate as __ } from "@framework/ui/utils";

export const TYPES = ["MariaDB", "Postgres"];
export const SSL_MODES = [
	{ value: "Off", label: __("Off") },
	{ value: "Required", label: __("Required") },
];

// a Data Source as its form holds it; `datasets` are the Datasets that read it
export const SOURCES = {
	Helpdesk: {
		title: "Helpdesk",
		database_type: "MariaDB",
		host: "db.helpdesk.example.com",
		port: 3306,
		database_name: "helpdesk",
		schema: "",
		username: "reporting_ro",
		ssl_mode: "Required",
		enabled: true,
		account_can_write: false,
		last_checked: __("Today at 09:12"),
		last_error: "",
		datasets: ["Tickets", "First Replies"],
	},
	"Web Shop": {
		title: "Web Shop",
		database_type: "Postgres",
		host: "shop-db.example.net",
		port: 5432,
		database_name: "shop",
		schema: "public",
		username: "analytics",
		ssl_mode: "Required",
		enabled: true,
		account_can_write: null,
		last_checked: __("4 Dec at 18:40"),
		last_error: __("It refused the login of analytics"),
		datasets: ["Orders"],
	},
};

/** A copy of a source to edit; a new one is empty with MariaDB's port. */
export function source_copy(name) {
	if (!name)
		return {
			title: "",
			database_type: "MariaDB",
			host: "",
			port: 3306,
			database_name: "",
			schema: "",
			username: "",
			ssl_mode: "Required",
			enabled: true,
			account_can_write: undefined,
			last_checked: "",
			last_error: "",
			datasets: [],
		};
	const s = SOURCES[name];
	return { ...s, datasets: [...s.datasets] };
}

// a table's columns in the database's own types; `names_of`: its first values are a DocType's names
export const TABLES = {
	Helpdesk: [
		{
			name: "tickets",
			rows: 12480,
			columns: [
				{ name: "id", type: "int" },
				{ name: "subject", type: "varchar" },
				{ name: "status", type: "enum" },
				{ name: "priority", type: "enum" },
				{ name: "channel", type: "enum" },
				{ name: "raised_by", type: "varchar", names_of: "User" },
				{ name: "opened_at", type: "datetime" },
				{ name: "closed_at", type: "datetime" },
			],
			sample: [
				[
					10481,
					"Cannot reset my password",
					"Open",
					"High",
					"Email",
					"ana.ruiz@example.com",
					"2026-12-05 08:41",
					null,
				],
				[
					10480,
					"Invoice shows the wrong address",
					"Waiting",
					"Medium",
					"Portal",
					"li.wei@example.com",
					"2026-12-05 08:02",
					null,
				],
				[
					10479,
					"Export to CSV is empty",
					"Closed",
					"Medium",
					"Chat",
					"omar.haddad@example.com",
					"2026-12-04 17:55",
					"2026-12-04 18:30",
				],
				[
					10478,
					"Two-factor code never arrives",
					"Open",
					"Urgent",
					"Phone",
					"ana.ruiz@example.com",
					"2026-12-04 16:20",
					null,
				],
				[
					10477,
					"Change the plan's seats",
					"Closed",
					"Low",
					"Email",
					"priya.nair@example.com",
					"2026-12-04 11:07",
					"2026-12-04 15:42",
				],
				[
					10476,
					"Report takes a minute to open",
					"Waiting",
					"Medium",
					"Portal",
					"jonas.berg@example.com",
					"2026-12-04 09:30",
					null,
				],
				[
					10475,
					"Add a second admin",
					"Closed",
					"Low",
					"Email",
					"li.wei@example.com",
					"2026-12-03 18:12",
					"2026-12-04 08:01",
				],
				[
					10474,
					"Webhook retries twice",
					"Closed",
					"High",
					"Chat",
					"omar.haddad@example.com",
					"2026-12-03 14:48",
					"2026-12-03 19:20",
				],
				[
					10473,
					"Logo is blurred on print",
					"Closed",
					"Low",
					"Portal",
					"priya.nair@example.com",
					"2026-12-03 10:05",
					"2026-12-03 12:44",
				],
			],
		},
		{
			name: "replies",
			rows: 48210,
			columns: [
				{ name: "id", type: "int" },
				{ name: "ticket_id", type: "int" },
				{ name: "agent", type: "varchar", names_of: "User" },
				{ name: "sent_at", type: "datetime" },
				{ name: "is_first", type: "tinyint(1)" },
			],
		},
		{
			name: "agents",
			rows: 34,
			columns: [
				{ name: "email", type: "varchar", names_of: "User" },
				{ name: "full_name", type: "varchar" },
				{ name: "team", type: "varchar" },
			],
		},
		{
			name: "teams",
			rows: 6,
			columns: [
				{ name: "name", type: "varchar" },
				{ name: "lead", type: "varchar", names_of: "User" },
			],
		},
		{
			name: "sla_events",
			rows: 210400,
			columns: [
				{ name: "ticket_id", type: "int" },
				{ name: "event", type: "enum" },
				{ name: "at", type: "datetime" },
			],
		},
	],
	"Web Shop": [
		{
			name: "orders",
			rows: 8920,
			columns: [
				{ name: "id", type: "bigint" },
				{ name: "placed_at", type: "timestamptz" },
				{ name: "customer_email", type: "character varying" },
				{ name: "status", type: "character varying" },
				{ name: "total", type: "numeric" },
				{ name: "currency", type: "character varying", names_of: "Currency" },
			],
		},
		{
			name: "order_lines",
			rows: 31200,
			columns: [
				{ name: "order_id", type: "bigint" },
				{ name: "product_id", type: "bigint" },
				{ name: "qty", type: "integer" },
				{ name: "price", type: "numeric" },
			],
		},
		{
			name: "products",
			rows: 412,
			columns: [
				{ name: "id", type: "bigint" },
				{ name: "title", type: "character varying" },
				{ name: "active", type: "boolean" },
			],
		},
	],
};
export const table_of = (source, name) => (TABLES[source] || []).find((t) => t.name === name);

// SQL in each database's own dialect, and what it gives when run
export const SOURCE_SQL = {
	Helpdesk: `select
  date(t.opened_at) as day,
  t.channel,
  count(*) as tickets,
  avg(timestampdiff(minute, t.opened_at, r.sent_at)) as first_reply_minutes
from tickets t
join replies r on r.ticket_id = t.id and r.is_first = 1
group by date(t.opened_at), t.channel`,
	"Web Shop": `select
  date_trunc('week', placed_at)::date as week,
  status,
  count(*) as orders,
  sum(total) as amount
from orders
group by 1, 2`,
};
export const SQL_RESULT = {
	Helpdesk: {
		total: 1094,
		seconds: 0.38,
		columns: [
			{ fieldname: "day", fieldtype: "Date", options: "" },
			{ fieldname: "channel", fieldtype: "Data", options: "" },
			{ fieldname: "tickets", fieldtype: "Int", options: "" },
			{ fieldname: "first_reply_minutes", fieldtype: "Float", options: "" },
		],
		rows: [
			["2026-12-05", "Email", 14, 38.5],
			["2026-12-05", "Portal", 9, 52.1],
			["2026-12-04", "Chat", 22, 4.2],
			["2026-12-04", "Email", 31, 41.0],
			["2026-12-04", "Phone", 7, 2.8],
			["2026-12-04", "Portal", 18, 47.6],
			["2026-12-03", "Chat", 19, 3.9],
			["2026-12-03", "Email", 27, 44.3],
		],
	},
	"Web Shop": {
		total: 212,
		seconds: 0.21,
		columns: [
			{ fieldname: "week", fieldtype: "Date", options: "" },
			{ fieldname: "status", fieldtype: "Data", options: "" },
			{ fieldname: "orders", fieldtype: "Int", options: "" },
			{ fieldname: "amount", fieldtype: "Float", options: "" },
		],
		rows: [
			["2026-11-30", "Paid", 168, 12840.5],
			["2026-11-30", "Refunded", 6, 410.0],
			["2026-11-23", "Paid", 192, 14975.25],
			["2026-11-23", "Refunded", 4, 233.9],
			["2026-11-16", "Paid", 177, 13020.0],
		],
	},
};

// the Datasets of the sample, for the lists and the reader's view
export const DATASETS = [
	{
		name: "Tickets",
		source: "Helpdesk",
		kind: "Table",
		table: "tickets",
		roles: ["Support Team"],
	},
	{ name: "First Replies", source: "Helpdesk", kind: "SQL", roles: ["Support Team"] },
	{ name: "Orders", source: "Web Shop", kind: "Table", table: "orders", roles: ["Sales User"] },
	{ name: "Open Assignments", source: "", kind: "SQL", roles: ["Projects User"] },
];
