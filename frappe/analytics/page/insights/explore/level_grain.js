// A level read by a grain (ticket 223): a date's grains finer than it are greyed, with the reason the
// engine would give (`spec.grain_words`), not offered and then refused.

import { SPEC_UNITS } from "./state.js";

const ID = (s, a = []) => String(s).replace(/\{(\d+)\}/g, (_, k) => a[k] ?? "");
const say = (s, a) => (globalThis.__ || ID)(s, a);
const ORDER = ["hour", "day", "week", "month", "quarter", "year"];

/** The levels among a result's columns, each `{label, grain}`. */
export function levels_of(columns) {
	return (columns || [])
		.filter((c) => c.kind === "metric" && c.over_time === "snapshot" && c.grain)
		.map((c) => ({ label: c.label || c.name, grain: c.grain }));
}

/** A grain list (`levels.grain_level`) with each grain finer than a level's disabled, its `title`
 * saying why. */
export function grey_finer(level, levels) {
	if (!levels.length) return level;
	for (const group of level.groups)
		group.items = group.items.map((it) => {
			const unit = SPEC_UNITS[it.key];
			const finer = levels.find((l) => ORDER.indexOf(unit) < ORDER.indexOf(l.grain));
			if (!finer) return it;
			return {
				...it,
				disabled: true,
				title: say("{0} is read by {1}: group by {1} or longer", [
					finer.label,
					say(finer.grain),
				]),
			};
		});
	return level;
}

/** A Group By list whose date rows open on grains, those finer than a level greyed. */
export function grey_finer_grains(level, columns) {
	const levels = levels_of(columns);
	if (!levels.length) return level;
	const of_grains = (l) => l?.groups?.every((g) => g.items.every((it) => it.key in SPEC_UNITS));
	for (const group of level.groups)
		for (const it of group.items)
			if (it.next) {
				const next = it.next;
				it.next = () => {
					const opened = next();
					return of_grains(opened) ? grey_finer(opened, levels) : opened;
				};
			}
	return level;
}
