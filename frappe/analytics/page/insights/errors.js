// A failed request in the person's words. A refusal the site gave (a ValidationError, a missing
// record, a permission) says the site's reason as plain text; a request that never reached the site,
// or one the site failed on, says only that, since its words are the system's. Pure, so node tests
// it: the caller passes its `__`.

import { time_of } from "./dates.js";

const same = (text, args = []) => text.replace(/\{(\d+)\}/g, (_, i) => args[i] ?? "");

/** `e`: what frappe-ui's `call` rejects with. */
export function error_text(e, __ = same) {
	if (is_unreachable(e))
		return __("Could not reach the site. Check the connection and try again.");
	if (is_server_failure(e)) return __("The site could not answer this time. Try again.");
	if (e?.exc_type === "PermissionError" && !site_words(e).length)
		return __("You do not have permission to see this. Ask your System Manager for access.");
	if (e?.exc_type === "DoesNotExistError")
		return __("Not found. It may have been deleted or renamed.");
	const words = site_words(e);
	const text = plain((words.length ? words.join(" ") : e?.message) || String(e || ""));
	// Frappe's refusal to read a DocType, as the screens name it (grammar T6)
	const refused =
		e?.exc_type === "PermissionError" && /^Insufficient Permission for (.+)$/.exec(text);
	return refused ? __("You cannot read {0}", [refused[1]]) : text;
}

/** A moment as the site writes a time (`host.format` of a Time, System Settings' Time Format) on
 * the site's clock (`host.timezone`), never the browser's (critic 6 #29); without a host, "14:05". */
export function clock_text(at, { time_zone = null, format = null } = {}) {
	if (!at) return "";
	const hms = time_of(at, time_zone);
	let text = "";
	try {
		text = format ? format(hms, { fieldtype: "Time" }) : "";
	} catch {
		text = "";
	}
	return text || hms.slice(0, 5);
}

/** A refresh that failed while a result is on screen: the result stays, said to be of `at` (a
 * Date), with what failed under it and a Retry (grammar T5). `more`: the next page failed, the
 * rows read so far stay. `host` gives the site's clock and its time format (`clock_text`). */
export function stale_note(e, at, { __ = same, host = null, more = false } = {}) {
	const time = clock_text(at, { time_zone: host?.timezone, format: host?.format });
	return {
		text: more
			? __("Could not load more rows")
			: time
			? __("Could not refresh: this is the result of {0}", [time])
			: __("Could not refresh: this is the result from before"),
		// a dashboard card's line: the time first, so a narrow card does not cut it
		short: more
			? __("Could not load more rows")
			: time
			? __("Not refreshed since {0}", [time])
			: __("Not refreshed"),
		description: error_text(e, __),
	};
}

/** A failure that a second try may mend: offered with a Retry. */
export function can_retry(e) {
	return is_unreachable(e) || is_server_failure(e) || is_rate_limited(e);
}

/** A save refused because the document changed since the screen read it (`check_if_latest`). */
export function is_changed_since(e) {
	return e?.exc_type === "TimestampMismatchError";
}

export function is_permission_error(e) {
	return e?.exc_type === "PermissionError" || /not permitted|permission/i.test(error_text(e));
}

/** Markup the site puts in its messages (`<strong>Purchase Order</strong>`), as text. */
export function plain(text) {
	const html = String(text ?? "");
	if (!/[<&]/.test(html)) return html;
	if (typeof DOMParser !== "undefined")
		return new DOMParser().parseFromString(html, "text/html").body.textContent || "";
	return html.replace(/<[^>]*>/g, "");
}

// frappe-ui's stand-in when the site sent no message of its own
const PLACEHOLDER = "Internal Server Error";

function site_words(e) {
	return (e?.messages || []).filter((m) => m && m !== PLACEHOLDER);
}

// no response at all: offline, the site restarting, a request cut off. The browser's own words
// for it: a fault in the page's code is a TypeError too, and no Retry mends it.
function is_unreachable(e) {
	return (
		Boolean(e) &&
		!e.response &&
		!e.exc_type &&
		e.name === "TypeError" &&
		/failed to fetch|networkerror|load failed|network request failed/i.test(e.message || "")
	);
}

// the site's rate limit: a later try is answered
function is_rate_limited(e) {
	return (e?.status ?? e?.response?.status) === 429;
}

// the site failed on the request: what it says then is its exception, not a reason
function is_server_failure(e) {
	return (e?.status ?? e?.response?.status) >= 500;
}
