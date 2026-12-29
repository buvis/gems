// Inbox page tests: the still list, the bar, the reasons of a failed read, the return
// to the screen and the scroll position.
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/svelte';
import { createRawSnippet, mount, unmount } from 'svelte';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import type { Inbox, Item, Project } from '#lib/api';
import { connect } from '#lib/events';
import { FakeEventSource } from '#lib/fake-event-source';
import { forget, refresh } from '#lib/inbox';
import Layout from './+layout.svelte';
import InboxPage from './+page.svelte';

type Callback = (navigation: unknown) => void;

const navigation = vi.hoisted(() => ({
	before: [] as Callback[],
	after: [] as Callback[]
}));
vi.mock('$app/navigation', () => ({
	goto: async () => {},
	beforeNavigate: (callback: Callback) => void navigation.before.push(callback),
	afterNavigate: (callback: Callback) => void navigation.after.push(callback)
}));

const page = $state({ url: new URL(location.href) });
vi.mock('$app/state', () => ({
	get page() {
		return page;
	}
}));

const NOW = Date.UTC(2031, 4, 6, 12);
const SECOND = 1000;
const MINUTE = 60 * SECOND;

const GARDEN: Project = {
	id: 'p-garden',
	repository: 'garden-tools',
	branch: 'feature/gate',
	name: 'The gate'
};
const WEATHER: Project = {
	id: 'p-weather',
	repository: 'weather-station',
	branch: null,
	name: 'The mast'
};
const NO_PROJECT: Project = { id: 'none', repository: null, branch: null, name: null };

const GATE = item('d-gate', 'Which colour for the gate?');
const FENCE = item('d-fence', 'How high is the fence?', 3 * 60);
const MAST = item('d-mast', 'Where does the mast stand?', 2 * 24 * 60);
const SHED = item('d-shed', 'Does the shed get a door?', 5);

const BUSY_STORE = 'The store is busy.';
const FULL_DISK = 'The disk is full.';
const NOTE = 'No connection. Trying again.';

function item(id: string, title: string, minutes = 12): Item {
	return {
		id: `decision:${id}`,
		kind: 'decision',
		title,
		created: NOW - minutes * MINUTE,
		project: 'none',
		decision: { id, revision: 1 }
	};
}

function live(...groups: [Project, ...Item[]][]): Inbox {
	return {
		count: groups.reduce((sum, [, ...items]) => sum + items.length, 0),
		groups: groups.map(([project, ...items]) => ({
			project,
			items: items.map((one) => ({ ...one, project: project.id }))
		}))
	};
}

type Answer = () => Response | Promise<Response>;

const list =
	(inbox: Inbox): Answer =>
	() =>
		new Response(JSON.stringify(inbox), { status: 200 });
const failure =
	(reason: string): Answer =>
	() =>
		new Response(JSON.stringify({ error: reason }), { status: 503 });
const loggedIn: Answer = () => new Response(null, { status: 204 });
const noNetwork: Answer = () => Promise.reject(new TypeError('Failed to fetch'));

let inboxAnswer: Answer;
let sessionAnswer: Answer;
let reads = 0;
const held: PromiseWithResolvers<Response>[] = [];
const stops: (() => void)[] = [];

/** The answer to each read of the inbox from now on. */
function serve(answer: Answer) {
	inboxAnswer = answer;
}

/** The next reads wait for the answer that the test gives. */
function hold() {
	const answer = Promise.withResolvers<Response>();
	held.push(answer);
	serve(() => answer.promise);
	return answer;
}

async function fakeFetch(path: string, init?: RequestInit): Promise<Response> {
	const request = `${init?.method ?? 'GET'} ${path}`;
	if (request === 'GET /api/session') return sessionAnswer();
	if (request !== 'GET /api/inbox') throw new Error(`Not expected: ${request}`);
	reads += 1;
	return inboxAnswer();
}

function wait(milliseconds = 30) {
	return new Promise((resolve) => setTimeout(resolve, milliseconds));
}

function setAddress(address: string) {
	history.replaceState(null, '', address);
	page.url = new URL(location.href);
}

function scrollScreen(top: number) {
	vi.stubGlobal('scrollY', top);
	window.dispatchEvent(new Event('scroll'));
}

function setVisibility(state: 'visible' | 'hidden') {
	vi.spyOn(document, 'visibilityState', 'get').mockReturnValue(state);
	vi.spyOn(document, 'hidden', 'get').mockReturnValue(state === 'hidden');
	document.dispatchEvent(new Event('visibilitychange', { bubbles: true }));
}

/** Moves the clock only: iOS stops the timers of a page in the background. */
function pass(milliseconds: number) {
	vi.setSystemTime(Date.now() + milliseconds);
}

function stream() {
	return FakeEventSource.live()[0];
}

/** Waits for the one new stream of the app, and the server accepts it. */
async function acceptStream() {
	await waitFor(() => expect(FakeEventSource.live(), 'live streams').toHaveLength(1));
	stream().open();
}

/** Opens the page with a list on the screen and an open stream. */
async function openInbox(inbox: Inbox) {
	serve(list(inbox));
	const result = render(InboxPage);
	await waitFor(() => expect(reads, 'reads when the page starts').toBe(1));
	await waitFor(() => expect(screen.queryByText('Loading...')).toBeNull());
	await acceptStream();
	await waitFor(() => expect(reads, 'reads when the stream is open').toBe(2));
	await wait();
	return result;
}

/** The inbox of the server changes, and its event comes. */
async function changeInbox(inbox: Inbox) {
	const before = reads;
	serve(list(inbox));
	stream().change('inbox');
	await waitFor(() => expect(reads).toBe(before + 1));
	await wait();
}

function shownItem(row: Element) {
	const text = (row.textContent ?? '').replace(/\s+/g, ' ').trim();
	const parts = /^Decision\W*(\d+ (?:min|h|d)|Done) ?(.*)$/.exec(text);
	return {
		mark: parts?.[1] ?? '',
		title: parts?.[2] ?? text,
		link: row.querySelector('a')?.getAttribute('href') ?? null
	};
}

function sections() {
	return [...document.querySelectorAll('section')];
}

function shownGroups() {
	return sections().map((section) => ({
		id: section.id,
		heading: section.querySelector('h2')?.textContent?.trim(),
		items: [...section.querySelectorAll('ul > li')].map(shownItem)
	}));
}

/** The titles in their order. An item that is done has "Done: " before its title. */
function shownTitles() {
	return shownGroups()
		.flatMap(({ items }) => items)
		.map(({ mark, title }) => (mark === 'Done' ? `Done: ${title}` : title));
}

function bar() {
	return screen.queryByRole('button', { name: /^\d+ new$/ });
}

function barText() {
	return bar()?.textContent?.trim() ?? null;
}

function reason() {
	return screen.queryByRole('alert')?.textContent?.trim() ?? null;
}

function tryAgain() {
	return screen.queryByRole<HTMLButtonElement>('button', { name: 'Try again' });
}

function pageTitles() {
	return [screen.getByRole('heading', { level: 1 }).textContent?.trim(), document.title];
}

function isAfter(later: Element, earlier: Element) {
	const position = earlier.compareDocumentPosition(later);
	return (position & Node.DOCUMENT_POSITION_FOLLOWING) !== 0;
}

beforeEach(() => {
	// Only the clock is false: waitFor needs the timers.
	vi.useFakeTimers({ toFake: ['Date'], now: NOW });
	vi.stubGlobal('EventSource', FakeEventSource);
	vi.stubGlobal('fetch', fakeFetch);
	vi.stubGlobal('scrollTo', (first?: number | ScrollToOptions, second?: number) => {
		const top = typeof first === 'object' ? first.top : second;
		if (top !== undefined) scrollScreen(top);
	});
	FakeEventSource.reset();
	navigation.before.length = 0;
	navigation.after.length = 0;
	setAddress('/');
	scrollScreen(0);
	sessionAnswer = loggedIn;
	reads = 0;
	forget();
});

afterEach(async () => {
	cleanup();
	for (const stop of stops.splice(0)) stop();
	// Reads run one at a time: let the last one end before the next test starts.
	serve(list(live()));
	for (const answer of held.splice(0)) answer.resolve(await inboxAnswer());
	await refresh().catch(() => {});
	vi.unstubAllGlobals();
	vi.restoreAllMocks();
	vi.useRealTimers();
});

it('groups_items_under_project_headings', async () => {
	// The order of the server is not the order of the names or of the ages.
	await openInbox(live([WEATHER, MAST], [GARDEN, GATE, FENCE], [NO_PROJECT, SHED]));

	expect(shownGroups()).toEqual([
		{
			id: 'project-p-weather',
			heading: 'weather-station',
			items: [{ mark: '2 d', title: MAST.title, link: '/decision/d-mast' }]
		},
		{
			id: 'project-p-garden',
			heading: 'garden-tools (feature/gate)',
			items: [
				{ mark: '12 min', title: GATE.title, link: '/decision/d-gate' },
				{ mark: '3 h', title: FENCE.title, link: '/decision/d-fence' }
			]
		},
		{
			id: 'project-none',
			heading: 'No project',
			items: [{ mark: '5 min', title: SHED.title, link: '/decision/d-shed' }]
		}
	]);
	expect(bar()).toBeNull();
	expect(reason()).toBeNull();
	expect(screen.queryByText('Nothing needs you.')).toBeNull();
});

it('pending_item_is_one_link_with_an_encoded_address_and_a_plain_title', async () => {
	const title = 'Keep the <b>old</b> fence & gate?';
	await openInbox(live([GARDEN, item('a/b c?d#e', title), GATE]));

	const links = screen.getAllByRole('link');
	expect(links.map((link) => link.getAttribute('href'))).toEqual([
		'/decision/a%2Fb%20c%3Fd%23e',
		'/decision/d-gate'
	]);
	expect(links.every((link) => link.classList.contains('tap'))).toBe(true);
	// The whole item is the link, not the title alone.
	expect(shownItem(links[0])).toMatchObject({ mark: '12 min', title });
	expect(links[0].querySelector('b')).toBeNull();
});

it('empty_inbox_says_nothing_needs_you', async () => {
	await openInbox(live());

	expect(screen.getByText('Nothing needs you.')).toBeTruthy();
	expect(sections()).toEqual([]);
	expect(bar()).toBeNull();
	expect(pageTitles()).toEqual(['Inbox', 'Inbox - Waypoint']);
	expect(screen.queryByRole('link', { name: 'Back' })).toBeNull();
	// The layout owns the one <main>.
	expect(screen.queryByRole('main')).toBeNull();
});

it('nothing_needs_you_stands_below_the_items_that_are_done', async () => {
	await openInbox(live([GARDEN, GATE, FENCE], [WEATHER, MAST]));

	await changeInbox(live([WEATHER, MAST]));
	expect(screen.queryByText('Nothing needs you.')).toBeNull();
	await changeInbox(live());

	expect(shownTitles()).toEqual([
		`Done: ${GATE.title}`,
		`Done: ${FENCE.title}`,
		`Done: ${MAST.title}`
	]);
	const last = sections()[1];
	expect(isAfter(screen.getByText('Nothing needs you.'), last)).toBe(true);

	// All items on the screen are done, but a new one waits behind the bar.
	await changeInbox(live([GARDEN, SHED]));
	expect(barText()).toBe('1 new');
	expect(screen.queryByText('Nothing needs you.')).toBeNull();
});

it('age_moves_while_the_inbox_is_open', async () => {
	// The clock of the ages ticks with setInterval. waitFor needs it too, so this test does without.
	vi.useFakeTimers({ toFake: ['Date', 'setInterval', 'clearInterval'], now: NOW });
	const ages = () => shownGroups().flatMap(({ items }) => items.map(({ mark }) => mark));
	serve(list(live([GARDEN, GATE, FENCE])));
	render(InboxPage);
	await wait();
	expect(ages()).toEqual(['12 min', '3 h']);

	vi.advanceTimersByTime(5 * MINUTE);
	await wait();

	expect(ages()).toEqual(['17 min', '3 h']);
	expect(reads).toBe(1);
});

it('item_that_is_gone_stays_in_its_place_as_done', async () => {
	await openInbox(live([GARDEN, GATE, FENCE, SHED]));

	await changeInbox(live([GARDEN, GATE, SHED]));

	expect(shownGroups()[0].items).toEqual([
		{ mark: '12 min', title: GATE.title, link: '/decision/d-gate' },
		{ mark: 'Done', title: FENCE.title, link: null },
		{ mark: '5 min', title: SHED.title, link: '/decision/d-shed' }
	]);
	expect(sections()[0].querySelectorAll('li')[1].textContent).not.toContain('3 h');
	expect(bar()).toBeNull();
});

it('new_decision_waits_behind_bar', async () => {
	await openInbox(live([GARDEN, GATE]));
	const before = shownGroups();
	const row = screen.getAllByRole('link')[0];
	row.focus();

	await changeInbox(live([WEATHER, MAST], [GARDEN, FENCE, GATE]));

	expect(barText()).toBe('2 new');
	expect(shownGroups()).toEqual(before);
	const button = bar() as HTMLElement;
	expect(button.classList.contains('tap')).toBe(true);
	// After the list in the document, the bar moves no item.
	expect(isAfter(button, sections()[0])).toBe(true);

	await changeInbox(live([WEATHER, MAST], [GARDEN, FENCE, GATE], [NO_PROJECT, SHED]));
	expect(barText()).toBe('3 new');
	expect(shownGroups()).toEqual(before);
	// The row is the same element, so the focus and a tap in progress are not lost.
	expect(screen.getAllByRole('link')[0]).toBe(row);
	expect(document.activeElement).toBe(row);
});

it('first_decision_of_an_empty_inbox_waits_behind_bar', async () => {
	await openInbox(live());

	await changeInbox(live([GARDEN, GATE]));

	expect(barText()).toBe('1 new');
	expect(screen.queryByText('Nothing needs you.')).toBeNull();
	expect(sections()).toEqual([]);

	await fireEvent.click(bar() as HTMLElement);
	expect(shownTitles()).toEqual([GATE.title]);
	expect(bar()).toBeNull();
});

it('tap_on_the_bar_shows_the_live_list', async () => {
	await openInbox(live([GARDEN, GATE, FENCE]));
	await changeInbox(live([WEATHER, MAST], [GARDEN, SHED, FENCE]));
	expect(shownTitles()).toEqual([`Done: ${GATE.title}`, FENCE.title]);

	await fireEvent.click(bar() as HTMLElement);

	expect(shownTitles()).toEqual([MAST.title, SHED.title, FENCE.title]);
	expect(shownGroups().map(({ id }) => id)).toEqual(['project-p-weather', 'project-p-garden']);
	expect(bar()).toBeNull();
});

it('change_event_reads_inbox_again', async () => {
	await openInbox(live([GARDEN, GATE, FENCE]));
	const newTitle = 'Which colour for the gate and the post?';
	const newGarden = { ...GARDEN, branch: 'feature/post' };
	serve(list(live([newGarden, { ...GATE, title: newTitle }, FENCE])));

	stream().change('plans', 'inbox-archive');
	await wait();
	expect(reads).toBe(2);
	expect(shownTitles()).toEqual([GATE.title, FENCE.title]);

	stream().change('plans', 'inbox');
	await waitFor(() => expect(shownTitles()).toEqual([newTitle, FENCE.title]));
	expect(shownGroups()[0].heading).toBe('garden-tools (feature/post)');
	expect(reads).toBe(3);
	expect(bar()).toBeNull();
});

it('page_that_is_gone_reads_no_more', async () => {
	// Another caller, as the layout, keeps the stream open.
	const onChange = vi.fn();
	stops.push(connect(onChange));
	const { unmount: leave } = await openInbox(live([GARDEN, GATE]));
	const calls = onChange.mock.calls.length;

	leave();
	stream().change('inbox');
	await wait();

	expect(onChange).toHaveBeenCalledTimes(calls + 1);
	expect(reads).toBe(2);

	// A long time away from another page is not for the inbox.
	scrollScreen(300);
	setVisibility('hidden');
	pass(20 * MINUTE);
	setVisibility('visible');
	await wait();
	expect(reads).toBe(2);
	expect(window.scrollY).toBe(300);
});

it('titles_have_the_count_of_the_live_list', async () => {
	const first = hold();
	render(InboxPage);
	expect(pageTitles()).toEqual(['Inbox', 'Inbox - Waypoint']);

	first.resolve(await list(live([GARDEN, GATE, FENCE], [WEATHER, MAST]))());
	await waitFor(() => expect(pageTitles()).toEqual(['Inbox (3)', 'Inbox (3) - Waypoint']));
	serve(list(live([GARDEN, GATE])));
	stream().open();

	// Three items are on the screen, and one of them waits.
	await waitFor(() => expect(pageTitles()).toEqual(['Inbox (1)', 'Inbox (1) - Waypoint']));
	expect(shownTitles()).toHaveLength(3);
	await changeInbox(live([GARDEN, GATE, SHED]));
	expect(pageTitles()).toEqual(['Inbox (2)', 'Inbox (2) - Waypoint']);
	await changeInbox(live());
	expect(pageTitles()).toEqual(['Inbox', 'Inbox - Waypoint']);
});

it('inbox_says_loading_before_the_first_answer', async () => {
	const first = hold();
	render(InboxPage);
	await wait();

	expect(screen.getByRole('status').textContent?.trim()).toBe('Loading...');
	expect(screen.queryByText('Nothing needs you.')).toBeNull();
	expect(tryAgain()).toBeNull();

	first.resolve(await list(live([GARDEN, GATE]))());
	await waitFor(() => expect(shownTitles()).toEqual([GATE.title]));
	expect(screen.queryByText('Loading...')).toBeNull();
});

it('failed_first_read_shows_the_reason_and_try_again', async () => {
	serve(failure(BUSY_STORE));
	render(InboxPage);
	await waitFor(() => expect(reason()).toBe(BUSY_STORE));
	expect(screen.queryByText('Loading...')).toBeNull();
	expect(screen.queryByText('Nothing needs you.')).toBeNull();
	const button = tryAgain() as HTMLButtonElement;
	expect(button.closest('.bottom')).not.toBeNull();

	const second = hold();
	await fireEvent.click(button);
	await waitFor(() => expect(reads).toBe(2));
	expect(button.disabled).toBe(true);
	expect(button.textContent?.trim()).toBe('Working...');
	second.resolve(await failure(FULL_DISK)());
	await waitFor(() => expect(reason()).toBe(FULL_DISK));
	await waitFor(() => expect(tryAgain()?.disabled).toBe(false));

	serve(list(live([GARDEN, GATE])));
	await fireEvent.click(tryAgain() as HTMLButtonElement);
	await waitFor(() => expect(shownTitles()).toEqual([GATE.title]));
	expect(reason()).toBeNull();
	expect(tryAgain()).toBeNull();
});

it('failed_later_read_keeps_the_list_and_shows_the_reason', async () => {
	await openInbox(live([GARDEN, GATE, FENCE]));
	await changeInbox(live([GARDEN, GATE, SHED]));
	const before = shownGroups();

	for (const text of [BUSY_STORE, FULL_DISK]) {
		serve(failure(text));
		stream().change('inbox');
		await waitFor(() => expect(reason()).toBe(text));
		expect(shownGroups()).toEqual(before);
		expect(barText()).toBe('1 new');
		expect(tryAgain()).toBeNull();
	}
	const alert = screen.getByRole('alert');
	expect(isAfter(alert, sections()[0])).toBe(true);
	expect(isAfter(bar() as HTMLElement, alert)).toBe(true);

	await changeInbox(live([GARDEN, GATE, SHED]));
	expect(reason()).toBeNull();
	expect(shownGroups()).toEqual(before);
});

it('reason_does_not_show_while_the_connection_is_lost', async () => {
	await openInbox(live([GARDEN, GATE]));
	const answer = hold();
	stream().change('inbox');
	await waitFor(() => expect(reads).toBe(3));

	stream().fail();
	answer.resolve(await failure(BUSY_STORE)());
	await wait();
	expect(reason()).toBeNull();
	expect(shownTitles()).toEqual([GATE.title]);

	// The stream is open again, but the read fails: the note is gone, so the reason shows.
	serve(failure(FULL_DISK));
	setVisibility('visible');
	await acceptStream();
	await waitFor(() => expect(reason()).toBe(FULL_DISK));

	stream().fail();
	await waitFor(() => expect(reason()).toBeNull());
	expect(shownTitles()).toEqual([GATE.title]);
});

it('lost_connection_shows_note', async () => {
	serve(list(live([GARDEN, GATE])));
	const children = createRawSnippet(() => ({
		render: () => '<div></div>',
		setup: (target) => {
			const inbox = mount(InboxPage, { target });
			return () => void unmount(inbox);
		}
	}));
	render(Layout, { props: { children } });
	await waitFor(() => expect(shownTitles()).toEqual([GATE.title]));
	stream().open();
	await wait();
	expect(screen.queryByText(NOTE)).toBeNull();

	stream().fail();

	const note = await waitFor(() => screen.getByText(NOTE));
	expect(note.getAttribute('role')).toBe('status');
	expect(shownTitles()).toEqual([GATE.title]);
	expect(reason()).toBeNull();

	// The next open of the stream takes the note away and reads what was missed.
	serve(list(live([GARDEN, GATE, SHED])));
	setVisibility('visible');
	await acceptStream();
	await waitFor(() => expect(screen.queryByText(NOTE)).toBeNull());
	await waitFor(() => expect(barText()).toBe('1 new'));
});

/** The page with one item that is done, one that waits and one behind the bar, scrolled down. */
async function openUsedInbox() {
	await openInbox(live([GARDEN, GATE, FENCE]));
	await changeInbox(live([GARDEN, FENCE, SHED]));
	expect(shownTitles()).toEqual([`Done: ${GATE.title}`, FENCE.title]);
	expect(barText()).toBe('1 new');
	scrollScreen(500);
	// What the server has when the person returns.
	serve(list(live([GARDEN, SHED], [WEATHER, MAST])));
}

async function expectStillList() {
	await acceptStream();
	await waitFor(() => expect(barText()).toBe('2 new'));
	expect(shownTitles()).toEqual([`Done: ${GATE.title}`, `Done: ${FENCE.title}`]);
	expect(window.scrollY).toBe(500);
}

it('return_after_a_short_time_keeps_the_still_list', async () => {
	await openUsedInbox();

	setVisibility('hidden');
	pass(9 * MINUTE + 59 * SECOND);
	setVisibility('visible');

	await expectStillList();
});

it('return_after_ten_minutes_shows_the_live_list_from_the_top', async () => {
	await openUsedInbox();

	setVisibility('hidden');
	pass(10 * MINUTE);
	const answer = hold();
	setVisibility('visible');

	// No stream is open yet: the page reads by itself.
	await waitFor(() => expect(screen.queryByText('Loading...')).not.toBeNull());
	expect(sections()).toEqual([]);
	answer.resolve(await list(live([GARDEN, SHED], [WEATHER, MAST]))());
	await waitFor(() => expect(shownTitles()).toEqual([SHED.title, MAST.title]));
	expect(bar()).toBeNull();
	expect(window.scrollY).toBe(0);
});

it.each([
	['a_server_error', failure(BUSY_STORE), loggedIn, BUSY_STORE],
	['no_connection', noNetwork, noNetwork, 'No connection.']
])('failed_read_after_a_long_time_shows_%s', async (_case, inbox, session, text) => {
	await openUsedInbox();
	setVisibility('hidden');
	pass(3 * 60 * MINUTE);
	serve(inbox);
	sessionAnswer = session;

	setVisibility('visible');

	await waitFor(() => expect(reason()).toBe(text));
	expect(sections()).toEqual([]);
	serve(list(live([WEATHER, MAST])));
	await fireEvent.click(tryAgain() as HTMLButtonElement);
	await waitFor(() => expect(shownTitles()).toEqual([MAST.title]));
	expect(reason()).toBeNull();
});

it('time_on_the_screen_is_no_time_away', async () => {
	await openUsedInbox();

	// Visible again, but never hidden before.
	pass(20 * MINUTE);
	setVisibility('visible');
	await wait();
	expect(shownTitles()).toEqual([`Done: ${GATE.title}`, FENCE.title]);

	// Two short times away with a long time on the screen between them.
	setVisibility('hidden');
	pass(MINUTE);
	setVisibility('visible');
	pass(20 * MINUTE);
	setVisibility('hidden');
	pass(MINUTE);
	setVisibility('visible');
	pass(20 * MINUTE);
	setVisibility('visible');

	await expectStillList();
});

/** The person opens a decision from the inbox, and the inbox goes away. */
function openDecision(leave: () => void) {
	const from = { url: new URL(location.href), params: {}, route: { id: '/' } };
	const url = new URL('/decision/d-gate', location.href);
	const to = { url, params: { id: 'd-gate' }, route: { id: '/decision/[id]' } };
	const cancel = () => {};
	for (const callback of navigation.before) {
		callback({ type: 'link', from, to, willUnload: false, cancel, complete: Promise.resolve() });
	}
	leave();
	navigation.before.length = 0;
	navigation.after.length = 0;
	setAddress('/decision/d-gate');
	scrollScreen(0);
}

/** The inbox opens again at the address. The browser has scrolled to `top`. */
function returnToInbox(address: string, type: string, top: number) {
	const from = { url: new URL(location.href), params: {}, route: { id: '/decision/[id]' } };
	setAddress(address);
	render(InboxPage);
	scrollScreen(top);
	const to = { url: new URL(location.href), params: {}, route: { id: '/' } };
	for (const callback of navigation.after) {
		callback({ type, from, to, willUnload: false, complete: Promise.resolve() });
	}
}

it.each([
	['link', 640],
	['popstate', 1250]
])('back_to_the_inbox_restores_the_scroll_position: %s', async (type, position) => {
	const { unmount: leave } = await openInbox(live([GARDEN, GATE, FENCE]));
	scrollScreen(position);
	openDecision(leave);

	returnToInbox('/', type, 0);

	await waitFor(() => expect(window.scrollY).toBe(position));
	expect(shownTitles()).toEqual([GATE.title, FENCE.title]);
});

it('back_to_the_inbox_reads_what_changed_in_between', async () => {
	// The layout holds the stream open, so no new "open" makes the page read.
	stops.push(connect(() => {}));
	const { unmount: leave } = await openInbox(live([GARDEN, GATE, FENCE]));
	openDecision(leave);
	serve(list(live([GARDEN, FENCE, SHED])));

	returnToInbox('/', 'link', 0);

	await waitFor(() => expect(reads).toBe(3));
	await waitFor(() => expect(shownTitles()).toEqual([`Done: ${GATE.title}`, FENCE.title]));
	expect(barText()).toBe('1 new');
});

it('address_with_a_hash_keeps_its_own_scroll_position', async () => {
	const { unmount: leave } = await openInbox(live([GARDEN, GATE, FENCE]));
	scrollScreen(640);
	openDecision(leave);

	returnToInbox('/#project-p-garden', 'link', 90);

	await wait();
	expect(window.scrollY).toBe(90);
	expect(shownTitles()).toEqual([GATE.title, FENCE.title]);
});
