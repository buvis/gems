// Login page tests: what a person sees, what the server gets, which page opens
// after the login, and that the token stays nowhere.
import { fireEvent, render, screen, waitFor } from '@testing-library/svelte';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import LoginPage from './+page.svelte';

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

const TOKEN = 'kT7-long secret_41';
const WRONG_TOKEN = 'qZ2-other secret_98';
const WRONG_TOKEN_MESSAGE = 'That token is not right.';

type Answer = () => Response | Promise<Response>;

const loggedIn: Answer = () => new Response(null, { status: 204 });
const wrongToken: Answer = () => new Response('{"error":"login"}', { status: 401 });

/** Gives the answers in their order. The last one repeats. */
function serve(...answers: Answer[]) {
	let next = 0;
	const fetchMock = vi.fn<(path: string, init?: RequestInit) => Promise<Response>>(async () =>
		answers[Math.min(next++, answers.length - 1)]()
	);
	vi.stubGlobal('fetch', fetchMock);
	return fetchMock;
}

function openLogin(address = '/login') {
	history.replaceState(null, '', address);
	page.url = new URL(location.href);
	render(LoginPage);
}

function field() {
	return screen.getByLabelText<HTMLInputElement>('Token');
}

function form() {
	return field().form as HTMLFormElement;
}

function errorText() {
	return screen.queryByRole('alert')?.textContent?.trim() ?? '';
}

async function logIn(token: string) {
	await fireEvent.input(field(), { target: { value: token } });
	await fireEvent.click(screen.getByRole('button', { name: 'Log in' }));
}

function sentTokens(fetchMock: ReturnType<typeof serve>) {
	return fetchMock.mock.calls.map(([, init]) => JSON.parse(String(init?.body)));
}

function wait(milliseconds = 30) {
	return new Promise((resolve) => setTimeout(resolve, milliseconds));
}

function stored(storage: Storage) {
	return Array.from({ length: storage.length }, (_, index) => {
		const key = storage.key(index) as string;
		return `${key}=${storage.getItem(key)}`;
	});
}

beforeEach(() => {
	goto.mockReset();
	goto.mockImplementation(async (address) => history.replaceState(null, '', address));
});

afterEach(() => {
	vi.unstubAllGlobals();
	vi.restoreAllMocks();
});

it('wrong_token_shows_message', async () => {
	serve(wrongToken);
	openLogin('/login?next=%2Fdecisions');
	expect(errorText()).toBe('');
	expect(field().getAttribute('aria-invalid')).not.toBe('true');

	await logIn(WRONG_TOKEN);

	await waitFor(() => expect(errorText()).toBe(WRONG_TOKEN_MESSAGE));
	expect(screen.getByRole('alert').id).toBe('login-error');
	expect(field().getAttribute('aria-describedby')).toBe('login-error');
	expect(field().getAttribute('aria-invalid')).toBe('true');
	expect(field().value).toBe(WRONG_TOKEN);
	expect(goto).not.toHaveBeenCalled();
});

it('next_try_clears_the_message', async () => {
	const second = Promise.withResolvers<Response>();
	serve(wrongToken, () => second.promise);
	openLogin();
	await logIn(WRONG_TOKEN);
	await waitFor(() => expect(errorText()).toBe(WRONG_TOKEN_MESSAGE));
	await waitFor(() => screen.getByRole('button', { name: 'Log in' }));

	await logIn(TOKEN);

	await waitFor(() => expect(errorText()).toBe(''));
	expect(field().getAttribute('aria-invalid')).not.toBe('true');
	second.resolve(new Response(null, { status: 204 }));
	await waitFor(() => expect(goto).toHaveBeenCalledTimes(1));
	expect(errorText()).toBe('');
});

it('token_is_not_stored', async () => {
	const written = (['debug', 'error', 'info', 'log', 'warn'] as const).map((method) =>
		vi.spyOn(console, method).mockImplementation(() => {})
	);
	const fetchMock = serve(wrongToken, loggedIn);
	openLogin('/login?next=%2Fdecisions');
	await logIn(WRONG_TOKEN);
	await waitFor(() => expect(errorText()).toBe(WRONG_TOKEN_MESSAGE));
	await waitFor(() => screen.getByRole('button', { name: 'Log in' }));
	await logIn(TOKEN);
	await waitFor(() => expect(location.pathname).toBe('/decisions'));
	await waitFor(() => expect(field().value).toBe(''));

	expect(sentTokens(fetchMock)).toEqual([{ token: WRONG_TOKEN }, { token: TOKEN }]);
	expect(stored(localStorage)).toEqual([]);
	expect(stored(sessionStorage)).toEqual([]);
	expect(document.cookie).toBe('');
	expect(location.href).toBe(`${location.origin}/decisions`);
	const addresses = [...fetchMock.mock.calls, ...goto.mock.calls].map(([address]) => address);
	expect(addresses).toEqual(['/api/login', '/api/login', '/decisions']);
	const lines = written.flatMap((method) => method.mock.calls.flat().map(String)).join('\n');
	expect(lines).not.toContain(TOKEN);
	expect(lines).not.toContain(WRONG_TOKEN);
});

it('token_is_sent_without_the_spaces_around_it', async () => {
	const fetchMock = serve(loggedIn);
	openLogin();

	await logIn(`  ${TOKEN}\t `);

	await waitFor(() => expect(goto).toHaveBeenCalledTimes(1));
	expect(fetchMock).toHaveBeenCalledTimes(1);
	const [path, init] = fetchMock.mock.calls[0];
	expect(path).toBe('/api/login');
	expect(init?.method).toBe('POST');
	expect(sentTokens(fetchMock)).toEqual([{ token: TOKEN }]);
});

it('after_login_opens_wanted_page', async () => {
	const answer = Promise.withResolvers<Response>();
	serve(() => answer.promise);
	openLogin('/login?next=%2Fdecisions%3Fstate%3Dopen%26page%3D2%23last');
	await logIn(TOKEN);
	await wait();
	expect(goto).not.toHaveBeenCalled();

	answer.resolve(new Response(null, { status: 204 }));

	await waitFor(() => expect(goto).toHaveBeenCalled());
	await wait();
	expect(goto.mock.calls).toEqual([['/decisions?state=open&page=2#last', { replace: true }]]);
});

it.each([
	['no wanted page', '/login'],
	['a page of another site', '/login?next=https%3A%2F%2Fexample.com%2Fdecisions'],
	['the login page', '/login?next=%2Flogin']
])('after_login_opens_first_page_for_%s', async (_case, address) => {
	serve(loggedIn);
	openLogin(address);

	await logIn(TOKEN);

	await waitFor(() => expect(goto).toHaveBeenCalled());
	await wait();
	expect(goto.mock.calls).toEqual([['/', { replace: true }]]);
});

it('wanted_page_that_does_not_open_leads_to_first_page', async () => {
	serve(loggedIn);
	openLogin('/login?next=%2Fno-such-page');
	goto.mockRejectedValueOnce(new Error('Not found: /no-such-page'));

	await logIn(TOKEN);

	await waitFor(() => expect(location.pathname).toBe('/'));
	await wait();
	expect(goto.mock.calls).toEqual([
		['/no-such-page', { replace: true }],
		['/', { replace: true }]
	]);
	expect(errorText()).toBe('');
});

it('busy_button_cannot_be_pressed_twice', async () => {
	const first = Promise.withResolvers<Response>();
	const fetchMock = serve(() => first.promise, loggedIn);
	openLogin();
	const button = screen.getByRole<HTMLButtonElement>('button', { name: 'Log in' });
	expect(button.disabled).toBe(false);
	await fireEvent.input(field(), { target: { value: TOKEN } });

	// Two taps before the page can draw the button as off, then the Go key and a third tap.
	button.click();
	button.click();
	await waitFor(() => expect(button.textContent?.trim()).toBe('Working...'));
	expect(button.disabled).toBe(true);
	expect(button.getAttribute('aria-busy')).toBe('true');
	form().requestSubmit();
	button.click();
	await wait();
	expect(fetchMock).toHaveBeenCalledTimes(1);

	first.resolve(new Response('{"error":"login"}', { status: 401 }));
	await waitFor(() => expect(button.textContent?.trim()).toBe('Log in'));
	expect(button.disabled).toBe(false);
	expect(button.getAttribute('aria-busy')).toBe('false');
	button.click();
	await waitFor(() => expect(goto).toHaveBeenCalledTimes(1));
	expect(fetchMock).toHaveBeenCalledTimes(2);
});

it.each([
	['wanted_page', false],
	['first_page_in_place_of_the_wanted_page', true]
])('button_stays_busy_until_the_%s_is_open', async (_case, wantedPageFails) => {
	const opened = Promise.withResolvers<void>();
	const fetchMock = serve(loggedIn);
	openLogin('/login?next=%2Fdecisions');
	goto.mockImplementation(() => opened.promise);
	if (wantedPageFails) goto.mockRejectedValueOnce(new Error('Not found: /decisions'));
	const calls = wantedPageFails ? 2 : 1;
	const button = screen.getByRole<HTMLButtonElement>('button', { name: 'Log in' });

	await logIn(TOKEN);
	await waitFor(() => expect(goto).toHaveBeenCalledTimes(calls));
	await wait();

	expect(button.disabled).toBe(true);
	expect(button.textContent?.trim()).toBe('Working...');
	form().requestSubmit();
	await wait();
	expect(sentTokens(fetchMock)).toEqual([{ token: TOKEN }]);

	opened.resolve();
	await waitFor(() => expect(button.disabled).toBe(false));
	expect(button.textContent?.trim()).toBe('Log in');
	expect(goto).toHaveBeenCalledTimes(calls);
});

it('submit_without_a_tap_logs_in_and_stays_in_the_app', async () => {
	const fetchMock = serve(loggedIn);
	openLogin('/login?next=%2Fdecisions');
	const prevented: boolean[] = [];
	const watch = (event: Event) => prevented.push(event.defaultPrevented);
	window.addEventListener('submit', watch);
	await fireEvent.input(field(), { target: { value: TOKEN } });

	form().requestSubmit();
	window.removeEventListener('submit', watch);

	expect(prevented).toEqual([true]);
	await waitFor(() => expect(location.pathname).toBe('/decisions'));
	expect(sentTokens(fetchMock)).toEqual([{ token: TOKEN }]);
});

it.each<[string, Answer, string]>([
	['no_connection', () => Promise.reject(new TypeError('Failed to fetch')), 'No connection.'],
	[
		'a_server_error',
		() => new Response('{"error":"The login is off."}', { status: 503 }),
		'The login is off.'
	],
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
		'a_limit',
		() => new Response('{"error":"Too many tries. Wait a minute."}', { status: 429 }),
		'Too many tries. Wait a minute.'
	]
])('%s_shows_its_own_message', async (_case, answer, message) => {
	serve(answer);
	openLogin();

	await logIn(TOKEN);

	await waitFor(() => expect(errorText()).toBe(message));
	expect(field().getAttribute('aria-invalid')).not.toBe('true');
	expect(field().value).toBe(TOKEN);
	expect(goto).not.toHaveBeenCalled();
	await waitFor(() => screen.getByRole('button', { name: 'Log in' }));
});

it('page_has_its_title_and_a_back_control_to_the_first_page', () => {
	openLogin();

	expect(document.title).toBe('Log in - Waypoint');
	expect(screen.getByRole('heading', { level: 1 }).textContent).toBe('Log in');
	expect(screen.getByRole('link', { name: 'Back' }).getAttribute('href')).toBe('/');
	// The layout owns the one <main>.
	expect(screen.queryByRole('main')).toBeNull();
});

it.each([
	['the_wanted_page', '%2Fdecisions%3Fstate%3Dopen%23last', '/decisions?state=open#last'],
	['the_first_page_for_another_site', 'https%3A%2F%2Fexample.com%2Fdecisions', '/']
])('back_control_leads_to_%s', (_case, next, address) => {
	openLogin(`/login?next=${next}`);

	expect(screen.getByRole('link', { name: 'Back' }).getAttribute('href')).toBe(address);
});

it('form_is_safe_without_script_and_known_to_password_managers', () => {
	openLogin();

	// Without "post" the browser puts the token in the address when the handler does not run.
	expect(form().getAttribute('method')).toBe('post');
	const names = ['id', 'type', 'name', 'autocomplete', 'autocapitalize', 'spellcheck'];
	const attributes = [...names, 'enterkeyhint'].map((name) => field().getAttribute(name));
	expect(attributes).toEqual([
		'token',
		'password',
		'password',
		'current-password',
		'none',
		'false',
		'go'
	]);
	expect(screen.getByRole('button', { name: 'Log in' }).getAttribute('type')).toBe('submit');
});
