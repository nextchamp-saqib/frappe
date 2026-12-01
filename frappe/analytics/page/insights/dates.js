// Dates as the Insights page needs them, without Desk's frappe.datetime. A date is a
// "YYYY-MM-DD" string, as the server sends it.

const pad = (n) => String(n).padStart(2, "0");
const ymd = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;

// Now, as the clock reads in `time_zone` (the host's), as a naive Date: the server's times are
// naive in the site's zone, so both are read the same way.
const now_in = (time_zone) => in_zone(new Date(), time_zone);
function in_zone(d, time_zone) {
	if (!time_zone) return d;
	try {
		const parts = Object.fromEntries(
			new Intl.DateTimeFormat("en-US", {
				timeZone: time_zone,
				hourCycle: "h23",
				year: "numeric",
				month: "2-digit",
				day: "2-digit",
				hour: "2-digit",
				minute: "2-digit",
				second: "2-digit",
			})
				.formatToParts(d)
				.map((p) => [p.type, p.value])
		);
		return new Date(
			`${parts.year}-${parts.month}-${parts.day}T${parts.hour}:${parts.minute}:${parts.second}`
		);
	} catch {
		return d;
	}
}

export const today = (time_zone) => ymd(now_in(time_zone));

// A moment's time of day as the site's clock reads it, "14:05:09": what the host's Time format
// writes (critic 6 #29), never the browser's clock
export function time_of(date, time_zone) {
	const d = in_zone(date, time_zone);
	return `${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`;
}

export function now_datetime(time_zone) {
	const d = now_in(time_zone);
	return `${ymd(d)} ${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`;
}

// The same day `months` later, cut to the month's last day ("2026-03-31" + 1 is "2026-04-30").
export function add_months(date, months) {
	const [y, m, d] = String(date).slice(0, 10).split("-").map(Number);
	const first = new Date(y, m - 1 + months, 1);
	const last = new Date(first.getFullYear(), first.getMonth() + 1, 0).getDate();
	return ymd(new Date(first.getFullYear(), first.getMonth(), Math.min(d, last)));
}

const parse = (value) => new Date(String(value).replace(" ", "T"));

// "3 days ago", in the reader's language: whole calendar days, then weeks, months and years cut
// down, as Desk counts them
export function relative_time(value, locale, time_zone) {
	if (!value) return "";
	const then = parse(value);
	const now = now_in(time_zone);
	const rtf = new Intl.RelativeTimeFormat(locale || undefined, { numeric: "always" });
	const day = (d) => new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
	const days = Math.round((day(now) - day(then)) / 86400000);
	if (days <= 0) {
		const minutes = Math.floor((now - then) / 60000);
		if (minutes < 1)
			return new Intl.RelativeTimeFormat(locale || undefined, { numeric: "auto" }).format(
				0,
				"second"
			);
		if (minutes < 60) return rtf.format(-minutes, "minute");
		return rtf.format(-Math.floor(minutes / 60), "hour");
	}
	if (days === 1)
		return new Intl.RelativeTimeFormat(locale || undefined, { numeric: "auto" }).format(
			-1,
			"day"
		);
	if (days < 7) return rtf.format(-days, "day");
	if (days < 31) return rtf.format(-Math.floor(days / 7), "week");
	if (days < 62) return rtf.format(-1, "month");
	if (days < 365) return rtf.format(-Math.floor(days / 30), "month");
	return rtf.format(-Math.floor(days / 365), "year");
}
