// API client tests: what a caller gets for each kind of answer of the server,
// what is sent, and which page opens after the login.
import { readFileSync } from 'node:fs';
import { afterEach, beforeEach, expect, it, onTestFinished, vi } from 'vitest';
import {
	ApiError,
	ChangedError,
	api,
	dismissDecision,
	readDecision,
	readInbox,
	replyToDecision,
	wantedPage,
	type Decision,
	type Inbox
} from './api';

const { goto } = vi.hoisted(() => ({
	goto: vi.fn<(address: string, options?: object) => Promise<void>>()
}));
vi.mock('$app/navigation', () => ({ goto }));

const ANSWERED = {
	id: '3f2a8c1e-5b7d-4e90-a1c6-2d4f6b8e0a13',
	terminal: 'term-1',
	title: 'Pick a colour',
	messages: ['Red or blue?', 'Green is also possible.'],
	created: 1798454912104,
	revision: 2,
	state: 'answered',
	reply: 'Blue',
	project: '/path/to/project',
	answered: 1798454924089
};
const SUCCESS = {
	success: true,
	output: null,
	error: null,
	info: [],
	warnings: [],
	metadata: { value: ANSWERED }
};
const CHANGED = 'The request changed. Review the latest version before trying again.';
const FAILURE = {
	success: false,
	output: null,
	error: CHANGED,
	info: [],
	warnings: [],
	metadata: {}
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

function openPage(address: string) {
	history.replaceState(null, '', address);
}

beforeEach(() => {
	goto.mockReset();
	goto.mockResolvedValue(undefined);
	openPage('/decisions');
});

afterEach(() => {
	vi.unstubAllGlobals();
	openPage('/');
});

it.each([
	['/api/session', { user: 'one', open: 2 }],
	['/api/decisions?state=open', [{ id: 'a' }, { id: 'b' }]],
	['/api/decisions?state=none', []],
	['/api/with-error-field', { id: 'a', error: 'text' }],
	['/api/null', null],
	['/api/false', false],
	['/api/zero', 0]
])('get_gives_the_json_of_the_answer: %s', async (path, body) => {
	const fetchMock = serveJson(200, body);

	expect(await api.get(path)).toEqual(body);
	expect(sent(fetchMock)).toEqual({
		path,
		method: 'GET',
		credentials: 'same-origin',
		contentType: null,
		body: undefined
	});
	expect(goto).not.toHaveBeenCalled();
});

it.each([
	['/api/login', { password: 'a "quoted" word' }, { ok: true }],
	['/api/other', {}, { ok: false, items: [1, 2] }],
	['/api/with-error-field', { id: 'a' }, { id: 'a', error: 'text' }],
	['/api/false', false, null]
])('post_sends_the_body_as_json: %s', async (path, body, answer) => {
	const fetchMock = serveJson(201, answer);

	expect(await api.post(path, body)).toEqual(answer);
	expect(sent(fetchMock)).toEqual({
		path,
		method: 'POST',
		credentials: 'same-origin',
		contentType: 'application/json',
		body: JSON.stringify(body)
	});
});

it('post_without_a_body_sends_no_content_type', async () => {
	const fetchMock = serveJson(200, { ok: true });

	await api.post('/api/logout');

	expect(sent(fetchMock)).toEqual({
		path: '/api/logout',
		method: 'POST',
		credentials: 'same-origin',
		contentType: null,
		body: undefined
	});
});

it('status_204_gives_undefined', async () => {
	serveText(204, null);

	expect(await api.post('/api/logout')).toBeUndefined();
});

it.each([
	['decision_reply', { id: ANSWERED.id, revision: 1, text: 'Blue' }, SUCCESS.metadata],
	[
		'decision_dismiss',
		{ id: 'b', revision: 7 },
		{ value: { ...ANSWERED, id: 'b', state: 'dismissed' } }
	]
])('action_posts_the_arguments_and_gives_the_metadata: %s', async (name, args, metadata) => {
	const fetchMock = serveJson(200, { ...SUCCESS, metadata });

	expect(await api.action(name, args)).toEqual(metadata);
	expect(sent(fetchMock)).toEqual({
		path: `/api/actions/${name}`,
		method: 'POST',
		credentials: 'same-origin',
		contentType: 'application/json',
		body: JSON.stringify(args)
	});
});

it('action_name_is_escaped_in_the_path', async () => {
	const fetchMock = serveJson(200, SUCCESS);

	await api.action('../a b?c', {});

	expect(sent(fetchMock).path).toBe('/api/actions/..%2Fa%20b%3Fc');
});

it('failed_envelope_is_an_error_with_its_reason', async () => {
	const args = { id: ANSWERED.id, revision: 1, text: 'Blue' };

	serveJson(422, FAILURE);
	expect(await failure(api.action('decision_reply', args))).toEqual({
		message: CHANGED,
		status: 422
	});

	serveJson(200, { ...FAILURE, error: 'Another reason.' });
	expect(await failure(api.action('decision_reply', args))).toEqual({
		message: 'Another reason.',
		status: 200
	});
});

it.each([null, ''])('failed_action_without_a_reason_names_the_status: %j', async (error) => {
	serveJson(422, { ...FAILURE, error });

	expect(await failure(api.action('decision_reply', {}))).toEqual({
		message: 'The server answered with status 422.',
		status: 422
	});
});

it.each([null, ''])('failed_envelope_without_a_reason_is_an_error: %j', async (error) => {
	serveJson(200, { ...FAILURE, error });

	const { message, status } = await failure(api.action('decision_reply', {}));
	expect(status).toBe(200);
	expect(message).not.toBe('null');
});

it.each(['{}', '[]', 'null'])('action_answer_without_an_envelope_is_an_error: %s', async (text) => {
	serveText(200, text);

	expect((await failure(api.action('decision_reply', {}))).status).toBe(200);
});

it.each([
	[403, 'origin'],
	[404, 'Unknown action.']
])('error_text_of_the_answer_is_the_reason: %i', async (status, error) => {
	serveJson(status, { error });

	expect(await failure(api.action('unknown', {}))).toEqual({ message: error, status });
	expect(goto).not.toHaveBeenCalled();
});

it.each([
	[500, ''],
	[502, '<html>Bad gateway</html>'],
	[503, '{"error":""}'],
	[500, '{"error":42}'],
	[500, '{"error":null}'],
	[404, '{"detail":"Not Found"}'],
	[500, 'null'],
	[304, null]
])('answer_without_an_error_text_names_the_status: %i %s', async (status, text) => {
	serveText(status, text);

	expect(await failure(api.get('/api/session'))).toEqual({
		message: `The server answered with status ${status}.`,
		status
	});
});

it.each([
	[200, '<!doctype html><title>Waypoint</title>'],
	[201, '{"cut":'],
	[200, '']
])('success_that_is_not_json_is_an_error: %i %j', async (status, text) => {
	serveText(status, text);

	expect(await failure(api.get('/api/session'))).toEqual({
		message: 'The app cannot read the answer of the server.',
		status
	});
});

it('network_failure_says_no_connection', async () => {
	const noConnection = { message: 'No connection.', status: null };
	serve(() => Promise.reject(new TypeError('Failed to fetch')));

	expect(await failure(api.get('/api/session'))).toEqual(noConnection);
	expect(await failure(api.post('/api/login', { password: 'x' }))).toEqual(noConnection);
	expect(await failure(api.action('decision_dismiss', { id: 'a', revision: 1 }))).toEqual(
		noConnection
	);
	expect(goto).not.toHaveBeenCalled();
});

it.each([200, 502])('body_that_stops_before_its_end_says_no_connection: %i', async (status) => {
	serve(() => {
		let started = false;
		const body = new ReadableStream<Uint8Array>({
			pull(controller) {
				if (started) {
					controller.error(new TypeError('terminated'));
					return;
				}
				started = true;
				controller.enqueue(new TextEncoder().encode('{"error":'));
			}
		});
		return new Response(body, { status });
	});

	expect(await failure(api.get('/api/session'))).toEqual({
		message: 'No connection.',
		status: null
	});
});

it('unauthorized_leads_to_login', async () => {
	serveJson(401, { error: 'login' });
	const loginNeeded = { message: 'Log in to go on.', status: 401 };

	openPage('/decisions/3f2a?state=open&tag=a#reply');
	expect(await failure(api.get('/api/session'))).toEqual(loginNeeded);
	expect(goto.mock.calls).toEqual([
		['/login?next=%2Fdecisions%2F3f2a%3Fstate%3Dopen%26tag%3Da%23reply', { replace: true }]
	]);

	goto.mockClear();
	openPage('/');
	expect(await failure(api.action('decision_dismiss', { id: 'a', revision: 1 }))).toEqual(
		loginNeeded
	);
	expect(goto.mock.calls).toEqual([['/login?next=%2F', { replace: true }]]);
});

it.each(['', '<html>', '{"detail":"Not authenticated"}', 'null'])(
	'unauthorized_without_an_error_text_leads_to_login: %j',
	async (text) => {
		serveText(401, text);

		expect(await failure(api.get('/api/session'))).toEqual({
			message: 'Log in to go on.',
			status: 401
		});
		expect(goto.mock.calls).toEqual([['/login?next=%2Fdecisions', { replace: true }]]);
	}
);

it.each([
	['/login?next=%2Fdecisions', []],
	['/other', [['/login?next=%2Fother', { replace: true }]]]
])('unauthorized_follows_the_page_open_at_the_answer: %s', async (page, redirects) => {
	let answer: (response: Response) => void = () => {};
	const fetchMock = serve(
		() =>
			new Promise<Response>((resolve) => {
				answer = resolve;
			})
	);
	const call = failure(api.get('/api/session'));
	await vi.waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(1));

	openPage(page);
	answer(new Response('{"error":"login"}', { status: 401 }));

	expect(await call).toEqual({ message: 'Log in to go on.', status: 401 });
	expect(goto.mock.calls).toEqual(redirects);
});

it('unauthorized_fails_only_after_the_login_page_is_open', async () => {
	serveJson(401, { error: 'login' });
	let finishOpening = () => {};
	goto.mockImplementation(
		() =>
			new Promise<void>((resolve) => {
				finishOpening = resolve;
			})
	);
	let settled = false;
	const call = failure(api.get('/api/session')).finally(() => {
		settled = true;
	});

	await vi.waitFor(() => expect(goto).toHaveBeenCalledTimes(1));
	await new Promise((resolve) => setTimeout(resolve, 0));
	expect(settled).toBe(false);

	finishOpening();
	expect(await call).toEqual({ message: 'Log in to go on.', status: 401 });
});

it('login_route_401_does_not_redirect', async () => {
	serveJson(401, { error: 'The password is wrong.' });

	for (const page of ['/login?next=%2Fdecisions', '/decisions']) {
		openPage(page);
		expect(await failure(api.post('/api/login', { password: 'x' }))).toEqual({
			message: 'The password is wrong.',
			status: 401
		});
		expect(goto).not.toHaveBeenCalled();
	}

	// A path that only starts with the login route is an ordinary path.
	await failure(api.get('/api/login-state'));
	expect(goto).toHaveBeenCalledTimes(1);
});

it('unauthorized_on_the_open_login_page_does_not_redirect', async () => {
	serveJson(401, { error: 'login' });

	openPage('/login?next=%2Fdecisions');
	expect(await failure(api.get('/api/session'))).toEqual({
		message: 'Log in to go on.',
		status: 401
	});
	expect(goto).not.toHaveBeenCalled();

	// A page that only starts with the login path is an ordinary page.
	openPage('/login-help');
	await failure(api.get('/api/session'));
	expect(goto.mock.calls).toEqual([['/login?next=%2Flogin-help', { replace: true }]]);
});

// Not the origin of the test page: the rule is about the given address.
const LOGIN_PAGE = 'https://waypoint.test:8443/login';

function loginPageWith(next: string) {
	return new URL(`${LOGIN_PAGE}?next=${encodeURIComponent(next)}`);
}

it.each([
	['/', '/'],
	['/decisions/3f2a?state=open&q=a%20b#reply', '/decisions/3f2a?state=open&q=a%20b#reply'],
	['/decisions/', '/decisions/'],
	['/x/../y', '/y'],
	['/x//host', '/x//host'],
	['/open?to=https://host', '/open?to=https://host'],
	['/login-help', '/login-help'],
	['/decisions/login', '/decisions/login']
])('page_of_this_site_opens_after_the_login: %s', (next, page) => {
	expect(wantedPage(loginPageWith(next))).toBe(page);
});

it.each([
	'//host',
	'//host/decisions',
	'/\\host',
	'/\t/host',
	'https://host',
	'https://waypoint.test:8443/decisions',
	'javascript:alert(1)',
	'/.//host',
	'/x/..//host',
	'/%2e//host',
	'//',
	'decisions',
	''
])('unsafe_next_opens_the_first_page: %j', (next) => {
	expect(wantedPage(loginPageWith(next))).toBe('/');
});

it.each(['/login', '/login/', '/login//', '/login?next=/x', '/login#x', '/x/../login'])(
	'login_page_as_next_opens_the_first_page: %s',
	(next) => {
		expect(wantedPage(loginPageWith(next))).toBe('/');
	}
);

it('missing_next_opens_the_first_page', () => {
	expect(wantedPage(new URL(LOGIN_PAGE))).toBe('/');
	expect(wantedPage(new URL(`${LOGIN_PAGE}?other=/decisions`))).toBe('/');
});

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

async function thrownBy(call: Promise<unknown>) {
	return call.then(
		() => undefined,
		(error: unknown) => error
	);
}

it.each([
	['with items', FULL_INBOX],
	['empty', { count: 0, groups: [] }]
])('inbox_is_the_data_of_the_server: %s', async (_name, inbox) => {
	const fetchMock = serveJson(200, inbox);

	expect(await readInbox()).toEqual(inbox);
	expect(sent(fetchMock)).toMatchObject({ path: '/api/inbox', method: 'GET', body: undefined });
});

it.each<Decision>([
	PENDING,
	{ ...PENDING, id: 'b2', messages: ['Which day?'], state: 'answered', reply: 'Monday' },
	{ ...PENDING, id: 'c3', messages: [], revision: 1, state: 'dismissed', project: NO_PROJECT }
])('decision_is_the_data_of_the_server: $state', async (decision) => {
	const fetchMock = serveJson(200, decision);

	expect(await readDecision(decision.id)).toEqual(decision);
	expect(sent(fetchMock)).toMatchObject({
		path: `/api/decisions/${decision.id}`,
		method: 'GET',
		body: undefined
	});
});

it.each([
	['a/b', 'a%2Fb'],
	['a?b', 'a%3Fb'],
	['a b', 'a%20b'],
	['a%b', 'a%25b'],
	['a%2Fb', 'a%252Fb']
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
	['d4', 3, 'x'.repeat(100_000)]
])('reply_sends_the_text_without_a_change: %s', async (id, revision, text) => {
	const fetchMock = serveJson(200, SUCCESS);

	expect(await replyToDecision(id, revision, text)).toBeUndefined();
	const { path, method, body } = sent(fetchMock);
	expect({ path, method }).toEqual({ path: '/api/actions/decision_reply', method: 'POST' });
	expect(JSON.parse(String(body))).toEqual({ id, revision, text });
});

it.each([
	['a1', 1],
	['b2', 7]
])('dismiss_sends_the_id_and_the_revision: %s', async (id, revision) => {
	const fetchMock = serveJson(200, SUCCESS);

	expect(await dismissDecision(id, revision)).toBeUndefined();
	const { path, method, body } = sent(fetchMock);
	expect({ path, method }).toEqual({ path: '/api/actions/decision_dismiss', method: 'POST' });
	expect(JSON.parse(String(body))).toEqual({ id, revision });
});

it.each([
	['readInbox', () => readInbox(), 500, 'The store is not readable.'],
	['readDecision', () => readDecision('a1'), 404, 'Unknown decision.']
])('failed_read_gives_the_reason_of_the_server: %s', async (_name, read, status, error) => {
	serveJson(status, { error });

	expect(await failure(read())).toEqual({ message: error, status });
});

const CLOSING_CALLS: [string, () => Promise<void>][] = [
	['reply', () => replyToDecision('a1', 1, 'Blue')],
	['dismiss', () => dismissDecision('a1', 1)]
];

it('changed_request_is_its_own_error', async () => {
	for (const [name, call] of CLOSING_CALLS) {
		serveJson(422, FAILURE);

		const error = await thrownBy(call());
		expect(error, name).toBeInstanceOf(ChangedError);
		expect(error, name).toBeInstanceOf(ApiError);
		expect(error, name).toMatchObject({ message: CHANGED, status: 422 });
	}
});

it.each([
	[422, 'The reply is empty.'],
	[422, 'The request changed.'],
	[422, `${CHANGED} Then send it.`],
	[422, `Stop. ${CHANGED}`],
	[409, CHANGED],
	[500, CHANGED],
	[200, CHANGED]
])('another_failure_is_not_a_changed_request: %i %s', async (status, reason) => {
	for (const [name, call] of CLOSING_CALLS) {
		serveJson(status, { ...FAILURE, error: reason });

		const error = await thrownBy(call());
		expect(error, name).toBeInstanceOf(ApiError);
		expect(error, name).not.toBeInstanceOf(ChangedError);
		expect(error, name).toMatchObject({ message: reason, status });
	}
});

it('changed_sentence_is_the_sentence_of_the_server', async () => {
	// The tests run in the frontend folder.
	const source = readFileSync('../../../domain/decisions.py', 'utf8');
	const sentence = /^CHANGED = "([^"]+)"$/m.exec(source)?.[1];
	expect(sentence).toBe(CHANGED);

	serveJson(422, { ...FAILURE, error: sentence });
	expect(await thrownBy(dismissDecision('a1', 1))).toBeInstanceOf(ChangedError);
});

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
	['action', () => replyToDecision('a1', 1, 'Blue')]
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
