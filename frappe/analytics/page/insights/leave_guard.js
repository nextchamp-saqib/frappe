// Unsaved work is not lost in silence: while `unsaved()` holds, the host asks `ask(to)` before it
// leaves the page by any way out it routes (ui/island/decisions/0020). `ask` resolves true to
// leave, once it has thrown the work away, or false to stay. A host without `before_leave` gets
// the browser's own prompt on a reload or a close, and nothing else.
import { getCurrentScope, onScopeDispose, watch } from "vue";

export function ask_before_leaving(host, unsaved, ask) {
	let release = null;
	// asked again when the host calls: the work may have been saved since
	const guard = async (to) => (unsaved() ? Boolean(await ask(to)) : true);
	const unload = (event) => {
		if (!unsaved()) return;
		event.preventDefault();
		event.returnValue = "";
	};

	function hold(on) {
		if (on && !release) {
			if (host?.before_leave) release = host.before_leave(guard);
			else {
				window.addEventListener("beforeunload", unload);
				release = () => window.removeEventListener("beforeunload", unload);
			}
		} else if (!on && release) {
			release();
			release = null;
		}
	}

	// sync: a Save that navigates in the same tick has released the hold by then
	watch(() => Boolean(unsaved()), hold, { immediate: true, flush: "sync" });
	if (getCurrentScope()) onScopeDispose(() => hold(false));
}

/** A question the person answers in a dialog: `open` shows it, `answer(yes)` settles it. */
export function pending_question(shown) {
	let settle = null;
	return {
		ask() {
			settle?.(false);
			shown.value = true;
			return new Promise((resolve) => (settle = resolve));
		},
		answer(yes) {
			shown.value = false;
			const s = settle;
			settle = null;
			s?.(Boolean(yes));
		},
	};
}
