// The way each person reads a metric whose amounts are in several currencies ("per_company",
// "per_currency"), kept in that person's user settings of Metric, so a tile and the metric's page
// show it the same way on every visit. Only the way's name is kept: its spec is the one the
// engine offers for the metric as it is now.
import { call } from "frappe-ui";

const DOCTYPE = "Metric";
const KEY = "analytics_ways";

let loaded = null;

// the person's ways; a failed read is not taken for none, so nothing is written over them
function ways() {
	if (!loaded) {
		const now = call("frappe.model.utils.user_settings.get", { doctype: DOCTYPE }).then(
			(s) => {
				const ways = JSON.parse(s || "{}")[KEY];
				return ways && typeof ways === "object" ? ways : {};
			}
		);
		loaded = now;
		now.catch(() => loaded === now && (loaded = null));
	}
	return loaded;
}

// the name of the way kept for `metric`, or ""
export async function kept_way(metric) {
	try {
		return (await ways())[metric] || "";
	} catch {
		return "";
	}
}

// the way kept for `metric`, if the engine still offers it for this refusal
export async function way_of(metric, refused) {
	const name = await kept_way(metric);
	return (name && (refused?.ways || []).find((w) => w.way === name)) || null;
}

// keeps `way` (a way's name, or "" to read the refusal again) for `metric`; one change after
// another, as user settings merge one key deep and the whole map goes back each time
let saving = Promise.resolve();
export function keep_way(metric, way) {
	loaded = ways().then((w) => {
		const now = { ...w };
		if (way) now[metric] = way;
		else delete now[metric];
		return now;
	});
	const now = loaded;
	saving = saving
		.catch(() => {})
		.then(() => now)
		.then((map) =>
			call("frappe.model.utils.user_settings.save", {
				doctype: DOCTYPE,
				user_settings: JSON.stringify({ [KEY]: map }),
			})
		)
		.catch((e) => {
			// not kept: what is kept is read again
			if (loaded === now) loaded = null;
			throw e;
		});
	return saving;
}
