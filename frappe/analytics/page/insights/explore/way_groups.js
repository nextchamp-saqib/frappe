// The groupings a currency way added to a step ("One number per currency", grammar N6): each is
// marked in the step with the way that added it (`way`), so a chart saved from Explore (its
// `options.explore`), a kept draft and a copy saved as one's own still know them after a reload
// (critic 7 #8). A chart saved before the mark, or made without Explore, has none: its groupings
// read as the person's, as before.

/** The groups of `next` that `before` did not have, marked as added by `way`; one `before` had
 * keeps its own mark. */
export function mark_way_groups(next, before, way) {
	if (!before) return next;
	return {
		...next,
		group: next.group.map((g) => {
			const was = before.group.find((b) => b.field === g.field);
			if (!was) return { ...g, way };
			return was.way ? { ...g, way: was.way } : g;
		}),
	};
}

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

/** The step's group `field` kept as the person's: its mark goes. */
export function keep_as_own(step, field) {
	return step.group.map((g) => {
		if (g.field !== field || !g.way) return g;
		const { way, ...own } = g;
		return own;
	});
}
