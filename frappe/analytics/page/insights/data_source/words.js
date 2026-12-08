// What the Data Source pages say (choices 27 A and 29 A), kept apart from Vue so node tests it:
// the port a type listens on, what a connection test's answer looks like, the account's three
// states, and a failed read of a Dataset on a source in a few words. Pure: the caller passes `__`.

const same = (text, args = []) => text.replace(/\{(\d+)\}/g, (_, i) => args[i] ?? "");

export const TYPES = ["MariaDB", "Postgres", "DuckDB", "ClickHouse"];
export const PORTS = { MariaDB: 3306, Postgres: 5432, ClickHouse: 8123 };

/** The port a database type listens on when none is given. */
export const default_port = (type) => PORTS[type] || null;

/** What a Data Source is, as its page holds it: a new one is MariaDB on its port, encrypted. */
export function blank_source() {
	return {
		title: "",
		enabled: 1,
		database_type: "MariaDB",
		host: "",
		port: 3306,
		database_name: "",
		schema: "",
		username: "",
		ssl_mode: "Required",
		duckdb_file: "",
		file_name: "",
	};
}

/** The kinds (`api.get_source_kinds`) as its select lists them: one whose extra this server lacks
 * is listed, greyed, with what it needs. */
export function kind_options(kinds) {
	return kinds.map((k) => ({
		label: k.missing ? `${k.name}: ${k.missing}` : k.name,
		value: k.name,
		disabled: Boolean(k.missing),
	}));
}

/** Whether a kind takes a setting; a kind not known yet takes a database's. */
export function takes(kind, field) {
	return kind ? kind.fields.includes(field) : field !== "duckdb_file" && field !== "file_name";
}

/** A file's name, from its URL. */
export const file_name_of = (url) =>
	decodeURIComponent(
		String(url || "")
			.split("/")
			.pop()
	);

// the fields a test or a save sends, and that an unsaved change is found in
export const FIELDS = [
	"enabled",
	"database_type",
	"host",
	"port",
	"database_name",
	"schema",
	"username",
	"ssl_mode",
	"duckdb_file",
	"file_name",
];
export const settings_of = (s) =>
	JSON.stringify(FIELDS.map((f) => (s[f] === "" || s[f] === undefined ? null : String(s[f]))));

/** What is missing before it can be tested or saved, or "". */
export function missing(source, { saved = false, password = "" } = {}, __ = same) {
	if (source.database_type === "DuckDB") {
		const named = String(source.file_name || "").trim();
		if (!source.duckdb_file && !named)
			return __("Upload its file, or give a name in the analytics folder");
		if (source.duckdb_file && named)
			return __("Give an uploaded file or a name in the folder, not both");
		return "";
	}
	if (!String(source.host || "").trim()) return __("Give its host");
	if (!String(source.database_name || "").trim()) return __("Give its database");
	if (!String(source.username || "").trim()) return __("Give its user");
	if (source.port && !/^\d+$/.test(String(source.port).trim()))
		return __("Its port is a number");
	if (!saved && !password) return __("Give its password");
	return "";
}

/** What the account may do, as its badge says it: can only read, can change data (a warning), or
 * not known (a quiet note). */
export function account_words(can_write, __ = same) {
	if (can_write === true) return { theme: "amber", text: __("Can change data") };
	if (can_write === false) return { theme: "green", text: __("Can only read") };
	return {
		theme: "gray",
		text: __("Not known"),
		title: __("Whether it can change data is not known"),
	};
}

/** A test's answer (`api.test_data_source`) as an Alert: green when its account can only read,
 * amber when it can change data, gray when that is not known, red when it failed. */
export function outcome_theme(answer) {
	if (!answer?.ok) return "red";
	if (answer.can_write === true) return "amber";
	if (answer.can_write === false) return "green";
	return "gray";
}

// the server's kinds of a failed read (datasets.py SourceError and its kinds)
const SOURCE_KINDS = {
	SourceError: "failed",
	SourceUnreachable: "down",
	SourceLoginRefused: "login",
	SourceAddressRefused: "address",
	SourceOff: "off",
};

/**
 * A failed read of a Dataset on a Data Source, or of a Dataset too slow, in the few words a card
 * shows (choice 29 A), or null for any other failure. `e`: what `call` rejects with; `label`: the
 * card's title. A System Manager's words link the source (or the Dataset, when it is slow): they
 * get the reason and a way there; anyone else one neutral sentence, the same for every reason.
 * {kind, message, detail, open: {label, href} | null}
 */
export function read_failure(e, label, __ = same) {
	const slow = e?.exc_type === "DatasetTooSlow";
	const kind = slow ? "slow" : SOURCE_KINDS[e?.exc_type];
	if (!kind) return null;
	const html = (e.messages || []).join(" ");
	const link = slow
		? /<a href="(\/desk\/insights\/datasets\/[^"]+)"[^>]*>([^<]*)<\/a>/.exec(html)
		: /<a href="(\/desk\/insights\/data-sources\/[^"]+)"[^>]*>([^<]*)<\/a>/.exec(html);
	if (!link)
		return {
			kind,
			message: __("{0} could not be read just now", [label || __("The result")]),
			detail: __("A System Manager can see why."),
			open: null,
		};
	const name = unescape_html(link[2]);
	const text = plain(html);
	const reason = slow
		? ""
		: text.split(" could not be read: ").slice(1).join(" could not be read: ");
	const message = {
		down: __("Data Source {0} did not answer", [name]),
		login: __("Data Source {0} refused its login", [name]),
		address: __("Data Source {0} is at a private address", [name]),
		off: __("Data Source {0} is turned off", [name]),
		failed: __("Data Source {0} could not be read", [name]),
		slow: __("Dataset {0} ran longer than 15 seconds", [name]),
	}[kind];
	const detail = slow
		? __("Group or filter in its query, so it gives its rows sooner.")
		: kind === "off"
		? __("Turn it on to read it again.")
		: capital(reason) || "";
	return {
		kind,
		message,
		detail,
		open: {
			label: slow ? __("Open Dataset {0}", [name]) : __("Open {0}", [name]),
			href: link[1],
			icon: slow ? "lucide-database" : "lucide-database-zap",
		},
	};
}

/** A failed read's buttons: Retry, unless a System Manager can see it is turned off (nothing to
 * retry until it is on), and for a System Manager the way to what failed. */
export function failure_actions(failed, __ = same) {
	if (!failed) return [];
	return [
		...(failed.kind === "off" && failed.open
			? []
			: [{ key: "retry", label: __("Retry"), icon: "lucide-rotate-cw" }]),
		...(failed.open
			? [{ key: "open", label: failed.open.label, icon: failed.open.icon }]
			: []),
	];
}

const capital = (s) => (s ? s[0].toUpperCase() + s.slice(1) : s);

function unescape_html(s) {
	return String(s)
		.replace(/&lt;/g, "<")
		.replace(/&gt;/g, ">")
		.replace(/&quot;/g, '"')
		.replace(/&#x27;|&#39;/g, "'")
		.replace(/&amp;/g, "&");
}

function plain(html) {
	return unescape_html(String(html).replace(/<[^>]*>/g, ""));
}
