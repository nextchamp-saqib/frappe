// The saved metrics a value picker offers (grammar P4, U3): the source's certified ones are its
// first group; a search finds every saved metric the reader can compute by its name, one of
// another DocType said with its DocType, as the picker's "A saved metric…" step lists them
// (critic 5 #6: two searches in one picker agree).
const ID = (t, a) => (a ? t.replace(/\{(\d+)\}/g, (_, k) => a[k]) : t);

/** A metric's mark, the same in every list that shows one (critic 5 C-27): certified, or not. */
export function metric_icon(m) {
	return m?.certified ? "lucide-badge-check" : "lucide-sigma";
}

/** A level (stock on hand, open tickets) says so where it is picked: "at month end" (choice 30 C);
 * one stated for each month (recurring revenue) "level by month" (223). */
export function level_hint(m, hint, __ = ID) {
	// as the mockup says it: how it reads, not where it reads from (the name says that)
	if (m?.over_time === "snapshot") return __("level by {0}", [__(m.grain || "month")]);
	return m?.over_time === "to_date" ? __("at month end") : hint;
}

/** A balance's hint is how it reads, so a long name gives way to it (RowLabel's `whole_hint`). A
 * level by month's "level by month" is longer: the name stays whole and the hint is cut (223's
 * review: "Net Recurring Re…" told no two Metrics apart). */
export const level_hint_whole = (m) => m?.over_time === "to_date" || undefined;

/** `saved`: search_metrics' answer for every DocType; `self`: the step's DocType, or
 * `{dataset}` for a Dataset's step. */
export function saved_metric_rows(saved, self, __ = ID) {
	const row = (m, hint) => ({
		key: `saved:${m.name}`,
		label: m.metric_name || m.name,
		hint: level_hint(m, hint, __),
		hint_always: level_hint_whole(m),
		hint_whole: level_hint_whole(m),
		icon: metric_icon(m),
		number: { kind: "saved", name: m.name },
	});
	const own = (m) =>
		self?.dataset ? Boolean(m.dataset) && m.dataset === self.dataset : m.doctype === self;
	const certified = saved.filter((m) => own(m) && m.certified).map((m) => row(m, ""));
	const search = saved
		.filter((m) => !(own(m) && m.certified))
		.map((m) => ({
			...row(
				m,
				own(m)
					? __("saved metric")
					: m.doctype
					? __(m.doctype)
					: m.dataset
					? __("Dataset {0}", [m.dataset])
					: __("several DocTypes")
			),
			group: __("Saved metrics"),
		}));
	return { certified, search };
}
