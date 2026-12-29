// For tests only: invented decisions, a server that gives them, and what a person sees and
// does on the page of a decision.
import { cleanup, fireEvent, screen, waitFor } from '@testing-library/svelte';
import { expect, vi } from 'vitest';
import type { Decision, Inbox, Item, Project } from './api';
import { connect } from './events';
import { FakeEventSource } from './fake-event-source';
import { forget, refresh } from './inbox';

const NOW = Date.UTC(2031, 4, 6, 12);
const MINUTE = 60_000;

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

/** A pending decision. As on the server, the revision is the number of the messages. */
function decision(id: string, title: string, message: string, project: Project, minutes: number) {
	const one: Decision = {
		id,
		title,
		messages: [message],
		created: NOW - minutes * MINUTE,
		revision: 1,
		state: 'pending',
		reply: null,
		project
	};
	return one;
}

export const GATE = decision('a1', 'Which colour for the gate?', 'Red or green?', GARDEN, 12);
export const FENCE = decision('b2', 'How high is the fence?', 'One metre or two?', GARDEN, 25);
export const MAST = decision('c3', 'Where is the mast?', 'Roof or field?', WEATHER, 3 * 60);
// The id starts with the id of the gate.
export const SHED = decision('a12', 'Does the shed get a door?', 'Yes or no?', NO_PROJECT, 5);

export const BLUE = 'Blue is also possible.';
export const WHITE = 'White costs less.';

/** The decision after the agent added these messages. */
export function followUp(one: Decision, ...texts: string[]): Decision {
	const messages = [...one.messages, ...texts];
	return { ...one, messages, revision: messages.length };
}

export function answered(one: Decision, reply: string): Decision {
	return { ...one, state: 'answered', reply };
}

export function dismissed(one: Decision): Decision {
	return { ...one, state: 'dismissed' };
}

function itemOf({ id, title, created, project, revision }: Decision): Item {
	return {
		id: `decision:${id}`,
		kind: 'decision',
		title,
		created,
		project: project.id,
		decision: { id, revision }
	};
}

function inboxOf(pending: Decision[]): Inbox {
	const projects = new Map(pending.map(({ project }) => [project.id, project]));
	return {
		count: pending.length,
		groups: [...projects.values()].map((project) => ({
			project,
			items: pending.filter((one) => one.project.id === project.id).map(itemOf)
		}))
	};
}

export type Answer = () => Response | Promise<Response>;

const json =
	(data: unknown, status = 200): Answer =>
	() =>
		new Response(JSON.stringify(data), { status });

export const show = (one: Decision) => json(one);
export const list = (...pending: Decision[]) => json(inboxOf(pending));
export const failure = (reason: string) => json({ error: reason }, 503);
export const success = json({ success: true, metadata: {} });
export const changed = json(
	{ error: 'The request changed. Review the latest version before trying again.' },
	422
);
export const noNetwork: Answer = () => Promise.reject(new TypeError('Failed to fetch'));

export const BUSY_STORE = 'The store is busy.';
export const FULL_DISK = 'The disk is full.';

export const INBOX = 'GET /api/inbox';
export const SESSION = 'GET /api/session';
export const REPLY = 'POST /api/actions/decision_reply';
export const DISMISS = 'POST /api/actions/decision_dismiss';
export const readOf = ({ id }: Decision) => `GET /api/decisions/${id}`;

const answers = new Map<string, Answer>();
const held: PromiseWithResolvers<Answer>[] = [];
const requests: { request: string; body: unknown }[] = [];
const unknown: string[] = [];
const stops: (() => void)[] = [];

/** The answer to each such request from now on. */
export function serve(request: string, answer: Answer) {
	answers.set(request, answer);
}

/** The server has these decisions, and those that are pending are in its inbox. */
export function serveAll(...all: Decision[]) {
	for (const one of all) serve(readOf(one), show(one));
	serve(INBOX, list(...all.filter(({ state }) => state === 'pending')));
}

/** The server takes the action, and has these decisions after it. */
export function accept(...all: Decision[]): Answer {
	return () => {
		serveAll(...all);
		return success();
	};
}

/** Such requests wait for the answer that the test gives. */
export function hold(request: string) {
	const answer = Promise.withResolvers<Answer>();
	held.push(answer);
	serve(request, async () => (await answer.promise)());
	return answer;
}

/** The bodies of all such requests, the oldest first. */
export function bodies(request: string) {
	return requests.filter((one) => one.request === request).map(({ body }) => body);
}

export function count(request: string) {
	return bodies(request).length;
}

async function fakeFetch(path: string, init?: RequestInit): Promise<Response> {
	const request = `${init?.method ?? 'GET'} ${path}`;
	requests.push({ request, body: init?.body ? JSON.parse(String(init.body)) : null });
	const answer = answers.get(request);
	if (answer) return answer();
	// The app takes an error of fetch as a lost connection, so stopApp looks at this list.
	unknown.push(request);
	throw new Error(`Not expected: ${request}`);
}

export const confirmMock = vi.fn<(question?: string) => boolean>();

/** The elements that the page scrolled into view. */
const scrolled: Element[] = [];

export function wait(milliseconds = 30) {
	return new Promise((resolve) => setTimeout(resolve, milliseconds));
}

export function stream() {
	return FakeEventSource.live()[0];
}

/** For beforeEach. As the layout does, it holds one open stream for all pages. */
export async function startApp() {
	// Only the clock is false: waitFor needs the timers.
	vi.useFakeTimers({ toFake: ['Date'], now: NOW });
	vi.stubGlobal('EventSource', FakeEventSource);
	vi.stubGlobal('fetch', fakeFetch);
	vi.stubGlobal('confirm', confirmMock);
	Element.prototype.scrollIntoView = function (this: Element) {
		scrolled.push(this);
	};
	confirmMock.mockReset();
	confirmMock.mockReturnValue(true);
	FakeEventSource.reset();
	localStorage.clear();
	answers.clear();
	for (const record of [requests, unknown, scrolled]) record.length = 0;
	serve(SESSION, () => new Response(null, { status: 204 }));
	serve(INBOX, list());
	forget();
	stops.push(connect(() => {}));
	await waitFor(() => expect(FakeEventSource.live(), 'live streams').toHaveLength(1));
	stream().open();
}

/** For afterEach. */
export async function stopApp() {
	cleanup();
	for (const stop of stops.splice(0)) stop();
	// Reads run one at a time: let the last one end before the next test starts.
	serve(INBOX, list());
	for (const answer of held.splice(0)) answer.resolve(failure('The test is over.'));
	await refresh().catch(() => {});
	localStorage.clear();
	vi.unstubAllGlobals();
	vi.restoreAllMocks();
	vi.useRealTimers();
	expect(unknown, 'requests that the server does not know').toEqual([]);
}

export const NOTICE = 'The agent added to its question.';
export const SEND_AGAIN = 'The agent added to its question. Read it, then send again.';
export const DISMISS_AGAIN = 'The agent added to its question. Read it, then dismiss again.';
export const NOT_SENT = 'Your text was not sent:';

export function heading() {
	return screen.getByRole('heading', { level: 1 }).textContent?.trim();
}

/** Waits for the decision on the screen, and for the reads of the start. */
export async function seen(one: Decision) {
	await waitFor(() => expect(heading()).toBe(one.title));
	await wait();
}

export function pageText() {
	return (document.body.textContent ?? '').replace(/\s+/g, ' ');
}

export function queryField() {
	return screen.queryByLabelText<HTMLTextAreaElement>('Your reply');
}

export function field() {
	return screen.getByLabelText<HTMLTextAreaElement>('Your reply');
}

export function button(name: string) {
	return screen.getByRole<HTMLButtonElement>('button', { name });
}

export async function type(text: string) {
	await fireEvent.input(field(), { target: { value: text } });
}

export async function press(name: string) {
	await fireEvent.click(button(name));
}

/** Waits until no send runs. */
export async function ready() {
	await waitFor(() => expect(field().closest('fieldset')?.disabled).toBe(false));
}

export function alertText() {
	return screen.queryByRole('alert')?.textContent?.trim() ?? null;
}

/** The notice in the form, or null. */
export function notice() {
	const element = screen.queryByText(/^The agent added to its question\./);
	if (element) expect(element.closest('form'), 'the form around the notice').not.toBeNull();
	return element?.textContent?.replace(/\s+/g, ' ').trim() ?? null;
}

export function isAfter(later: Element, earlier: Element) {
	const position = earlier.compareDocumentPosition(later);
	return (position & Node.DOCUMENT_POSITION_FOLLOWING) !== 0;
}

/** One line "New" stands between the last message that the person knows and the first new one. */
export function expectNewBetween(known: string, fresh: string) {
	const marks = screen.getAllByText('New');
	expect(marks).toHaveLength(1);
	expect(isAfter(marks[0], screen.getByText(known)), `"New" is below "${known}"`).toBe(true);
	expect(isAfter(screen.getByText(fresh), marks[0]), `"New" is above "${fresh}"`).toBe(true);
}

export function expectNothingNew() {
	expect(screen.queryByText('New')).toBeNull();
	expect(notice()).toBeNull();
}

/** The person was taken to the first new message, or to the line "New" that stands above it. */
export function expectScrolledTo(known: string, fresh: string) {
	const target = scrolled.at(-1);
	expect(target, 'the element that was scrolled into view').toBeDefined();
	const goals = [screen.getByText(fresh), screen.getByText('New')];
	expect(goals.some((goal) => target?.contains(goal))).toBe(true);
	expect(target?.contains(screen.getByText(known))).toBe(false);
}
