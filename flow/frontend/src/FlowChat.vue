<!-- Flow's chat on a page of a frappe-ui app, in the app's own Vue tree: the conversation only,
     on the app's theme, dialogs and toasts. The app gives the route as `path` and the chat it asks
     for as `asked`, hears `navigate`, and fills its header from `title` and `actions`.
     With `single`, the page keeps one conversation for good: no chat list, no agent, model, mode or
     skill to pick, no rewind, and a message sent during a run joins it. A message sent while it
     opens waits for it, and one that cannot be opened offers to try again. The page may draw things of
     its own in the thread (`things`, `thingView`), a line over the box (slot `note`),
     what stands there while it opens (slot `opening`), what stands by the send button (slot `toolbar`), what the "+" of a `round-box` opens (slot `plus`), and the thread itself, to lay it out on its own from `@flow/ui-core/thread.js` and
     `ThreadRows` (slot `thread`; it takes the place of `MessageList`, with the store, the box and the drops as they are). What is selected in the thread can be quoted.
     With `reading` the thread is laid out for reading, with `drawsThing` and `sourceHidden` to say what the
     page leaves out (see the store's options).
     A link in a reply opens in a new tab; an app that provides `flowOpenLink(url)` opens its own pages in place (answer true).
     With `queue` and `queued` the page keeps the messages that wait for a run on its own server (see the
     store's `queue`): a message sent during a run waits there or joins the run, as the mode passed to `send` and `sendNow` says. -->
<template>
	<App
		embedded
		:asked="asked"
		@title="emit('title', $event)"
		@actions="emit('actions', $event)"
	>
		<template #note><slot name="note" /></template>
		<template v-if="$slots.opening" #opening><slot name="opening" /></template>
		<template v-if="$slots.toolbar" #toolbar><slot name="toolbar" /></template>
		<template v-if="$slots.plus" #plus="scope"><slot name="plus" v-bind="scope" /></template>
		<template v-if="$slots.thread" #thread><slot name="thread" /></template>
	</App>
</template>

<script setup>
import { provide, shallowReactive, toRef, watch } from "vue";
import {
	START_LOCATION,
	createMemoryHistory,
	createRouter,
	routeLocationKey,
	routerKey,
	routerViewLocationKey,
} from "vue-router";

// the chat's own classes only: the island's window-wide rules would restyle the app's menus and
// dialogs
import "@flow/ui-core/chat.css";
import "./lists.css";
import App from "./App.vue";
import { routes } from "./router.js";

const props = defineProps({
	path: { type: String, default: "/" },
	// the chat the page asked for, when that is the route
	asked: { type: String, default: null },
	single: { type: Boolean, default: false },
	// the box takes the cursor when the chat opens and when its conversation changes; a page that asks something first says false
	autofocus: { type: Boolean, default: true },
	placeholder: { type: String, default: null },
	// see MessageList's `things`
	things: { type: Array, default: () => [] },
	thingView: { type: Object, default: null },
	// (source, ts) => the line over words the page wrote for the agent: what they are and when
	sourceLine: { type: Function, default: null },
	sourceOpens: { type: Function, default: null },
	reading: { type: Boolean, default: false },
	drawsThing: { type: Function, default: null },
	sourceHidden: { type: Function, default: null },
	queue: { type: Object, default: null },
	queued: { type: Array, default: () => [] },
	// the runs whose first message the page took back, by the daemon's run id
	takenBack: { type: Array, default: () => [] },
	// the runs of a page the chat opens by: the last ones first and the ones before when the reader nears the top; 0 holds it whole
	page: { type: Number, default: 0 },
	// a time zone name ("Asia/Kolkata"): the times in the thread are read in it, in 24 hours, not in the browser's
	timeZone: { type: String, default: null },
	// in a narrow frame the box is one round line; see the Composer's `round`
	roundBox: { type: Boolean, default: false },
	// (pictures, index) => the page shows them in a viewer of its own; see the store's options
	openPictures: { type: Function, default: null },
});
// source: the user opened the line of a message that came from the page's own work
const emit = defineEmits(["navigate", "title", "actions", "source"]);
provide("flowSingle", props.single);
provide("flowAutofocus", toRef(props, "autofocus"));
provide("flowThings", {
	list: toRef(props, "things"),
	view: props.thingView,
	placeholder: toRef(props, "placeholder"),
	queue: props.queue,
	queued: toRef(props, "queued"),
	takenBack: toRef(props, "takenBack"),
	openSource: (source) => emit("source", source),
	sourceLine: props.sourceLine,
	sourceOpens: props.sourceOpens,
	reading: props.reading,
	drawsThing: props.drawsThing,
	sourceHidden: props.sourceHidden,
	timeZone: props.timeZone,
	page: props.page,
	roundBox: toRef(props, "roundBox"),
	openPictures: props.openPictures,
});

const router = createRouter({ history: createMemoryHistory(), routes });
provideRouter(router);
router.replace(props.path);
router.afterEach((to, from, failure) => failure || emit("navigate", to.fullPath));
watch(
	() => props.path,
	(path) => path !== router.currentRoute.value.fullPath && router.replace(path)
);

// The routes are Flow's, not the app's. What `router.install` gives a whole app goes to this
// subtree only, so `useRouter` and `useRoute` inside the chat get its own router.
function provideRouter(router) {
	const route = {};
	for (const key in START_LOCATION)
		Object.defineProperty(route, key, {
			get: () => router.currentRoute.value[key],
			enumerable: true,
		});
	provide(routerKey, router);
	provide(routeLocationKey, shallowReactive(route));
	provide(routerViewLocationKey, router.currentRoute);
}
</script>
