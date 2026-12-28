// Session check tests: when the layout asks the server, and what it shows until
// the answer, after it, and without it.
import { fireEvent, render, screen, waitFor, within } from '@testing-library/svelte';
import { createRawSnippet } from 'svelte';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { FakeEventSource } from '#lib/fake-event-source';
import Layout from './+layout.svelte';

const { goto } = vi.hoisted(() => ({
	goto: vi.fn<(address: string, options?: object) => Promise<void>>()
}));
vi.mock('$app/navigation', () => ({ goto }));

const page = $state({ url: new URL(location.href) });
vi.mock('$app/state', () => ({
	get page() {
		return page;
	}
}));

type Answer = () => Response | Promise<Response>;

const loggedIn: Answer = () => new Response('{"ok":true}', { status: 200 });
const noLogin: Answer = () => new Response('{"error":"login"}', { status: 401 });
const noConnection: Answer = () => Promise.reject(new TypeError('Failed to fetch'));
const locked: Answer = () => new Response('{"error":"The store is locked."}', { status: 503 });

/** Gives the answers in their order. The last one repeats. */
function serve(...answers: Answer[]) {
	let next = 0;
	const fetchMock = vi.fn<(path: string, init?: RequestInit) => Promise<Response>>(async () =>
		answers[Math.min(next++, answers.length - 1)]()
	);
	vi.stubGlobal('fetch', fetchMock);
	return fetchMock;
}

function openPage(address: string) {
	history.replaceState(null, '', address);
	page.url = new URL(location.href);
}

function renderLayout() {
	const children = createRawSnippet(() => ({ render: () => '<p>Text of the page</p>' }));
	render(Layout, { props: { children } });
}

function wait(milliseconds = 30) {
	return new Promise((resolve) => setTimeout(resolve, milliseconds));
}

function shown() {
	return {
		page: screen.queryByText('Text of the page') !== null,
		loading: screen.queryByRole('status')?.textContent?.trim() === 'Loading...',
		error: screen.queryByRole('alert')?.textContent?.trim() ?? null
	};
}

const PAGE = { page: true, loading: false, error: null };
const LOADING = { page: false, loading: true, error: null };

beforeEach(() => {
	goto.mockReset();
	goto.mockImplementation(async (address) => openPage(address));
	openPage('/');
	FakeEventSource.reset();
	vi.stubGlobal('EventSource', FakeEventSource);
	document.documentElement.style.removeProperty('--keyboard');
});

afterEach(() => {
	vi.unstubAllGlobals();
});

it('page_is_hidden_until_the_check_succeeds', async () => {
	const answer = Promise.withResolvers<Response>();
	const fetchMock = serve(() => answer.promise);
	renderLayout();
	expect(shown()).toEqual(LOADING);
	await wait();
	expect(shown()).toEqual(LOADING);

	answer.resolve(new Response('{"ok":true}', { status: 200 }));

	await waitFor(() => expect(shown()).toEqual(PAGE));
	within(screen.getByRole('main')).getByText('Text of the page');
	expect(fetchMock).toHaveBeenCalledTimes(1);
	const [path, init] = fetchMock.mock.calls[0];
	expect(path).toBe('/api/session');
	expect(init?.method ?? 'GET').toBe('GET');
});

it('login_page_is_shown_without_a_check', async () => {
	const fetchMock = serve(loggedIn);
	openPage('/login?next=%2Fdecisions');
	renderLayout();

	expect(shown()).toEqual(PAGE);
	within(screen.getByRole('main')).getByText('Text of the page');
	await wait();
	expect(fetchMock).not.toHaveBeenCalled();
});

it.each(['/login-help', '/decisions/login'])(
	'page_with_an_address_like_the_login_page_is_checked: %s',
	async (address) => {
		const fetchMock = serve(loggedIn);
		openPage(address);
		renderLayout();

		expect(shown()).toEqual(LOADING);
		await waitFor(() => expect(shown()).toEqual(PAGE));
		expect(fetchMock).toHaveBeenCalledTimes(1);
	}
);

it('page_is_checked_after_the_login', async () => {
	const answer = Promise.withResolvers<Response>();
	const fetchMock = serve(() => answer.promise);
	openPage('/login');
	renderLayout();
	await wait();

	openPage('/');

	await waitFor(() => expect(shown()).toEqual(LOADING));
	answer.resolve(new Response('{"ok":true}', { status: 200 }));
	await waitFor(() => expect(shown()).toEqual(PAGE));
	expect(fetchMock).toHaveBeenCalledTimes(1);
});

it('missing_login_opens_the_login_page_and_the_next_page_is_checked', async () => {
	const fetchMock = serve(noLogin, loggedIn);
	openPage('/decisions?state=open');
	renderLayout();

	await waitFor(() => expect(shown()).toEqual(PAGE));
	expect(location.pathname).toBe('/login');
	expect(new URL(location.href).searchParams.get('next')).toBe('/decisions?state=open');
	await wait();
	expect(shown()).toEqual(PAGE);
	expect(fetchMock).toHaveBeenCalledTimes(1);

	openPage('/decisions?state=open');
	await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(2));
	await waitFor(() => expect(shown()).toEqual(PAGE));
});

it('missing_login_shows_no_page_and_no_error', async () => {
	const fetchMock = serve(noLogin);
	goto.mockImplementation(async () => {});
	renderLayout();

	await waitFor(() => expect(goto).toHaveBeenCalled());
	await wait();
	expect(shown()).toEqual(LOADING);
	expect(fetchMock).toHaveBeenCalledTimes(1);
});

it.each([
	['no_connection', noConnection, 'No connection.'],
	['a_server_error', locked, 'The store is locked.'],
	[
		'a_bad_request',
		() => new Response('{"error":"The request has no origin."}', { status: 400 }),
		'The request has no origin.'
	],
	[
		'a_refusal',
		() => new Response('{"error":"This host is not known."}', { status: 403 }),
		'This host is not known.'
	],
	[
		'an_answer_that_is_not_json',
		() => new Response('<!doctype html><p>Hello</p>', { status: 200 }),
		'The app cannot read the answer of the server.'
	]
])('%s_shows_its_text_and_try_again_opens_the_page', async (_case, answer, error) => {
	const fetchMock = serve(answer, loggedIn);
	renderLayout();
	await waitFor(() => expect(shown()).toEqual({ page: false, loading: false, error }));
	expect(goto).not.toHaveBeenCalled();

	await fireEvent.click(screen.getByRole('button', { name: 'Try again' }));

	await waitFor(() => expect(shown()).toEqual(PAGE));
	expect(screen.queryByRole('button')).toBeNull();
	expect(fetchMock.mock.calls.map(([path]) => path)).toEqual(['/api/session', '/api/session']);
});

it('try_again_without_a_login_shows_the_login_page_without_the_old_error', async () => {
	const fetchMock = serve(noConnection, noLogin);
	openPage('/decisions');
	renderLayout();
	await waitFor(() => expect(shown().error).toBe('No connection.'));

	await fireEvent.click(screen.getByRole('button', { name: 'Try again' }));

	await waitFor(() => expect(location.pathname).toBe('/login'));
	await waitFor(() => expect(shown()).toEqual(PAGE));
	await wait();
	expect(shown()).toEqual(PAGE);
	expect(screen.queryByRole('button')).toBeNull();
	expect(fetchMock).toHaveBeenCalledTimes(2);
});

it('login_page_after_a_failed_check_clears_the_error', async () => {
	const second = Promise.withResolvers<Response>();
	const fetchMock = serve(noConnection, () => second.promise);
	renderLayout();
	await waitFor(() => expect(shown().error).toBe('No connection.'));

	openPage('/login');
	await waitFor(() => expect(shown()).toEqual(PAGE));
	await wait();
	expect(fetchMock).toHaveBeenCalledTimes(1);

	openPage('/');
	await waitFor(() => expect(shown()).toEqual(LOADING));
	second.resolve(new Response('{"ok":true}', { status: 200 }));
	await waitFor(() => expect(shown()).toEqual(PAGE));
});

it('failed_check_sends_no_second_request_by_itself', async () => {
	const fetchMock = serve(noConnection);
	renderLayout();
	await waitFor(() => expect(shown().error).toBe('No connection.'));

	await wait(100);

	expect(fetchMock).toHaveBeenCalledTimes(1);
	expect(shown().error).toBe('No connection.');
});

it('try_again_stays_and_is_busy_until_the_answer', async () => {
	const retry = Promise.withResolvers<Response>();
	const fetchMock = serve(noConnection, () => retry.promise, loggedIn);
	renderLayout();
	const button = await screen.findByRole<HTMLButtonElement>('button', { name: 'Try again' });

	button.click();
	button.click();
	await waitFor(() => expect(button.textContent?.trim()).toBe('Working...'));
	await wait();

	expect(button.isConnected).toBe(true);
	expect(button.disabled).toBe(true);
	expect(button.getAttribute('aria-busy')).toBe('true');
	expect(shown()).toEqual({ page: false, loading: false, error: 'No connection.' });
	expect(fetchMock).toHaveBeenCalledTimes(2);

	retry.resolve(new Response('{"error":"The store is locked."}', { status: 503 }));
	await waitFor(() => expect(shown().error).toBe('The store is locked.'));
	const again = await screen.findByRole('button', { name: 'Try again' });
	await wait();
	expect(fetchMock).toHaveBeenCalledTimes(2);
	await fireEvent.click(again);
	await waitFor(() => expect(shown()).toEqual(PAGE));
});

it('another_page_is_checked_after_a_failed_check', async () => {
	const second = Promise.withResolvers<Response>();
	const fetchMock = serve(noConnection, () => second.promise);
	renderLayout();
	await waitFor(() => expect(shown().error).toBe('No connection.'));

	openPage('/decisions');

	await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(2));
	await wait();
	// The old error may stay until the answer, but the page may not show.
	expect(shown().page).toBe(false);
	second.resolve(new Response('{"ok":true}', { status: 200 }));
	await waitFor(() => expect(shown()).toEqual(PAGE));
	expect(fetchMock).toHaveBeenCalledTimes(2);
});

it('move_between_pages_makes_no_new_check', async () => {
	const fetchMock = serve(loggedIn);
	renderLayout();
	await waitFor(() => expect(shown()).toEqual(PAGE));

	for (const address of ['/decisions', '/decisions/2', '/']) {
		openPage(address);
		await wait();
		expect(shown()).toEqual(PAGE);
	}
	expect(fetchMock).toHaveBeenCalledTimes(1);
});

it('move_during_a_check_starts_no_second_check', async () => {
	const answer = Promise.withResolvers<Response>();
	const fetchMock = serve(() => answer.promise);
	renderLayout();
	await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(1));

	openPage('/decisions');
	await wait();
	expect(shown()).toEqual(LOADING);
	answer.resolve(new Response('{"ok":true}', { status: 200 }));

	await waitFor(() => expect(shown()).toEqual(PAGE));
	await wait();
	expect(fetchMock).toHaveBeenCalledTimes(1);
});

it('login_that_ends_in_the_open_app_is_checked_again_after_the_next_login', async () => {
	const second = Promise.withResolvers<Response>();
	const fetchMock = serve(loggedIn, () => second.promise);
	renderLayout();
	await waitFor(() => expect(shown()).toEqual(PAGE));

	openPage('/login?next=%2F');
	await wait();
	expect(shown()).toEqual(PAGE);
	expect(fetchMock).toHaveBeenCalledTimes(1);

	openPage('/');
	await waitFor(() => expect(shown()).toEqual(LOADING));
	expect(fetchMock).toHaveBeenCalledTimes(2);
	second.resolve(new Response('{"ok":true}', { status: 200 }));
	await waitFor(() => expect(shown()).toEqual(PAGE));
});

const NOTE = 'No connection. Trying again.';

/** Renders the layout with a login and opens its stream. */
async function renderWithOpenStream() {
	renderLayout();
	await waitFor(() => expect(FakeEventSource.live()).toHaveLength(1));
	const [stream] = FakeEventSource.live();
	stream.open();
	return stream;
}

it('one_stream_stays_open_while_the_person_moves_between_pages', async () => {
	const answer = Promise.withResolvers<Response>();
	serve(() => answer.promise);
	renderLayout();
	await wait();
	expect(FakeEventSource.instances).toEqual([]);

	answer.resolve(new Response('{"ok":true}', { status: 200 }));
	await waitFor(() => expect(FakeEventSource.instances).toHaveLength(1));
	const [stream] = FakeEventSource.instances;
	expect(stream.url).toBe('/api/events');
	stream.open();

	for (const address of ['/decision/a1', '/login-help', '/']) {
		openPage(address);
		await wait();
		expect(FakeEventSource.instances).toHaveLength(1);
		expect(stream.readyState).toBe(FakeEventSource.OPEN);
	}
});

it('login_page_has_no_stream', async () => {
	serve(loggedIn);
	openPage('/login');
	renderLayout();
	await wait();
	expect(FakeEventSource.instances).toEqual([]);

	openPage('/');
	await waitFor(() => expect(FakeEventSource.live()).toHaveLength(1));
	openPage('/login?next=%2F');
	await waitFor(() => expect(FakeEventSource.live()).toEqual([]));
	await wait();
	expect(FakeEventSource.instances).toHaveLength(1);

	openPage('/decision/a1');
	await waitFor(() => expect(FakeEventSource.live()).toHaveLength(1));
	expect(FakeEventSource.instances).toHaveLength(2);
});

it('failed_check_has_no_stream_and_no_note', async () => {
	serve(noConnection, loggedIn);
	renderLayout();
	await waitFor(() => expect(shown().error).toBe('No connection.'));
	await wait();
	expect(FakeEventSource.instances).toEqual([]);
	expect(screen.queryByText(NOTE)).toBeNull();

	await fireEvent.click(screen.getByRole('button', { name: 'Try again' }));
	await waitFor(() => expect(FakeEventSource.live()).toHaveLength(1));
});

it.each([
	'/',
	'/decision/a1'
])('note_is_shown_from_the_loss_until_the_stream_is_back: %s', async (address) => {
	serve(loggedIn);
	openPage(address);
	const stream = await renderWithOpenStream();
	await wait();
	expect(screen.queryByRole('status')).toBeNull();

	stream.fail();
	const note = await screen.findByRole('status');
	expect(note.textContent?.trim()).toBe(NOTE);
	expect(screen.getByRole('main').contains(note)).toBe(false);
	expect(shown()).toEqual(PAGE);

	// The first try starts after one second.
	await waitFor(() => expect(FakeEventSource.live()).toHaveLength(1), { timeout: 3000 });
	await wait();
	expect(screen.getByRole('status').textContent?.trim()).toBe(NOTE);
	FakeEventSource.live()[0].open();
	await waitFor(() => expect(screen.queryByRole('status')).toBeNull());
	expect(shown()).toEqual(PAGE);
});

it('login_page_has_no_note', async () => {
	serve(loggedIn);
	const stream = await renderWithOpenStream();
	stream.fail();
	await screen.findByText(NOTE);

	openPage('/login');

	await waitFor(() => expect(screen.queryByText(NOTE)).toBeNull());
	await wait();
	expect(screen.queryByRole('status')).toBeNull();
	expect(shown()).toEqual(PAGE);
});

it.each([
	['a page', '/', loggedIn, PAGE],
	['the login page', '/login', loggedIn, PAGE],
	['a check without an answer', '/', () => new Promise<Response>(() => {}), LOADING],
	['a failed check', '/', noConnection, { page: false, loading: false, error: 'No connection.' }]
])('height_of_the_keyboard_is_given_to_the_styles: %s', async (_case, address, answer, state) => {
	const viewport = Object.assign(new EventTarget(), {
		height: window.innerHeight - 300,
		offsetTop: 0,
		scale: 1
	});
	vi.stubGlobal('visualViewport', viewport);
	const keyboard = () => document.documentElement.style.getPropertyValue('--keyboard').trim();
	serve(answer);
	openPage(address);
	renderLayout();
	await wait();
	expect(shown()).toEqual(state);
	await waitFor(() => expect(keyboard()).toBe('300px'));

	for (const height of [216, 0]) {
		viewport.height = window.innerHeight - height;
		viewport.dispatchEvent(new Event('resize'));
		await waitFor(() => expect(keyboard()).toBe(`${height}px`));
	}
});
