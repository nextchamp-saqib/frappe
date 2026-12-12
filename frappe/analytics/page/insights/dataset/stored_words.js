// What a screen says of a Stored Dataset's rows (ticket 196): when they are from, how often they
// refresh, and, to a System Manager, that the last refresh failed. A result's `dataset_reads` say
// it (`frappe.analytics.datasets.DatasetSource`); a Live Dataset's reads keep their words.
import { read_from_query } from "../explore/state.js";

const fill = (t, a = []) => t.replace(/\{(\d+)\}/g, (_, i) => a[i]);

/** The read of stored rows that are oldest, of a result's Dataset reads; none when all are live.
 * A far source's figures kept from an earlier read (`kept`, ticket 247) are as old as that read. */
export function oldest_stored(reads) {
	const stored = (reads || []).filter((r) => (r.stored || r.kept) && r.as_of);
	return stored.sort((a, b) => String(a.as_of).localeCompare(String(b.as_of)))[0] || null;
}

/** When stored rows are from, as the site's clock wrote it (naive, "2026-12-06 09:00:12"): the
 * time alone on `today`, the day and the time in this year, the day alone before it. */
export function as_of_words(as_of, { today = "", locale = undefined } = {}) {
	const [day, time = ""] = String(as_of || "")
		.replace("T", " ")
		.split(" ");
	if (!day) return "";
	const hm = time.slice(0, 5);
	if (day === today) return hm;
	const [y, m, d] = day.split("-").map(Number);
	const same_year = Boolean(today) && Number(today.slice(0, 4)) === y;
	const said = new Intl.DateTimeFormat(locale || "en-GB", {
		day: "numeric",
		month: "short",
		...(same_year ? {} : { year: "numeric" }),
	}).format(new Date(y, m - 1, d));
	return same_year ? `${said}, ${hm}` : said;
}

/** How often a Stored Dataset refreshes, in a foot's words. */
export function every_words(every, __ = fill) {
	return { Hourly: __("hourly"), Weekly: __("weekly") }[every] || __("daily");
}

/** How long a far source keeps a chart's figures (its "Keep results for"), in a foot's words. */
export function keep_words(keep, __ = fill) {
	return { "15 minutes": __("15 minutes"), "A day": __("a day") }[keep] || __("an hour");
}

/** A result's foot (Explore, a Dataset's rows): "rows as of 9:00, refreshed daily" for stored
 * rows, else what a live read says ("read from its query now, in 0.4 s"). */
export function rows_from(reads, __ = fill, { today = "", locale = undefined } = {}) {
	const stored = oldest_stored(reads);
	if (!stored) return read_from_query(reads, __);
	if (!stored.stored)
		return __("figures as of {0}, kept {1}", [
			as_of_words(stored.as_of, { today, locale }),
			keep_words(stored.keep_results, __),
		]);
	return __("rows as of {0}, refreshed {1}", [
		as_of_words(stored.as_of, { today, locale }),
		every_words(stored.refresh_every, __),
	]);
}

/** A card's subtitle part: "as of 9:00", or nothing for live rows. */
export function card_as_of(reads, __ = fill, { today = "", locale = undefined } = {}) {
	const stored = oldest_stored(reads);
	return stored ? __("as of {0}", [as_of_words(stored.as_of, { today, locale })]) : "";
}

/** A refresh that failed, for a System Manager (`refresh_failed` is said to no one else): the
 * Dataset, the card's line and why. */
export function failed_refresh(reads, __ = fill, { today = "", locale = undefined } = {}) {
	const read = (reads || []).find((r) => r.refresh_failed);
	if (!read) return null;
	const when = read.stored ? as_of_words(read.as_of, { today, locale }) : "";
	return {
		dataset: read.name,
		short: when
			? __("Refresh failed: rows as of {0}", [when])
			: __("Refresh failed: read live for now"),
		why: read.refresh_failed,
	};
}
