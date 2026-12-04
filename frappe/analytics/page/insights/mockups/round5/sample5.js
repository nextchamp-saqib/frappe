// The fifth round's sample (ticket 179): Datasets as any site would have them. Two over the
// framework's own DocTypes (ToDo and Comment; Activity Log), one over sales invoices beside them,
// so nothing here is one app's special case. Invented people and numbers; nothing is read.
import { translate as __ } from "@framework/ui/utils";

export { cell, run, type_words } from "./run5.js";

// A column in DocField's words, as a Dataset Column stores it: fieldname, label, fieldtype, options
export const TYPES = [
	{ type: "Data", hint: __("text") },
	{ type: "Int", hint: __("a whole number") },
	{ type: "Float", hint: __("a decimal number") },
	{ type: "Currency", hint: __("an amount of money") },
	{ type: "Date", hint: __("a day") },
	{ type: "Datetime", hint: __("a day and a time") },
	{ type: "Check", hint: __("yes or no") },
	{ type: "Link", hint: __("a record of a DocType") },
	{ type: "Select", hint: __("one of a few values") },
];

export const ASSIGNMENTS_SQL = `select
  t.allocated_to as assigned_to,
  t.reference_type as document_type,
  t.status,
  t.priority,
  t.date as due_on,
  count(c.name) as comments
from \`tabToDo\` t
left join \`tabComment\` c
  on c.reference_doctype = t.reference_type
  and c.reference_name = t.reference_name
  and c.comment_type = 'Comment'
where t.status != 'Cancelled'
group by t.name`;

export const INVOICES_SQL = `select
  si.posting_date,
  si.customer,
  si.company,
  c.default_currency as company_currency,
  si.base_net_total as net_total
from \`tabSales Invoice\` si
join \`tabCompany\` c on c.name = si.company
where si.docstatus = 1`;

export const SIGN_INS_SQL = `select
  date(creation) as day,
  user,
  count(*) as sign_ins
from \`tabActivity Log\`
where operation = 'Login' and status = 'Success'
group by day, user`;

// what the query gives, as the save finds it: a type guessed from the first values. `assigned_to`
// holds the names of Users and is guessed Data: the wrong guess the writer corrects.
const ASSIGNMENT_COLUMNS = [
	{
		fieldname: "assigned_to",
		label: "Assigned To",
		fieldtype: "Data",
		options: "",
		names_of: "User",
	},
	{ fieldname: "document_type", label: "Document Type", fieldtype: "Link", options: "DocType" },
	{ fieldname: "status", label: "Status", fieldtype: "Data", options: "" },
	{ fieldname: "priority", label: "Priority", fieldtype: "Data", options: "" },
	{ fieldname: "due_on", label: "Due On", fieldtype: "Date", options: "" },
	{ fieldname: "comments", label: "Comments", fieldtype: "Int", options: "" },
];
const PEOPLE = [
	["meera@example.com", "Meera Iyer"],
	["ravi@example.com", "Ravi Menon"],
	["ana@example.com", "Ana Costa"],
	["jon@example.com", "Jon Park"],
	["li@example.com", "Li Wei"],
];
const DOCS = ["Contact", "Event", "Note", "Web Page", "Contact", "Note", "Event", "Contact"];
const ASSIGNMENT_ROWS = Array.from({ length: 12 }, (_, i) => ({
	name: `todo-${i}`,
	assigned_to: PEOPLE[i % PEOPLE.length][0],
	document_type: DOCS[i % DOCS.length],
	status: i % 4 === 3 ? "Closed" : "Open",
	priority: ["High", "Medium", "Low"][i % 3],
	due_on: `2026-12-${String(5 + ((i * 3) % 20)).padStart(2, "0")}`,
	comments: (i * 7) % 5,
}));

const INVOICE_COLUMNS = [
	{ fieldname: "posting_date", label: "Posting Date", fieldtype: "Date", options: "" },
	{ fieldname: "customer", label: "Customer", fieldtype: "Link", options: "Customer" },
	{ fieldname: "company", label: "Company", fieldtype: "Link", options: "Company" },
	{
		fieldname: "company_currency",
		label: "Company Currency",
		fieldtype: "Link",
		options: "Currency",
	},
	{
		fieldname: "net_total",
		label: "Net Total",
		fieldtype: "Currency",
		options: "company_currency",
	},
];
const INVOICE_ROWS = [
	["2026-12-03", "Concord Facility Services", "Harbor Supply", "USD", 7593.75],
	["2026-12-03", "Agra Builders", "Kaveri Traders", "INR", 471896],
	["2026-12-02", "Northern Railway Works", "Kaveri Traders", "INR", 241614],
	["2026-12-02", "Konark Facility Services", "Kaveri Traders", "INR", 609153.9],
	["2026-12-01", "Sacramento Construction", "Harbor Supply", "USD", 12840],
	["2026-12-01", "Lotus Interiors", "Kaveri Traders", "INR", 98250],
	["2026-11-30", "Bayview Clinics", "Harbor Supply", "USD", 3120.5],
	["2026-11-30", "Deccan Pumps", "Kaveri Traders", "INR", 187400],
].map(([posting_date, customer, company, company_currency, net_total], i) => ({
	name: `inv-${i}`,
	posting_date,
	customer,
	company,
	company_currency,
	net_total,
}));

const SIGN_IN_COLUMNS = [
	{ fieldname: "day", label: "Day", fieldtype: "Date", options: "" },
	{ fieldname: "user", label: "User", fieldtype: "Link", options: "User" },
	{ fieldname: "sign_ins", label: "Sign Ins", fieldtype: "Int", options: "" },
];

// The site's roles, with the people who hold each (enabled Desk users)
export const ROLES = [
	{ name: "Accounts User", people: 6 },
	{ name: "Dashboard Manager", people: 2 },
	{ name: "Desk User", people: 41 },
	{ name: "Projects User", people: 12 },
	{ name: "Report Manager", people: 3 },
	{ name: "Sales User", people: 14 },
	{ name: "Support Team", people: 8 },
	{ name: "System Manager", people: 2 },
];
export const people_of = (role) => ROLES.find((r) => r.name === role)?.people || 0;

// What each Dataset's readers see on the DocTypes its query reads, and what they read here: the
// honest part of choice 26. A DocType limits a person (its own rules, User Permissions); the
// Dataset does not.
export const LIMITS = {
	assignments: {
		doctype: "ToDo",
		why: __("ToDo shows a person only the ToDos assigned to them or by them"),
		limited: { "Projects User": 11, "Desk User": 39, "Support Team": 8, "Sales User": 13 },
		sees_there: __("their own"),
	},
	invoices: {
		doctype: "Sales Invoice",
		why: __("User Permissions limit them to one Company"),
		limited: { "Sales User": 3, "Accounts User": 1 },
		sees_there: __("one company's"),
	},
};

export const DATASETS = {
	assignments: {
		key: "assignments",
		title: "Assignments",
		sql: ASSIGNMENTS_SQL,
		reads: ["ToDo", "Comment"],
		columns: ASSIGNMENT_COLUMNS,
		rows: ASSIGNMENT_ROWS,
		total: 1284,
		seconds: 0.21,
		roles: [],
		description: "",
		changed: __("Not saved"),
	},
	invoices: {
		key: "invoices",
		title: "Submitted Invoices",
		sql: INVOICES_SQL,
		reads: ["Sales Invoice", "Company"],
		columns: INVOICE_COLUMNS,
		rows: INVOICE_ROWS,
		total: 1688,
		seconds: 0.38,
		roles: ["Sales User"],
		description: __("Every submitted sales invoice, its net total in its company's currency."),
		changed: __("Administrator · yesterday"),
	},
	sign_ins: {
		key: "sign_ins",
		title: "Sign Ins by Day",
		sql: SIGN_INS_SQL,
		reads: ["Activity Log"],
		columns: SIGN_IN_COLUMNS,
		rows: [],
		total: 612,
		seconds: 0.09,
		roles: [],
		description: __("Successful sign ins, a row per person and day."),
		changed: __("Administrator · 3 days ago"),
	},
};

// The refusals a run can meet, in the words ticket 178's backend gives (the `with` one in plainer
// words than its "Read-Only queries are allowed"), and a query that meets each
export const REFUSALS = {
	write: {
		label: __("A write"),
		sql: "update `tabToDo` set status = 'Closed'\nwhere date < curdate()",
		message: __("This query writes, and a Dataset only reads"),
		detail: __("Only a SELECT is run. Changing rows belongs in a script or a form, not here."),
	},
	timeout: {
		label: __("The time limit"),
		sql: "select v.docname, count(*) as changes\nfrom `tabVersion` v\njoin `tabComment` c on c.reference_name = v.docname\ngroup by v.docname",
		message: __("It ran longer than 15 seconds and was stopped"),
		detail: __(
			"Group or filter in the query so it reads fewer rows. Each chart runs it again."
		),
	},
	row_cap: {
		label: __("The row cap"),
		sql: "select * from `tabVersion`",
		message: __("It gives more than 100,000 rows"),
		detail: __("Group or filter in the query. A Dataset reads at most 100,000 rows."),
	},
	with: {
		label: __("A query with `with`"),
		sql: "with open_todos as (\n  select * from `tabToDo` where status = 'Open'\n)\nselect allocated_to, count(*) as open from open_todos\ngroup by allocated_to",
		message: __("A query that starts with `with` is not run"),
		detail: __(
			"Only a query that starts with SELECT is. Write the part in `with` as a subquery: select … from (select …) as open_todos."
		),
	},
};

// The DocTypes a Link column may name, as the DocType picker lists them
export const DOCTYPES = [
	"Activity Log",
	"Comment",
	"Company",
	"Contact",
	"Currency",
	"Customer",
	"DocType",
	"Event",
	"Note",
	"Role",
	"ToDo",
	"User",
	"Web Page",
];
export const CURRENCIES = [
	{ code: "INR", label: "Indian Rupee" },
	{ code: "USD", label: "US Dollar" },
	{ code: "EUR", label: "Euro" },
];

/** A copy of a Dataset to edit in a mockup: its columns and roles may change. */
export function editable(key) {
	const d = DATASETS[key];
	return {
		...d,
		columns: d.columns.map((c) => ({ ...c })),
		roles: [...d.roles],
	};
}
