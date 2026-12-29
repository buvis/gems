// API client tests for the calls of the inbox and decision pages, and for the
// limit of each request.
import { afterEach, beforeEach, expect, it, onTestFinished, vi } from 'vitest';
import {
	ApiError,
	api,
	dismissDecision,
	readDecision,
	readInbox,
	replyToDecision,
	type Decision,
	type Inbox
} from './api';

const { goto } = vi.hoisted(() => ({
	goto: vi.fn<(address: string, options?: object) => Promise<void>>()
}));
vi.mock('$app/navigation', () => ({ goto }));

const SUCCESS = {
	success: true,
	output: null,
	error: null,
	info: [],
	warnings: [],
	metadata: { value: { id: 'a1', revision: 1 } }
};

const GARDEN = {
	id: 'garden-1',
	repository: 'example/garden',
	branch: 'feature/paths',
	name: 'garden'
};
const NO_PROJECT = { id: 'none', repository: null, branch: null, name: null };

const FULL_INBOX: Inbox = {
	count: 3,
	groups: [
		{
			project: GARDEN,
			items: [
				{
					id: 'decision:a1',
					kind: 'decision',
					title: 'Pick a colour',
					created: 1798454912104,
					project: 'garden-1',
					decision: { id: 'a1', revision: 1 }
				},
				{
					id: 'decision:b2',
					kind: 'decision',
					title: 'Pick a shape',
					created: 1798454913205,
					project: 'garden-1',
					decision: { id: 'b2', revision: 4 }
				}
			]
		},
		{
			project: NO_PROJECT,
			items: [
				{
					id: 'decision:c3',
					kind: 'decision',
					title: 'Pick a day',
					created: 1798454914306,
					project: 'none',
					decision: { id: 'c3', revision: 2 }
				}
			]
		}
	]
};

const PENDING: Decision = {
	id: 'a1',
	title: 'Pick a colour',
	messages: ['Red or blue?', 'Green is also possible.', 'Answer today.'],
	created: 1798454912104,
	revision: 3,
	state: 'pending',
	reply: null,
	project: GARDEN
};

function serve(makeResponse: () => Response | Promise<Response>) {
	const fetchMock = vi.fn<(path: string, init?: RequestInit) => Promise<Response>>(async () =>
		makeResponse()
	);
	vi.stubGlobal('fetch', fetchMock);
	return fetchMock;
}

function serveText(status: number, text: string | null) {
	return serve(() => new Response(text, { status }));
}

function serveJson(status: number, body: unknown) {
	return serveText(status, JSON.stringify(body));
}

function sent(fetchMock: ReturnType<typeof serve>) {
	expect(fetchMock).toHaveBeenCalledTimes(1);
	const [path, init] = fetchMock.mock.calls[0];
	return {
		path,
		method: init?.method,
		credentials: init?.credentials,
		cache: init?.cache,
		contentType: new Headers(init?.headers).get('content-type'),
		body: init?.body
	};
}

async function failure(call: Promise<unknown>) {
	const outcome = await call.then(
		(value) => ({ value }),
		(error: unknown) => error
	);
	expect(outcome).toBeInstanceOf(ApiError);
	const { message, status } = outcome as ApiError;
	return { message, status };
}

async function thrownBy(call: Promise<unknown>) {
	return call.then(
		() => undefined,
		(error: unknown) => error
	);
}

beforeEach(() => {
	goto.mockReset();
	goto.mockResolvedValue(undefined);
});

afterEach(() => {
	vi.unstubAllGlobals();
});

it.each([
	['with items', FULL_INBOX],
	['empty', { count: 0, groups: [] }]
])('inbox_is_the_data_of_the_server: %s', async (_name, inbox) => {
	const fetchMock = serveJson(200, inbox);

	expect(await readInbox()).toEqual(inbox);
	expect(sent(fetchMock)).toEqual({
		path: '/api/inbox',
		method: 'GET',
		credentials: 'same-origin',
		cache: undefined,
		contentType: null,
		body: undefined
	});
});

it.each<Decision>([
	PENDING,
	{ ...PENDING, id: 'b2', messages: ['Which day?'], state: 'answered', reply: 'Monday' },
	{ ...PENDING, id: 'c3', messages: [], revision: 1, state: 'dismissed', project: NO_PROJECT }
])('decision_is_the_data_of_the_server: $state', async (decision) => {
	const fetchMock = serveJson(200, decision);

	expect(await readDecision(decision.id)).toEqual(decision);
	expect(sent(fetchMock)).toEqual({
		path: `/api/decisions/${decision.id}`,
		method: 'GET',
		credentials: 'same-origin',
		cache: undefined,
		contentType: null,
		body: undefined
	});
});

it.each([
	['a/b', 'a%2Fb'],
	['a?b', 'a%3Fb'],
	['a b', 'a%20b'],
	['a%b', 'a%25b'],
	['a%2Fb', 'a%252Fb'],
	['a#b&c+d', 'a%23b%26c%2Bd']
])('decision_id_is_encoded_only_in_a_path: %j', async (id, encoded) => {
	const read = serveJson(200, { ...PENDING, id });
	expect((await readDecision(id)).id).toBe(id);
	expect(sent(read).path).toBe(`/api/decisions/${encoded}`);

	const reply = serveJson(200, SUCCESS);
	await replyToDecision(id, 2, 'Blue');
	expect(JSON.parse(String(sent(reply).body))).toEqual({ id, revision: 2, text: 'Blue' });

	const dismiss = serveJson(200, SUCCESS);
	await dismissDecision(id, 5);
	expect(JSON.parse(String(sent(dismiss).body))).toEqual({ id, revision: 5 });
});

// The server has the rule for the length of a reply, so the client sends each text.
it.each([
	['a1', 1, 'Blue'],
	['b2', 7, ' Two lines:\n"red" and blue \n'],
	['c3', 2, ''],
	['d4', 3, 'x'.repeat(100_000)],
	['e5', 4, 'Žlutá \u{1F44D}\tA\r\nB e\u0301']
])('reply_sends_the_text_without_a_change: %s', async (id, revision, text) => {
	const fetchMock = serveJson(200, SUCCESS);

	expect(await replyToDecision(id, revision, text)).toBeUndefined();
	const { body, ...request } = sent(fetchMock);
	expect(request).toEqual({
		path: '/api/actions/decision_reply',
		method: 'POST',
		credentials: 'same-origin',
		contentType: 'application/json'
	});
	expect(JSON.parse(String(body))).toEqual({ id, revision, text });
});

it.each([
	['a1', 1],
	['b2', 7]
])('dismiss_sends_the_id_and_the_revision: %s', async (id, revision) => {
	const fetchMock = serveJson(200, SUCCESS);

	expect(await dismissDecision(id, revision)).toBeUndefined();
	const { body, ...request } = sent(fetchMock);
	expect(request).toEqual({
		path: '/api/actions/decision_dismiss',
		method: 'POST',
		credentials: 'same-origin',
		contentType: 'application/json'
	});
	expect(JSON.parse(String(body))).toEqual({ id, revision });
});

const READS: [string, () => Promise<unknown>][] = [
	['readInbox', () => readInbox()],
	['readDecision', () => readDecision('a1')]
];
const CLOSING_CALLS: [string, () => Promise<unknown>][] = [
	['reply', () => replyToDecision('a1', 1, 'Blue')],
	['dismiss', () => dismissDecision('a1', 1)]
];
const UNREADABLE = 'The app cannot read the answer of the server.';
const FAILED_ANSWERS: [number, string, string][] = [
	[401, '{"error":"login"}', 'Log in to go on.'],
	[403, '{"error":"origin"}', 'origin'],
	[404, '{"error":"Unknown decision."}', 'Unknown decision.'],
	[500, '{"error":"The store is not readable."}', 'The store is not readable.'],
	[502, '<html>Bad gateway</html>', 'The server answered with status 502.'],
	[503, '', 'The server answered with status 503.'],
	[200, '<html>', UNREADABLE]
];

it.each(FAILED_ANSWERS)(
	'failed_read_gives_the_reason_of_the_server: %i %s',
	async (status, text, message) => {
		for (const [name, call] of READS) {
			const fetchMock = serveText(status, text);

			expect(await failure(call()), name).toEqual({ message, status });
			expect(fetchMock, name).toHaveBeenCalledTimes(1);
		}
	}
);

it.each([...FAILED_ANSWERS, [200, '{}', UNREADABLE] as const])(
	'closing_call_that_failed_is_an_error: %i %s',
	async (status, text, message) => {
		for (const [name, call] of CLOSING_CALLS) {
			const fetchMock = serveText(status, text);

			expect(await failure(call()), name).toEqual({ message, status });
			expect(fetchMock, name).toHaveBeenCalledTimes(1);
		}
	}
);

// The page removes the draft of a closed decision, so no other answer may pass for one.
it.each<[string, unknown]>([
	['null', null],
	['empty', {}],
	['other id', { ...PENDING, id: 'b2' }],
	['unknown state', { ...PENDING, state: 'open' }]
])('answer_that_is_not_the_decision_is_unreadable: %s', async (_name, body) => {
	serveJson(200, body);
	expect(await failure(readDecision('a1'))).toEqual({ message: UNREADABLE, status: 200 });
});

it.each<[string, unknown]>([
	['null', null],
	['no groups', { count: 0 }],
	['no count', { groups: [] }]
])('answer_that_is_no_inbox_is_unreadable: %s', async (_name, body) => {
	serveJson(200, body);
	expect(await failure(readInbox())).toEqual({ message: UNREADABLE, status: 200 });
});

// The server can have the first request, so a second one is not safe.
it.each([...READS, ...CLOSING_CALLS])(
	'call_without_a_connection_fails_and_is_sent_one_time: %s',
	async (_name, call) => {
		const noConnection = { message: 'No connection.', status: null };

		const refused = serve(() => Promise.reject(new TypeError('Failed to fetch')));
		expect(await failure(call())).toEqual(noConnection);
		expect(refused).toHaveBeenCalledTimes(1);

		const cut = serve(() => {
			const body = new ReadableStream<Uint8Array>({
				pull(controller) {
					controller.error(new TypeError('terminated'));
				}
			});
			return new Response(body, { status: 200 });
		});
		expect(await failure(call())).toEqual(noConnection);
		expect(cut).toHaveBeenCalledTimes(1);
	}
);

// The real AbortSignal.timeout does not follow the fake timers.
function useFakeLimit() {
	vi.useFakeTimers();
	const timeout = vi.spyOn(AbortSignal, 'timeout').mockImplementation((milliseconds) => {
		const controller = new AbortController();
		const reason = new DOMException('The operation timed out.', 'TimeoutError');
		setTimeout(() => controller.abort(reason), milliseconds);
		return controller.signal;
	});
	onTestFinished(() => {
		timeout.mockRestore();
		vi.useRealTimers();
	});
	return timeout;
}

// As in a browser: the end of the signal ends the call or the read of the body.
function whenCut(init: RequestInit | undefined, cut: (reason: unknown) => void) {
	const signal = init?.signal;
	signal?.addEventListener('abort', () => cut(signal.reason));
}

function watch(call: Promise<unknown>) {
	const watched = { open: true, error: undefined as unknown };
	void thrownBy(call).then((error) => {
		watched.open = false;
		watched.error = error;
	});
	return watched;
}

function expectNoConnection(watched: ReturnType<typeof watch>) {
	expect(watched.open).toBe(false);
	expect(watched.error).toBeInstanceOf(ApiError);
	expect(watched.error).toMatchObject({ message: 'No connection.', status: null });
}

it.each<[string, () => Promise<unknown>]>([
	['get', () => readInbox()],
	['post', () => api.post('/api/logout')],
	['action', () => replyToDecision('a1', 1, 'Blue')],
	['readDecision', () => readDecision('a1')],
	['dismiss', () => dismissDecision('a1', 1)],
	['login', () => api.post('/api/login', { password: 'x' })]
])('request_without_an_answer_ends_at_its_limit: %s', async (_name, call) => {
	const timeout = useFakeLimit();
	vi.stubGlobal(
		'fetch',
		(_path: string, init?: RequestInit) =>
			new Promise<Response>((_resolve, reject) => whenCut(init, reject))
	);

	const watched = watch(call());
	await vi.advanceTimersByTimeAsync(14_999);
	expect(watched.open).toBe(true);

	await vi.advanceTimersByTimeAsync(1);
	expectNoConnection(watched);
	expect(timeout.mock.calls).toEqual([[15_000]]);
});

it('body_without_an_end_ends_at_the_limit_of_its_request', async () => {
	useFakeLimit();
	vi.stubGlobal('fetch', async (_path: string, init?: RequestInit) => {
		await new Promise((resolve) => setTimeout(resolve, 10_000));
		const body = new ReadableStream<Uint8Array>({
			start(controller) {
				controller.enqueue(new TextEncoder().encode('{"count":'));
				whenCut(init, (reason) => controller.error(reason));
			}
		});
		return new Response(body, { status: 200 });
	});

	const watched = watch(readInbox());
	await vi.advanceTimersByTimeAsync(14_999);
	expect(watched.open).toBe(true);

	// The call and its body have one limit together, so the wait for the body is 5 seconds.
	await vi.advanceTimersByTimeAsync(1);
	expectNoConnection(watched);
});

it('answer_just_before_the_limit_is_an_answer', async () => {
	useFakeLimit();
	vi.stubGlobal(
		'fetch',
		(_path: string, init?: RequestInit) =>
			new Promise<Response>((resolve, reject) => {
				whenCut(init, reject);
				setTimeout(() => resolve(new Response(JSON.stringify(FULL_INBOX))), 14_999);
			})
	);

	const inbox = readInbox();
	await vi.advanceTimersByTimeAsync(20_000);

	expect(await inbox).toEqual(FULL_INBOX);
});
