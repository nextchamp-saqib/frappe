// A failed request in the person's words. A refusal the site gave (a ValidationError, a missing
// record, a permission) says the site's reason as plain text; a request that never reached the site,
// or one the site failed on, says only that, since its words are the system's. Pure, so node tests
// it: the caller passes its `__`.

const same = (text, args = []) => text.replace(/\{(\d+)\}/g, (_, i) => args[i] ?? "");

/** `e`: what frappe-ui's `call` rejects with. */
export function error_text(e, __ = same) {
	if (is_unreachable(e))
		return __("Could not reach the site. Check the connection and try again.");
	if (is_server_failure(e)) return __("The site could not answer this time. Try again.");
	if (e?.exc_type === "PermissionError" && !e?.messages?.length)
		return __("You do not have permission to see this. Ask your System Manager for access.");
	if (e?.exc_type === "DoesNotExistError")
		return __("Not found. It may have been deleted or renamed.");
	const text = plain(
		(e?.messages?.length ? e.messages.join(" ") : e?.message) || String(e || "")
	);
	// Frappe's refusal to read a DocType, as the screens name it (grammar T6)
	const refused =
		e?.exc_type === "PermissionError" && /^Insufficient Permission for (.+)$/.exec(text);
	return refused ? __("You cannot read {0}", [refused[1]]) : text;
}

/** A failure that a second try may mend: offered with a Retry. */
export function can_retry(e) {
	return is_unreachable(e) || is_server_failure(e);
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

// no response at all: offline, the site restarting, a request cut off
function is_unreachable(e) {
	return (
		Boolean(e) && !e.response && !e.exc_type && !e.messages?.length && e.name === "TypeError"
	);
}

function is_server_failure(e) {
	const status = e?.status ?? e?.response?.status;
	return status >= 500 && !e?.messages?.length;
}
