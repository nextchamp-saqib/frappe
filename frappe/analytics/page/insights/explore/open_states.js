// Three small rules of how Explore opens and shows a state, pure so node tests them (critic 6 #30,
// #44, #11). use_explore.js and explore_screen.vue call them.

/** Whether a chart's steps differ from it as saved. Nothing changed while the saved steps are not
 * known yet (a saved chart still loading: `saved` null). `same(a, b)` compares two step lists as
 * the screen reads them. */
export function unsaved({ chart, saved, own, same = () => false }) {
	if (!chart || saved === null || saved === undefined) return false;
	if (JSON.stringify(own) === saved) return false;
	return !same(JSON.parse(saved || "[]"), own);
}

/** Whether a failed read of a step's fields means its DocType is not on this site: a
 * DoesNotExistError on a DocType source, nothing else (a missing saved metric, a refusal). */
export function not_on_site(e, source) {
	return e?.exc_type === "DoesNotExistError" && source?.type === "DocType";
}

/** The item an empty result's button opens: "period" is the first step's period, "<step>:<field>"
 * a filter of that step. Its selector matches filters_section.vue's rows (`data-row="date"`,
 * `data-row="filter:<fieldname>"`) under step_sections.vue's `data-step`, or the value that says
 * the filter as its condition (values_section.vue's `data-keeps`, choice 41 B). */
export function filter_item_selector(which, escape = (s) => s) {
	const [step, field] = which === "period" ? ["0", null] : String(which).split(/:(.*)/s);
	const row = field ? `[data-row="filter:${escape(field)}"]` : "[data-row=date]";
	const own = `[data-step="${step}"] [data-section-filters] ${row} [data-item-open]`;
	return field ? `${own}, [data-keeps="${step}:${escape(field)}"] [data-item-open]` : own;
}
