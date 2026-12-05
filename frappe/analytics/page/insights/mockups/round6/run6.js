// What the sixth round's mockups compute (ticket 185), kept apart from Vue so the node tests can
// read it: a connection test's answer for each thing the far side can do, the words a failed read
// gives a reader and a System Manager, and a table's columns as a Table Dataset first guesses them.
// The sentences are the backend's (ticket 184: data_source.py test_connection, datasets.py
// connect_failed and say_source_failed), with invented hosts and accounts.

export const PORTS = { MariaDB: 3306, Postgres: 5432 };

/** The port a database type listens on when none is given. */
export const default_port = (type) => PORTS[type] || null;

/** What the far side does when it is tested, as the mockups' scenario buttons name it. */
export const SCENARIOS = ["read_only", "can_write", "not_known", "login", "unreached", "private"];

/**
 * A connection test of `source` (its fields as the form holds them) when the far side does
 * `scenario`. {ok, can_write: true|false|null, theme, title, detail, seconds}
 */
export function test_outcome(scenario, source, __ = (s, a) => fill(s, a)) {
	const host = source.host || "";
	const port = source.port || default_port(source.database_type);
	if (!host.trim())
		return failed(
			__("Data Source {0}: {1}", [source.title || __("New"), __("it has no host")])
		);
	if (scenario === "read_only")
		return {
			ok: true,
			can_write: false,
			seconds: 0.04,
			theme: "green",
			title: __("Connected in {0} s", ["0.04"]),
			detail: __("Its account can only read."),
		};
	if (scenario === "can_write")
		return {
			ok: true,
			can_write: true,
			seconds: 0.05,
			theme: "amber",
			title: __("Connected in {0} s. Its account can change data.", ["0.05"]),
			detail: __(
				"Every read runs in a read-only transaction, but an account that can only read is safer. It can be saved as it is."
			),
		};
	if (scenario === "not_known")
		return {
			ok: true,
			can_write: null,
			seconds: 0.04,
			theme: "gray",
			title: __("Connected in {0} s", ["0.04"]),
			detail: __(
				"Whether its account can change data is not known: its rights come from a role."
			),
		};
	if (scenario === "login")
		return failed(
			__("It refused the login of {0}", [source.username || "?"]),
			__("Check the user name and the password. The database said: Access denied for user."),
			false
		);
	if (scenario === "unreached")
		return failed(
			__("{0} did not answer within {1} seconds", [host, 5]),
			__(
				"Check the host and the port ({0}), and that this server may reach it through any firewall.",
				[port]
			),
			false
		);
	if (scenario === "private")
		return failed(
			__("{0} is at {1}, an address of a private network", [host, "10.20.0.14"]),
			__(
				"Only whoever runs the server can allow it: they add the host to {0} in the site's config.",
				["data_source_allowed_hosts"]
			),
			false
		);
	return failed(__("It could not be reached"));
}

function failed(title, detail = "", known = null) {
	return { ok: false, can_write: known, seconds: null, theme: "red", title, detail };
}

/** What the account may do, in the words the form shows beside its test: a line and its theme. */
export function account_words(can_write, __ = (s, a) => fill(s, a)) {
	if (can_write === true) return { theme: "amber", text: __("Can change data") };
	if (can_write === false) return { theme: "green", text: __("Can only read") };
	return { theme: "gray", text: __("Not known if it can change data") };
}

export const REASONS = ["down", "slow", "login"];

/**
 * What a failed read of `label` on Data Source `source` says. A reader gets one neutral sentence,
 * the same for every reason; a System Manager gets the reason and a way to the source.
 * {message, detail, reason}
 */
export function failure_words(
	reason,
	{ viewer, source, label, host = "" },
	__ = (s, a) => fill(s, a)
) {
	if (viewer !== "manager")
		return {
			message: __("{0} could not be read just now", [label]),
			detail: __("A System Manager can see why."),
			reason: null,
		};
	const message = {
		down: __("Data Source {0} did not answer", [source]),
		slow: __("Data Source {0}: its query passed 15 seconds", [source]),
		login: __("Data Source {0} refused its login", [source]),
	}[reason];
	const detail = {
		down: __(
			"Nothing answered at {0} within 5 seconds. Test its connection when the database is back.",
			[host]
		),
		slow: __("Make the query lighter, or filter it, on its Dataset."),
		login: __("Its password may have changed on the database: enter the new one."),
	}[reason];
	return { message, detail, reason };
}

/** A table's columns as a Table Dataset first gives them: the type the database's own type maps to. */
export function guess_columns(table) {
	return table.columns.map((c) => ({
		fieldname: c.name,
		fieldtype: FIELDTYPES[c.type] || "Data",
		options: "",
		db_type: c.type,
		names_of: c.names_of || null,
	}));
}

// the database's types, MariaDB's and Postgres's, as ticket 184's fieldtype_of maps them
const FIELDTYPES = {
	int: "Int",
	bigint: "Int",
	integer: "Int",
	"tinyint(1)": "Int",
	decimal: "Float",
	numeric: "Float",
	double: "Float",
	varchar: "Data",
	text: "Data",
	"character varying": "Data",
	enum: "Data",
	json: "Data",
	jsonb: "Data",
	uuid: "Data",
	boolean: "Check",
	date: "Date",
	datetime: "Datetime",
	timestamp: "Datetime",
	timestamptz: "Datetime",
};

/** "{0} and {1}" filled, for the tests: the island's translate does the same. */
export function fill(s, a = []) {
	return String(s).replace(/\{(\d+)\}/g, (_, i) => (a[i] === undefined ? "" : String(a[i])));
}
