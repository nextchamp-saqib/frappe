// The titles of a Dataset's rows by their keys, read once per page and shared: the filter bar's chip
// and each card's subtitle say "Delta Advisors", not "P07" (ticket 221, item 7)
import { reactive } from "vue";
import { call } from "frappe-ui";

const known = reactive({});
const asked = {};

/** The dataset a filter's values are the keys of, when it is a Link to a Dataset. */
export const titled_dataset = (filter) =>
	filter?.link_to === "Dataset" ? filter.of_dataset || filter.options || null : null;

/** A key's title once read, else the key: reads the ones not asked yet. */
export function title_of(dataset, key) {
	if (!dataset || key == null || key === "") return key;
	const titles = known[dataset];
	if (!titles || !(key in titles)) want(dataset, [key]);
	return titles?.[key] || key;
}

let waiting = {};
let timer = null;
function want(dataset, keys) {
	const seen = (asked[dataset] ||= new Set());
	const fresh = keys.filter((k) => !seen.has(k));
	if (!fresh.length) return;
	fresh.forEach((k) => seen.add(k));
	(waiting[dataset] ||= []).push(...fresh);
	// the keys of one render asked in one call
	timer ||= setTimeout(async () => {
		const batch = waiting;
		waiting = {};
		timer = null;
		for (const [name, wanted] of Object.entries(batch)) {
			try {
				const found = await call("frappe.analytics.page.insights.api.dataset_titles", {
					dataset: name,
					keys: wanted,
				});
				known[name] = { ...known[name], ...found };
			} catch {
				// the keys stay: a chip says what it holds
			}
		}
	});
}
