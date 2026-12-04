// A refused Dataset query in the page's own words (ticket 178's refusals, choice 24): what is wrong
// as the message, what to do as the detail. The server's words name the Dataset ("Dataset X: its
// query writes…"); the page shows the query under them, so it says the rest. No imports, so the
// node tests read it as it is; `__` is the screen's translate.

const ID = (s, a = []) => String(s).replace(/\{(\d+)\}/g, (_, i) => a[i] ?? "");
const plain = (t) =>
	String(t || "")
		.replace(/<[^>]*>/g, "")
		.trim();

/** {kind, message, detail} for a refusal of `query`, from the server's `text`. */
export function refusal(text, query, __ = ID) {
	const said = plain(text);
	const starts_with = /^\s*(?:--[^\n]*\n\s*)*with\b/i.test(query || "");
	if (/Read-Only queries are allowed/i.test(said) && starts_with)
		return {
			kind: "with",
			message: __("A query that starts with WITH is not run"),
			detail: __(
				"Only a query that starts with SELECT is. Write the part in WITH as a subquery: select … from (select …) as part."
			),
		};
	if (/only reads|Read-Only queries are allowed/i.test(said))
		return {
			kind: "write",
			message: __("This query writes, and a Dataset only reads"),
			detail: __(
				"Only a SELECT is run. Changing rows belongs in a script or a form, not here."
			),
		};
	if (/ran longer than (\d+) seconds/i.test(said)) {
		const seconds = said.match(/ran longer than (\d+) seconds/i)[1];
		return {
			kind: "timeout",
			message: __("It ran longer than {0} seconds and was stopped", [seconds]),
			detail: __(
				"Group or filter in the query so it reads fewer rows. Each chart runs it again."
			),
		};
	}
	if (/gives more than ([\d,.]+) rows/i.test(said)) {
		const digits = said.match(/gives more than ([\d,.]+) rows/i)[1].replace(/\D/g, "");
		const most = Number(digits).toLocaleString();
		return {
			kind: "row_cap",
			message: __("It gives more than {0} rows", [most]),
			detail: __("Group or filter in the query. A Dataset reads at most {0} rows.", [most]),
		};
	}
	if (/comment that is not closed/i.test(said))
		return {
			kind: "comment",
			message: __("A comment in it is not closed"),
			detail: __("Close it with */, or remove it."),
		};
	const missing = said.match(/its query gives no column (\S+)/i);
	if (missing)
		return {
			kind: "missing",
			message: __("Its query no longer gives column {0}", [missing[1]]),
			detail: __("Run the query to see what it gives now, then save."),
		};
	const refused = said.match(/the database refused its query(?::\s*([\s\S]*))?$/i);
	// a column the tables do not have, as MariaDB, Postgres and SQLite name it
	const unknown = refused?.[1]?.match(
		/Unknown column '([^']+)'(?: in '([^']+)')?|column "?([^"\s]+)"? does not exist|no such column: (\S+)/i
	);
	if (unknown) {
		const column = unknown[1] || unknown[3] || unknown[4];
		const where = unknown[2] && !/field list|SELECT/i.test(unknown[2]) ? unknown[2] : "";
		return {
			kind: "unknown_column",
			message: where
				? __("No column {0} here, in {1}", [column, where])
				: __("No column {0} here", [column]),
			detail: __("Check its spelling, and that its table is in the query."),
		};
	}
	if (refused)
		return {
			kind: "database",
			message: __("The database refused this query"),
			detail: refused[1] || "",
		};
	return { kind: "other", message: said || __("The query could not run"), detail: "" };
}
