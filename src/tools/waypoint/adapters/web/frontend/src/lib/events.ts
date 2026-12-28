import { readonly, writable, type Readable } from 'svelte/store';
import { api, ApiError } from './api';

/** Seconds before each try. The last one repeats. */
const WAITS = [1, 2, 4, 8, 15];
/** A host that drops the packets gives no `open` and no `error` for a long time. */
const OPEN_LIMIT = 10_000;

const isLost = writable(false);
const callers = new Set<{ onChange: () => void }>();

/** Names the present try. A callback or an answer with an older number is void. */
let present = 0;
let stream: EventSource | undefined;
/** The wait before the next try, or the limit for the open of the stream. */
let timer: ReturnType<typeof setTimeout> | undefined;
let losses = 0;

/** True from the loss of the event stream until it is open again. */
export const lost: Readable<boolean> = readonly(isLost);

/**
 * Follow the inbox. onChange runs after each change of the inbox and each time the stream opens.
 * The result ends this. All callers share one stream: the first opens it, the last closes it.
 */
export function connect(onChange: () => void): () => void {
	const caller = { onChange };
	callers.add(caller);
	if (callers.size === 1) {
		document.addEventListener('visibilitychange', onVisibilityChange);
		openStream();
	}
	return () => {
		if (!callers.delete(caller) || callers.size > 0) return;
		document.removeEventListener('visibilitychange', onVisibilityChange);
		halt();
		losses = 0;
		isLost.set(false);
	};
}

/** An action got no answer: do not trust the open stream any more. Does nothing without a caller. */
export function reconnect(): void {
	if (callers.size === 0) return;
	isLost.set(true);
	tryAgain();
}

// iOS stops a page in the background: a wait or a dead connection can be left over.
function onVisibilityChange(): void {
	if (document.visibilityState === 'visible') tryAgain();
}

/** Stops the timer and the stream, makes the present try void, and names the next one. */
function halt(): number {
	clearTimeout(timer);
	stream?.close();
	stream = undefined;
	present += 1;
	return present;
}

function openStream(): void {
	const mine = halt();
	stream = new EventSource('/api/events');
	timer = setTimeout(lose, OPEN_LIMIT);
	stream.addEventListener('open', () => {
		if (mine !== present) return;
		clearTimeout(timer);
		losses = 0;
		isLost.set(false);
		runCallbacks();
	});
	stream.addEventListener('change', (event) => {
		if (mine === present && hasInbox(event.data)) runCallbacks();
	});
	// The retry of the EventSource itself has no growing wait.
	stream.addEventListener('error', () => {
		if (mine === present) lose();
	});
}

function lose(): void {
	halt();
	isLost.set(true);
	timer = setTimeout(tryAgain, WAITS[Math.min(losses, WAITS.length - 1)] * 1000);
	losses += 1;
}

// An EventSource does not tell its status, so the question finds a login that ended.
async function tryAgain(): Promise<void> {
	const mine = halt();
	try {
		await api.get('/api/session');
	} catch (reason) {
		if (mine !== present) return;
		// After a 401 the API client has opened the login page: no more tries.
		if (!(reason instanceof ApiError && reason.status === 401)) lose();
		return;
	}
	if (mine === present) openStream();
}

function runCallbacks(): void {
	for (const { onChange } of callers) onChange();
}

function hasInbox(data: string): boolean {
	try {
		const topics: unknown = JSON.parse(data)?.topics;
		return Array.isArray(topics) && topics.includes('inbox');
	} catch {
		return false;
	}
}
