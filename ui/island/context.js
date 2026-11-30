// The ambient context a host injects into every island: what the page knows or
// can do that the island's shadow root cannot reach for itself.
//
// The key lives here, next to its reader. `mountVueIsland` provides under it.

import { inject } from "vue";

/**
 * @typedef {Object} IslandHost
 * @property {string} [locale]
 * @property {string|null} [timezone]
 * @property {string|null} [user]
 * @property {string} [base_url]
 * @property {(route: string, options?: { replace?: boolean }) => void} [navigate]
 *           route the host to one of its own pages; `replace` takes the place of the
 *           address on screen instead of adding one, so Back skips it
 * @property {(ask: (to: string) => boolean|Promise<boolean>) => () => void} [before_leave]
 *           while the island holds unsaved work: the host calls `ask` before it goes from the
 *           page to `to` (a link, its sidebar, Back, `navigate`), and stays when it answers false;
 *           a reload or a closed tab gets the browser's own prompt. Returns the release, which the
 *           island calls once the work is saved or gone. See decisions/0020.
 * @property {string} [theme]  the host's live theme, added by `mountVueIsland`
 * @property {(value: any, df: Object, doc?: Object) => string} [format]  a value
 *           as the host prints a field of `df`'s type, as text
 * @property {(value: number, df?: Object, doc?: Object) => string} [format_axis_number]
 *           an axis tick, shortened, in `df`'s unit
 * @property {string|null} [currency]  the site's default currency, for an amount whose
 *           column names none
 * @property {{number_format: string, currencies: Object<string, string>}} [number_formats]
 *           how the host writes a number ("#,##,###.##"), and each currency's own format when
 *           the site writes an amount in its currency's format. See decisions/0021.
 * @property {(message: string, indicator?: string) => void} [notify]  a short message
 *           the host shows outside the island, such as "Link copied"; `indicator` is a
 *           colour: green, blue, orange, red
 * @property {(user: string) => string} [full_name]  a user's name as the host shows
 *           it, such as "Kaveri S." for "sales.kaveri@example.com"
 * @property {boolean} [developer_mode]
 * @property {string|null} [first_day_of_the_week]  as System Settings names the
 *           day, such as "Monday"
 * @property {string} [date_format]  how the site writes a date, as System Settings names
 *           it, such as "dd-mm-yyyy"
 */

/**
 * Injection key for the host context. `Symbol.for`, so an island that carries
 * its own copy of this module still reads what the host provided.
 */
export const hostKey = Symbol.for("frappe:island-host");

/**
 * The host's context, inside an island component.
 *
 * An empty context is a working context. Every field is optional, so a component
 * still renders where nothing is provided, such as in a unit test or under a
 * host that predates the field it wants.
 *
 * @returns {IslandHost}
 */
export function useHost() {
	return inject(hostKey, {});
}
