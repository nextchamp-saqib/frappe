// A saved column (Analytics Column) in a person's words: what uses it, said before a change to it
// is saved (R254), and on the Columns list.

const count = (n, one, many, __) => (n === 1 ? __(one) : n ? __(many, [n]) : "");

/** "2 charts, 1 Metric": what `users` ({charts, metrics, columns}, `column_users`) holds. */
export function users_words(users, __) {
	if (!users) return "";
	return [
		count(users.charts?.length || 0, "1 chart", "{0} charts", __),
		count(users.metrics?.length || 0, "1 Metric", "{0} Metrics", __),
		count(users.columns?.length || 0, "1 column", "{0} columns", __),
	]
		.filter(Boolean)
		.join(", ");
}

/** What a change to the saved column `name` of `source` changes, read from the server; "" when
 * nothing uses it, or it could not be read. */
export async function change_words(call, name, source, __) {
	try {
		const used = users_words(
			await call("frappe.analytics.doctype.analytics_column.analytics_column.column_users", {
				name,
			}),
			__
		);
		return used ? __("Saved on {0}: used by {1}, which change with it.", [source, used]) : "";
	} catch {
		return "";
	}
}
