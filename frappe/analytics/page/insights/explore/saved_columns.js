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
		count(
			users.dashboards?.length || 0,
			"1 dashboard's filter",
			"{0} dashboards' filters",
			__
		),
	]
		.filter(Boolean)
		.join(", ");
}

/** What a change to the saved column `name` of `source` changes, read from the server. */
export async function change_words(call, name, source, __) {
	try {
		const used = users_words(
			await call("frappe.analytics.doctype.analytics_column.analytics_column.column_users", {
				name,
			}),
			__
		);
		return used
			? __("Saved on {0}: used by {1}, which change with it.", [source, used])
			: __("Saved on {0}: every chart that uses it changes with it.", [source]);
	} catch {
		return __("Saved on {0}: every chart that uses it changes with it.", [source]);
	}
}

/** A column's definition in one form, its keys sorted: two that do the same compare equal. */
export function canonical(value) {
	const sort = (v) =>
		Array.isArray(v)
			? v.map(sort)
			: v && typeof v === "object"
			? Object.fromEntries(
					Object.keys(v)
						.sort()
						.map((k) => [k, sort(v[k])])
			  )
			: v;
	return JSON.stringify(sort(value ?? null));
}

/** The keys of a step whose values are a person's words, not names: a key changed keeps them. */
export const WORDS = new Set(["label", "ui", "title"]);
