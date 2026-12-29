// Event stream tests: when a caller has to read again, when the connection counts
// as lost, and when the app tries again.
import { get } from 'svelte/store';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { FakeEventSource } from './fake-event-source';

const { goto } = vi.hoisted(() => ({
	goto: vi.fn<(address: string, options?: object) => Promise<void>>()
}));
vi.mock('$app/navigation', () => ({ goto }));

type Answer = () => Response | Promise<Response>;

const loggedIn: Answer = () => new Response('{"ok":true}', { status: 200 });
const noLogin: Answer = () => new Response('{"error":"login"}', { status: 401 });
const noConnection: Answer = () => Promise.reject(new TypeError('Failed to fetch'));
const locked: Answer = () => new Response('{"error":"The store is locked."}', { status: 500 });

const QUESTION = 'GET /api/session';
const MINUTE = 60_000;

// The module keeps the shared stream, so each test gets a new one.
let events: typeof import('./events');
let ends: (() => void)[] = [];

/** Gives the answers in their order. The last one repeats. The result lists the requests. */
function serve(...answers: Answer[]): string[] {
	const requests: string[] = [];
	vi.stubGlobal('fetch', async (path: string, init?: RequestInit) => {
		requests.push(`${init?.method ?? 'GET'} ${path}`);
		return answers[Math.min(requests.length, answers.length) - 1]();
	});
	return requests;
}

/** Moves the clock, then lets the answers of the server arrive. */
async function pass(milliseconds: number) {
	await vi.advanceTimersByTimeAsync(milliseconds);
	for (let turn = 0; turn < 10; turn++) await vi.advanceTimersByTimeAsync(0);
}

function follow(onChange: () => void = () => {}) {
	const end = events.connect(onChange);
	ends.push(end);
	return end;
}

function latest(): FakeEventSource {
	const stream = FakeEventSource.instances.at(-1);
	if (!stream) throw new Error('There is no stream.');
	return stream;
}

async function followOpenStream() {
	const onChange = vi.fn<() => void>();
	const end = follow(onChange);
	await pass(0);
	latest().open();
	return { onChange, end };
}

function setVisibility(state: 'visible' | 'hidden') {
	Object.defineProperty(document, 'visibilityState', { configurable: true, value: state });
	Object.defineProperty(document, 'hidden', { configurable: true, value: state === 'hidden' });
	document.dispatchEvent(new Event('visibilitychange', { bubbles: true }));
}

const TRIGGERS: [string, () => void][] = [
	['reconnect', () => events.reconnect()],
	['visible document', () => setVisibility('visible')]
];

beforeEach(async () => {
	goto.mockReset();
	goto.mockImplementation(async (address) => history.replaceState(null, '', address));
	history.replaceState(null, '', '/');
	FakeEventSource.reset();
	vi.stubGlobal('EventSource', FakeEventSource);
	vi.resetModules();
	events = await import('./events');
	vi.useFakeTimers();
});

afterEach(() => {
	for (const end of ends) end();
	ends = [];
	vi.useRealTimers();
	vi.unstubAllGlobals();
	Reflect.deleteProperty(document, 'visibilityState');
	Reflect.deleteProperty(document, 'hidden');
	history.replaceState(null, '', '/');
});

it('reconnects_after_loss', async () => {
	const requests = serve(loggedIn);
	const { onChange } = await followOpenStream();
	const first = latest();

	first.fail();
	expect(first.readyState).toBe(FakeEventSource.CLOSED);
	await pass(999);
	expect(requests).toEqual([]);
	expect(FakeEventSource.instances).toHaveLength(1);

	await pass(1);
	expect(requests).toEqual([QUESTION]);
	expect(FakeEventSource.instances).toHaveLength(2);
	expect(latest().url).toBe('/api/events');

	latest().open();
	onChange.mockClear();
	latest().change('inbox');
	expect(onChange).toHaveBeenCalledTimes(1);
	await pass(MINUTE);
	expect(FakeEventSource.live()).toEqual([latest()]);
	expect(FakeEventSource.instances).toHaveLength(2);
});

it('reports_lost_connection', async () => {
	const answer = Promise.withResolvers<Response>();
	serve(() => answer.promise);
	const values: boolean[] = [];
	const stop = events.lost.subscribe((value) => values.push(value));
	follow();
	await pass(0);
	expect(values).toEqual([false]);
	latest().open();
	expect(values).toEqual([false]);

	latest().fail();
	expect(values).toEqual([false, true]);
	await pass(1000); // the question about the session is open
	expect(values).toEqual([false, true]);
	answer.resolve(new Response('{"ok":true}', { status: 200 }));
	await pass(0);
	expect(FakeEventSource.live()).toHaveLength(1);
	expect(values).toEqual([false, true]);

	latest().open();
	expect(values).toEqual([false, true, false]);
	stop();
});

it('reads_again_when_connection_is_back', async () => {
	serve(loggedIn);
	const callers = [vi.fn<() => void>(), vi.fn<() => void>()];
	const calls = () => callers.map((caller) => caller.mock.calls.length);
	for (const caller of callers) follow(caller);
	await pass(0);
	expect(calls()).toEqual([0, 0]);
	latest().open();
	expect(calls()).toEqual([1, 1]);

	latest().fail();
	await pass(1000);
	expect(FakeEventSource.live()).toHaveLength(1);
	expect(calls()).toEqual([1, 1]);

	latest().open();
	expect(calls()).toEqual([2, 2]);
});

it('callers_share_one_stream_until_the_last_one_leaves', async () => {
	const requests = serve(loggedIn);
	const second = vi.fn<() => void>();
	const endFirst = follow();
	const endSecond = follow(second);
	await pass(0);
	expect(FakeEventSource.instances.map(({ url }) => url)).toEqual(['/api/events']);
	latest().open();

	endFirst();
	endFirst(); // changes nothing: the other caller is still there
	expect(FakeEventSource.live()).toHaveLength(1);
	second.mockClear();
	latest().change('inbox');
	expect(second).toHaveBeenCalledTimes(1);

	endSecond();
	expect(FakeEventSource.live()).toEqual([]);

	await followOpenStream();
	endFirst();
	endSecond();
	expect(FakeEventSource.live()).toHaveLength(1);
	expect(FakeEventSource.instances).toHaveLength(2);
	expect(requests).toEqual([]);
});

it('same_function_twice_counts_as_two_callers', async () => {
	serve(loggedIn);
	const same = vi.fn<() => void>();
	const endFirst = follow(same);
	const endSecond = follow(same);
	await pass(0);
	latest().open();

	endFirst();
	expect(FakeEventSource.live()).toHaveLength(1);
	same.mockClear();
	latest().change('inbox');
	expect(same).toHaveBeenCalledTimes(1);

	endSecond();
	expect(FakeEventSource.live()).toEqual([]);
});

it('caller_that_left_gets_no_more_calls', async () => {
	serve(loggedIn);
	const { onChange, end } = await followOpenStream();
	const other = vi.fn<() => void>();
	follow(other);
	onChange.mockClear();

	end();
	latest().change('inbox');

	expect(onChange).not.toHaveBeenCalled();
	expect(other).toHaveBeenCalledTimes(1);
});

it('caller_that_joins_an_open_stream_gets_no_call_at_once', async () => {
	serve(loggedIn);
	const { onChange } = await followOpenStream();
	const joined = vi.fn<() => void>();
	follow(joined);
	await pass(MINUTE);
	expect(joined).not.toHaveBeenCalled();
	expect(onChange).toHaveBeenCalledTimes(1);

	latest().change('inbox');
	expect(joined).toHaveBeenCalledTimes(1);
	expect(onChange).toHaveBeenCalledTimes(2);
});

it.each([
	['change', '{"topics":["inbox"]}', 1],
	['change', '{"topics":["plans","inbox","agents"]}', 1],
	['change', '{"topics": ["inbox"]}', 1],
	['change', '{"topics": ["agents", "inbox"]}', 1],
	['change', '{"topics": ["agents", "plans"]}', 0],
	['change', '{"topics":[]}', 0],
	['change', '{"topics":["plans"]}', 0],
	['change', '{"topics":["inbox-old","my-inbox","in"]}', 0],
	['change', '{"topics":["inbox"', 0],
	['change', '', 0],
	['change', 'null', 0],
	['change', '{}', 0],
	['change', '{"topics":null}', 0],
	['message', '{"topics":["inbox"]}', 0],
	['changed', '{"topics":["inbox"]}', 0]
])('only_a_change_of_the_inbox_runs_the_callbacks: %s %s', async (name, data, count) => {
	serve(loggedIn);
	const { onChange } = await followOpenStream();
	onChange.mockClear();

	latest().send(name, data);
	expect(onChange).toHaveBeenCalledTimes(count);

	// The stream goes on after each event.
	latest().change('inbox');
	expect(onChange).toHaveBeenCalledTimes(count + 1);
	expect(get(events.lost)).toBe(false);
});

it('waits_grow_to_15_seconds_and_start_again_after_an_open', async () => {
	const requests = serve(loggedIn);
	await followOpenStream();

	let tries = 0;
	async function expectTryAfter(seconds: number) {
		latest().fail();
		await pass(seconds * 1000 - 1);
		expect(requests, `before ${seconds} s`).toHaveLength(tries);
		expect(FakeEventSource.live()).toEqual([]);
		await pass(1);
		tries += 1;
		expect(requests, `after ${seconds} s`).toHaveLength(tries);
		expect(FakeEventSource.instances).toHaveLength(tries + 1);
		expect(FakeEventSource.live()).toHaveLength(1);
	}

	for (const seconds of [1, 2, 4, 8, 15, 15]) await expectTryAfter(seconds);
	latest().open();
	for (const seconds of [1, 2]) await expectTryAfter(seconds);
});

it.each<[string, Answer]>([
	['status 500', locked],
	['no answer', noConnection],
	['status 403', () => new Response('{"error":"This host is not known."}', { status: 403 })],
	['status 429', () => new Response('{"error":"Wait a minute."}', { status: 429 })],
	['status 502 without JSON', () => new Response('<p>Bad gateway</p>', { status: 502 })],
	['status 503', () => new Response('{"error":"The store is locked."}', { status: 503 })],
	['status 200 without JSON', () => new Response('<p>Hello</p>', { status: 200 })]
])('failed_question_leads_to_the_next_wait: %s', async (_case, failure) => {
	const requests = serve(failure, failure, failure, loggedIn);
	const { onChange } = await followOpenStream();
	latest().fail();

	for (const [index, seconds] of [1, 2, 4].entries()) {
		await pass(seconds * 1000 - 1);
		expect(requests).toHaveLength(index);
		await pass(1);
		expect(requests).toHaveLength(index + 1);
		expect(FakeEventSource.instances).toHaveLength(1);
		expect(get(events.lost)).toBe(true);
	}
	await pass(7999);
	expect(requests).toHaveLength(3);
	await pass(1);
	expect(requests).toEqual([QUESTION, QUESTION, QUESTION, QUESTION]);
	expect(FakeEventSource.live()).toHaveLength(1);
	expect(get(events.lost)).toBe(true);
	expect(onChange).toHaveBeenCalledTimes(1);

	latest().open();
	expect(get(events.lost)).toBe(false);
	expect(onChange).toHaveBeenCalledTimes(2);
	expect(goto).not.toHaveBeenCalled();
});

it('login_that_ended_opens_the_login_page_and_stops_the_tries', async () => {
	const requests = serve(noLogin);
	history.replaceState(null, '', '/decision/a1');
	await followOpenStream();
	latest().fail();

	await pass(1000);
	expect(goto.mock.calls).toEqual([['/login?next=%2Fdecision%2Fa1', { replace: true }]]);

	await pass(MINUTE);
	expect(requests).toEqual([QUESTION]);
	expect(FakeEventSource.instances).toHaveLength(1);
	expect(goto).toHaveBeenCalledTimes(1);
});

it.each([
	['after the login page is open', false],
	['while the login page opens', true]
])('connect_works_again_after_a_new_login: the caller left %s', async (_case, leavesEarly) => {
	const requests = serve(noLogin, loggedIn);
	const { end } = await followOpenStream();
	goto.mockImplementation(async (address) => {
		history.replaceState(null, '', address);
		if (leavesEarly) end();
	});
	latest().fail();
	await pass(1000);
	expect(goto).toHaveBeenCalledTimes(1);
	end();
	await pass(MINUTE);
	expect(requests).toEqual([QUESTION]);
	expect(FakeEventSource.live()).toEqual([]);

	history.replaceState(null, '', '/');
	const { onChange } = await followOpenStream();
	expect(FakeEventSource.live()).toHaveLength(1);
	expect(onChange).toHaveBeenCalledTimes(1);
	expect(get(events.lost)).toBe(false);

	// A loss leads to a try again, too.
	latest().fail();
	await pass(1000);
	expect(requests).toEqual([QUESTION, QUESTION]);
	expect(FakeEventSource.live()).toHaveLength(1);
});

it('stream_that_the_server_refuses_counts_as_lost', async () => {
	const requests = serve(loggedIn);
	follow();
	await pass(0);

	// The first stream, then the one of the first try, with the next wait after each.
	for (const [index, seconds] of [1, 2].entries()) {
		latest().refuse();
		expect(get(events.lost)).toBe(true);
		await pass(seconds * 1000 - 1);
		expect(requests).toHaveLength(index);
		await pass(1);
		expect(requests).toHaveLength(index + 1);
		expect(FakeEventSource.live()).toHaveLength(1);
	}

	latest().open();
	expect(get(events.lost)).toBe(false);
});

it('stream_that_is_not_open_after_10_seconds_counts_as_lost', async () => {
	const requests = serve(loggedIn);
	follow();
	await pass(0);

	// The first stream, then the one of the first try, with the next wait after each.
	for (const [index, seconds] of [1, 2].entries()) {
		const stream = latest();
		await pass(9999);
		expect(stream.readyState).toBe(FakeEventSource.CONNECTING);
		expect(get(events.lost)).toBe(index > 0);
		await pass(1);
		expect(stream.readyState).toBe(FakeEventSource.CLOSED);
		expect(get(events.lost)).toBe(true);
		await pass(seconds * 1000 - 1);
		expect(requests).toHaveLength(index);
		await pass(1);
		expect(requests).toHaveLength(index + 1);
		expect(FakeEventSource.live()).toHaveLength(1);
	}

	await pass(9999);
	latest().open();
	await pass(MINUTE);
	expect(get(events.lost)).toBe(false);
	expect(FakeEventSource.live()).toEqual([latest()]);
	expect(requests).toHaveLength(2);
});

it('reconnect_shows_the_loss_and_tries_at_once', async () => {
	const requests = serve(locked, loggedIn);
	const { onChange } = await followOpenStream();
	const first = latest();

	events.reconnect();
	expect(get(events.lost)).toBe(true);
	expect(first.readyState).toBe(FakeEventSource.CLOSED);
	await pass(0);
	expect(requests).toEqual([QUESTION]);
	expect(FakeEventSource.live()).toEqual([]);

	// The question failed: the first wait follows.
	await pass(999);
	expect(requests).toHaveLength(1);
	await pass(1);
	expect(requests).toHaveLength(2);
	expect(get(events.lost)).toBe(true);
	expect(onChange).toHaveBeenCalledTimes(1);
	latest().open();
	expect(get(events.lost)).toBe(false);
	expect(onChange).toHaveBeenCalledTimes(2);
});

it('visible_document_starts_a_new_stream_at_once', async () => {
	const requests = serve(loggedIn);
	const { onChange } = await followOpenStream();
	const first = latest();

	setVisibility('hidden');
	await pass(MINUTE);
	expect(FakeEventSource.live()).toEqual([first]);
	expect(requests).toEqual([]);

	setVisibility('visible');
	expect(first.readyState).toBe(FakeEventSource.CLOSED);
	await pass(0);
	expect(requests).toEqual([QUESTION]);
	expect(FakeEventSource.live()).toHaveLength(1);
	expect(onChange).toHaveBeenCalledTimes(1);
	latest().open();
	expect(onChange).toHaveBeenCalledTimes(2);
	expect(get(events.lost)).toBe(false);
});

it('hidden_document_does_not_shorten_a_wait', async () => {
	const requests = serve(loggedIn);
	await followOpenStream();
	latest().fail();

	setVisibility('hidden');
	await pass(999);
	expect(requests).toEqual([]);
	await pass(1);
	expect(requests).toEqual([QUESTION]);
});

it.each(TRIGGERS)('without_a_caller_nothing_starts: %s', async (_name, trigger) => {
	const requests = serve(loggedIn);
	trigger();
	await pass(MINUTE);
	expect(FakeEventSource.instances).toEqual([]);

	const { end } = await followOpenStream();
	end();
	trigger();
	await pass(MINUTE);

	expect(FakeEventSource.instances).toHaveLength(1);
	expect(requests).toEqual([]);
	expect(get(events.lost)).toBe(false);
});

it.each(TRIGGERS)('try_during_a_wait_gives_one_stream: %s', async (_name, trigger) => {
	const requests = serve(loggedIn);
	await followOpenStream();
	latest().fail();
	await pass(500);

	trigger();
	await pass(0);
	expect(requests).toEqual([QUESTION]);
	expect(FakeEventSource.live()).toHaveLength(1);
	latest().open();

	await pass(MINUTE);
	expect(requests).toEqual([QUESTION]);
	expect(FakeEventSource.instances).toHaveLength(2);
	expect(FakeEventSource.live()).toHaveLength(1);
	expect(get(events.lost)).toBe(false);
});

it.each(
	TRIGGERS.flatMap(([name, trigger]) => [
		{ name, trigger, late: 'a good answer', answer: loggedIn },
		{ name, trigger, late: 'a failure', answer: locked }
	])
)('try_during_a_question_makes_it_void: $name, then $late', async ({ trigger, answer }) => {
	const questions = [Promise.withResolvers<Response>(), Promise.withResolvers<Response>()];
	const requests = serve(...questions.map(({ promise }) => () => promise));
	await followOpenStream();
	latest().fail();
	await pass(1000);
	expect(requests).toHaveLength(1);

	trigger();
	await pass(0);
	expect(requests).toHaveLength(2);
	questions[1].resolve(await loggedIn());
	await pass(0);
	latest().open();
	questions[0].resolve(await answer());
	await pass(MINUTE);

	expect(requests).toHaveLength(2);
	expect(FakeEventSource.instances).toHaveLength(2);
	expect(FakeEventSource.live()).toHaveLength(1);
	expect(get(events.lost)).toBe(false);
});

it.each(TRIGGERS)('void_question_opens_no_stream: %s', async (_name, trigger) => {
	const questions = [Promise.withResolvers<Response>(), Promise.withResolvers<Response>()];
	serve(...questions.map(({ promise }) => () => promise));
	await followOpenStream();
	latest().fail();
	await pass(1000);
	trigger();
	await pass(0);

	questions[0].resolve(await loggedIn());
	await pass(0);
	expect(FakeEventSource.live()).toEqual([]);

	questions[1].resolve(await loggedIn());
	await pass(0);
	expect(FakeEventSource.live()).toHaveLength(1);
	expect(FakeEventSource.instances).toHaveLength(2);
});

it.each(TRIGGERS)('new_stream_gets_its_own_10_seconds: %s', async (_name, trigger) => {
	serve(loggedIn);
	follow();
	await pass(6000);

	trigger();
	await pass(0);
	const stream = latest();
	expect(FakeEventSource.instances).toHaveLength(2);
	await pass(9999);
	expect(FakeEventSource.live()).toEqual([stream]);
	await pass(1);
	expect(FakeEventSource.live()).toEqual([]);
	expect(get(events.lost)).toBe(true);
});

it('end_during_a_wait_stops_the_tries', async () => {
	const requests = serve(loggedIn);
	const { end } = await followOpenStream();
	latest().fail();
	await pass(500);
	expect(get(events.lost)).toBe(true);

	end();
	expect(get(events.lost)).toBe(false);
	await pass(MINUTE);
	expect(requests).toEqual([]);
	expect(FakeEventSource.instances).toHaveLength(1);
	expect(get(events.lost)).toBe(false);
});

it('first_caller_after_an_end_starts_with_the_wait_of_1_second', async () => {
	const requests = serve(loggedIn);
	const { end } = await followOpenStream();
	for (const seconds of [1, 2, 4]) {
		latest().fail();
		await pass(seconds * 1000);
	}
	expect(requests).toHaveLength(3);
	end();

	follow();
	await pass(0);
	latest().fail(); // no open before it, so only the end can set the wait back
	await pass(999);
	expect(requests).toHaveLength(3);
	await pass(1);
	expect(requests).toHaveLength(4);
	expect(FakeEventSource.live()).toHaveLength(1);
});

it.each([
	['a good answer', loggedIn],
	['a failure', locked]
])('end_during_a_question_makes_the_try_void: %s', async (_case, answer) => {
	const question = Promise.withResolvers<Response>();
	const requests = serve(() => question.promise);
	const { end } = await followOpenStream();
	latest().fail();
	await pass(1000);
	expect(requests).toEqual([QUESTION]);

	end();
	expect(get(events.lost)).toBe(false);
	question.resolve(await answer());
	await pass(MINUTE);

	expect(requests).toEqual([QUESTION]);
	expect(FakeEventSource.instances).toHaveLength(1);
	expect(get(events.lost)).toBe(false);
});

it('end_before_the_stream_is_open_reports_no_loss', async () => {
	const requests = serve(loggedIn);
	const end = follow();
	await pass(5000);

	end();
	expect(FakeEventSource.live()).toEqual([]);
	await pass(MINUTE);
	expect(get(events.lost)).toBe(false);
	expect(requests).toEqual([]);
	expect(FakeEventSource.instances).toHaveLength(1);
});
