// What a pick in a dashboard filter's picker does (filter_control.vue). Pure, so it is tested with
// `node --test`: a pick that threw once stayed unseen for a day (ticket 111, fault 1).
import { BETWEEN, between_key } from "./periods.js";

export const ANY = "__any";
export const NOT = "__not";

/** `{value}` for the bar (null is Any), `{where, on, field}` for a card in Where it applies
 * (`field` is `[doctype, field]` when the row names one), or null when the pick sets nothing. */
export function picked({ item, value, path } = {}) {
	if (path?.[0]?.key === "where" && item && path.length === 3) {
		const where = path[1].key;
		if (item.key === NOT) return { where, on: false, field: null };
		return {
			where,
			on: true,
			field: item.doctype ? [item.doctype, item.field ?? null] : null,
		};
	}
	if (value?.between) return { value: between_key(value.between[0], value.between[1]) };
	if (!item || item.key === BETWEEN) return null;
	return { value: item.key === ANY ? null : item.key };
}
