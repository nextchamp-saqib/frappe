// The groupings a currency way added to a step ("One number per currency", grammar N6), from
// before the screens read amounts apart themselves (S1): each is marked in the step with the way
// that added it (`way`), as a chart saved from Explore (its `options.explore`) or a kept draft
// holds it. Group By leaves them out (S2). A chart saved before the mark, or made without
// Explore, has none: its groupings read as the person's, as before.

/** "step:field" of every grouping a way added, for the panel to say so. */
export function way_group_keys(steps) {
	return new Set(
		(steps || []).flatMap((s, k) =>
			(s?.group || []).filter((g) => g.way).map((g) => `${k}:${g.field}`)
		)
	);
}

/** The step's groups without those a way added, and that way (null when none). */
export function without_way_groups(step) {
	const added = (step?.group || []).filter((g) => g.way);
	return {
		group: (step?.group || []).filter((g) => !g.way),
		way: added[0]?.way || null,
		count: added.length,
	};
}
