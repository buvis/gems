// Decision page tests: what a person sees of a decision, when the page reads, what is new,
// and the plain way through a reply and a dismissal. The other cases of a send are in
// actions.svelte.test.ts.
import { render, screen, waitFor } from '@testing-library/svelte';
import { get } from 'svelte/store';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import type { Decision } from '#lib/api';
import { loadDraft, saveDraft } from '#lib/drafts';
import { lost } from '#lib/events';
import {
	accept,
	alertText,
	answered,
	BLUE,
	bodies,
	BUSY_STORE,
	button,
	changed,
	confirmMock,
	count,
	DISMISS,
	dismissed,
	expectNewBetween,
	expectNothingNew,
	expectScrolledTo,
	failure,
	FENCE,
	field,
	followUp,
	FULL_DISK,
	GATE,
	heading,
	hold,
	INBOX,
	isAfter,
	MAST,
	NOT_SENT,
	NOTICE,
	notice,
	pageText,
	press,
	queryField,
	readOf,
	ready,
	REPLY,
	seen,
	SEND_AGAIN,
	serve,
	serveAll,
	SHED,
	show,
	startApp,
	stopApp,
	stream,
	type,
	wait,
	WHITE
} from '#lib/fake-decision';
import { refresh } from '#lib/inbox';
import { load } from './+page';
import DecisionPage from './+page.svelte';

const { goto } = vi.hoisted(() => ({
	goto: vi.fn<(address: string, options?: object) => Promise<void>>()
}));
vi.mock('$app/navigation', () => ({
	goto,
	beforeNavigate: () => {},
	afterNavigate: () => {}
}));

const page = $state({ url: new URL(location.href) });
vi.mock('$app/state', () => ({
	get page() {
		return page;
	}
}));

function open({ id }: Decision) {
	return render(DecisionPage, { props: { data: { id } } });
}

/** Opens the page and waits until the decision is on the screen. */
async function openSeen(one: Decision) {
	const result = open(one);
	await seen(one);
	return result;
}

beforeEach(async () => {
	goto.mockReset();
	goto.mockResolvedValue(undefined);
	await startApp();
});
afterEach(stopApp);

it('load_gives_the_id_of_the_address_and_reads_nothing', async () => {
	serveAll(GATE, FENCE);
	const fetchMock = vi.fn(fetch);
	vi.stubGlobal('fetch', fetchMock);

	for (const id of ['a1', 'b2']) {
		const event = { params: { id } } as Parameters<typeof load>[0];
		expect(await load(event)).toEqual({ id });
	}

	expect(fetchMock).not.toHaveBeenCalled();
});

it('after_reply_stays_in_project', async () => {
	serveAll(MAST, GATE, FENCE, SHED);
	saveDraft('b2', 'Two metres', 1);
	saveDraft('a12', 'Yes', 1);
	await openSeen(GATE);
	serve(REPLY, accept(answered(GATE, 'Green'), MAST, FENCE, SHED));

	await type('Green');
	await press('Reply');

	await waitFor(() => expect(goto).toHaveBeenCalled());
	await wait();
	expect(goto.mock.calls).toEqual([['/decision/b2', { replace: true }]]);
	expect(bodies(REPLY)).toEqual([{ id: 'a1', revision: 1, text: 'Green' }]);
	expect(count(DISMISS)).toBe(0);
	expect(confirmMock).not.toHaveBeenCalled();
	expect(loadDraft('a1')).toBeNull();
	expect(loadDraft('b2')).toEqual({ text: 'Two metres', revision: 1 });
	expect(loadDraft('a12')).toEqual({ text: 'Yes', revision: 1 });
});

it('after_the_last_item_of_the_list_an_earlier_one_of_the_project_opens', async () => {
	const fence = followUp(FENCE, WHITE);
	serveAll(MAST, GATE, fence);
	await openSeen(fence);
	serve(REPLY, accept(answered(fence, 'Two metres'), MAST, GATE));

	await type('Two metres');
	await press('Reply');

	await waitFor(() => expect(goto).toHaveBeenCalled());
	expect(goto.mock.calls).toEqual([['/decision/a1', { replace: true }]]);
	expect(bodies(REPLY)).toEqual([{ id: 'b2', revision: 2, text: 'Two metres' }]);
});

it('after_last_item_returns_to_inbox_at_project', async () => {
	// The fence is on the list, but it is done. The mast waits in another project.
	serveAll(MAST, GATE, FENCE);
	await refresh();
	serveAll(MAST, GATE);
	await openSeen(GATE);
	serve(REPLY, accept(answered(GATE, 'Red'), MAST));

	await type('Red');
	await press('Reply');

	await waitFor(() => expect(goto).toHaveBeenCalled());
	await wait();
	expect(goto.mock.calls).toEqual([['/#project-p-garden', { replace: true }]]);
});

it('changed_request_keeps_text_and_says_so', async () => {
	serveAll(GATE, FENCE);
	await openSeen(GATE);
	await type('Green');
	serveAll(followUp(GATE, BLUE), FENCE);
	serve(REPLY, changed);

	await press('Reply');

	await waitFor(() => expect(notice()).toBe(SEND_AGAIN));
	expectNewBetween(GATE.messages[0], BLUE);
	expectScrolledTo(GATE.messages[0], BLUE);
	expect(field().value).toBe('Green');
	expect(loadDraft('a1')?.text).toBe('Green');
	expect(goto).not.toHaveBeenCalled();

	await ready();
	serve(REPLY, accept(answered(followUp(GATE, BLUE), 'Green'), FENCE));
	await press('Reply');
	await waitFor(() => expect(goto).toHaveBeenCalledWith('/decision/b2', { replace: true }));
	expect(bodies(REPLY)).toEqual([
		{ id: 'a1', revision: 1, text: 'Green' },
		{ id: 'a1', revision: 2, text: 'Green' }
	]);
	await waitFor(() => expectNothingNew());
});

it('failed_reply_keeps_text_and_shows_reason', async () => {
	serveAll(GATE, FENCE);
	await openSeen(GATE);
	expect(alertText()).toBeNull();
	await type('Green, but dark');

	for (const reason of [BUSY_STORE, FULL_DISK]) {
		serve(REPLY, failure(reason));
		await press('Reply');
		await waitFor(() => expect(alertText()).toBe(reason));
		await ready();
		expect(field().value).toBe('Green, but dark');
		expect(loadDraft('a1')).toEqual({ text: 'Green, but dark', revision: 1 });
		expectNothingNew();
	}
	await wait();
	expect(goto).not.toHaveBeenCalled();
	// The server gave an answer, so the connection is not lost.
	expect(get(lost)).toBe(false);

	serve(REPLY, accept(answered(GATE, 'Green, but dark'), FENCE));
	await press('Reply');
	await waitFor(() => expect(goto).toHaveBeenCalledTimes(1));
	expect(count(REPLY)).toBe(3);
});

it('dismiss_asks_first', async () => {
	const gate = followUp(GATE, BLUE);
	serveAll(gate, FENCE);
	await openSeen(gate);
	await type('Green');
	confirmMock.mockReturnValue(false);

	await press('Dismiss');
	await wait();

	expect(confirmMock.mock.calls).toEqual([['Dismiss this question? The agent gets no answer.']]);
	expect(count(DISMISS)).toBe(0);
	expect(goto).not.toHaveBeenCalled();
	expect(field().value).toBe('Green');
	expect(loadDraft('a1')).toEqual({ text: 'Green', revision: 2 });

	confirmMock.mockReturnValue(true);
	serve(DISMISS, accept(dismissed(gate), FENCE));
	await press('Dismiss');

	await waitFor(() => expect(goto).toHaveBeenCalled());
	expect(goto.mock.calls).toEqual([['/decision/b2', { replace: true }]]);
	expect(confirmMock).toHaveBeenCalledTimes(2);
	expect(bodies(DISMISS)).toEqual([{ id: 'a1', revision: 2 }]);
	expect(count(REPLY)).toBe(0);
	expect(loadDraft('a1')).toBeNull();
});

it('answered_decision_has_no_field', async () => {
	const reply = '<b>Green</b> & *not* red';
	serveAll(answered(GATE, reply), FENCE);

	await openSeen(GATE);

	expect(pageText()).toContain('Answered.');
	// The reply is plain text, not HTML and not Markdown.
	expect(pageText()).toContain(reply);
	expect(pageText()).not.toContain('Dismissed.');
	expect(pageText()).not.toContain(NOT_SENT);
	expect(screen.getByText(GATE.messages[0])).toBeTruthy();
	expect(queryField()).toBeNull();
	expect(screen.queryByRole('button', { name: 'Reply' })).toBeNull();
	expect(screen.queryByRole('button', { name: 'Dismiss' })).toBeNull();
});

it('dismissed_decision_has_no_field', async () => {
	serveAll(dismissed(MAST), FENCE);

	await openSeen(MAST);

	expect(pageText()).toContain('Dismissed.');
	expect(pageText()).not.toContain('Answered.');
	expect(queryField()).toBeNull();
	expect(screen.queryByRole('button', { name: 'Reply' })).toBeNull();
	expect(screen.queryByRole('button', { name: 'Dismiss' })).toBeNull();
});

it('header_names_repository_and_branch', async () => {
	serveAll(GATE, MAST, SHED);
	const places: [Decision, string][] = [
		[GATE, 'garden-tools (feature/gate)'],
		[MAST, 'weather-station'],
		[SHED, 'No project']
	];

	for (const [one, place] of places) {
		const { unmount } = await openSeen(one);
		expect(screen.getByText(place).closest('header')).not.toBeNull();
		expect(document.title).toBe(`${one.title} - Waypoint`);
		expect(screen.getByRole('link', { name: 'Back' }).getAttribute('href')).toBe('/');
		// The layout owns the one <main>.
		expect(screen.queryByRole('main')).toBeNull();
		unmount();
	}
});

it('question_with_script_tag_runs_no_script', async () => {
	const gate: Decision = {
		...GATE,
		title: 'Keep <script>window.scriptRan = true</script> in the page?',
		messages: [
			'Before <script>window.scriptRan = true</script> after, in **bold**',
			'Look: <img src="x" onerror="window.scriptRan = true"> here',
			'[A link](javascript:window.scriptRan=true)',
			'Blue is **cheap** <script>window.scriptRan = true</script>'
		],
		revision: 4
	};
	serveAll(gate);

	const { container } = await openSeen(gate);

	const unsafe = 'script, iframe, [onerror], [href^="javascript"]';
	expect([...container.querySelectorAll(unsafe)]).toEqual([]);
	expect('scriptRan' in window).toBe(false);
	expect(pageText()).toContain('Before');
	expect(pageText()).toContain('A link');
	// The rest of each message is still Markdown, also in a follow-up.
	expect(screen.getByText('bold').tagName).toBe('STRONG');
	expect(screen.getByText('cheap').tagName).toBe('STRONG');
});

it('pending_decision_shows_its_age_and_all_messages_in_order', async () => {
	const gate = followUp(GATE, BLUE, WHITE);
	serveAll(gate, MAST);
	const { unmount } = await openSeen(gate);

	const [first, second, third] = gate.messages.map((text) => screen.getByText(text));
	expect(isAfter(second, first)).toBe(true);
	expect(isAfter(third, second)).toBe(true);
	expect(pageText()).toContain('12 min');
	// Without a draft the person sees all of them for the first time.
	expectNothingNew();
	expect(field().value).toBe('');
	expect(pageText()).not.toContain('Answered.');
	expect(pageText()).not.toContain('Dismissed.');
	// Without "post" the browser puts the text in the address when the handler does not run.
	expect(field().form?.getAttribute('method')).toBe('post');
	expect(button('Reply').type).toBe('submit');
	unmount();

	await openSeen(MAST);
	expect(pageText()).toContain('3 h');
	expect(pageText()).not.toContain('12 min');
});

it('page_says_loading_before_the_first_answer', async () => {
	const first = hold(readOf(GATE));
	open(GATE);
	await wait();

	expect(heading()).toBe('Decision');
	expect(document.title).toBe('Decision - Waypoint');
	expect(pageText()).toContain('Loading...');
	expect(queryField()).toBeNull();
	expect(screen.queryByRole('button', { name: 'Try again' })).toBeNull();

	first.resolve(show(GATE));
	await seen(GATE);
	expect(pageText()).not.toContain('Loading...');
	expect(field().value).toBe('');
});

it('failed_first_read_shows_the_reason_and_try_again', async () => {
	serve(readOf(GATE), failure(BUSY_STORE));
	open(GATE);
	await waitFor(() => expect(pageText()).toContain(BUSY_STORE));
	expect(pageText()).not.toContain('Loading...');
	expect(heading()).toBe('Decision');
	expect(queryField()).toBeNull();

	serve(readOf(GATE), failure(FULL_DISK));
	await waitFor(() => expect(button('Try again').disabled).toBe(false));
	await press('Try again');
	await waitFor(() => expect(pageText()).toContain(FULL_DISK));
	expect(pageText()).not.toContain(BUSY_STORE);

	serve(readOf(GATE), show(GATE));
	await waitFor(() => expect(button('Try again').disabled).toBe(false));
	await press('Try again');
	await seen(GATE);
	expect(field()).toBeTruthy();
	expect(pageText()).not.toContain(FULL_DISK);
	expect(screen.queryByRole('button', { name: 'Try again' })).toBeNull();
});

it('key_press_reads_nothing', async () => {
	serveAll(GATE, FENCE);
	await openSeen(GATE);
	const before = [count(readOf(GATE)), count(INBOX)];

	for (const text of ['G', 'Gr', 'Green', '', 'R']) {
		await type(text);
		await wait(5);
		expect(field().value).toBe(text);
	}
	await wait();

	expect([count(readOf(GATE)), count(INBOX)]).toEqual(before);
});

it('draft_is_kept_after_a_new_render', async () => {
	const gate = followUp(GATE, BLUE);
	serveAll(gate, SHED);
	const { unmount } = await openSeen(gate);
	await type('Gre');
	await type(' Green\nor blue ');
	expect(loadDraft('a1')).toEqual({ text: ' Green\nor blue ', revision: 2 });
	unmount();

	const other = await openSeen(SHED);
	expect(field().value).toBe('');
	other.unmount();

	await openSeen(gate);
	expect(field().value).toBe(' Green\nor blue ');
	// The draft was written for the revision on the screen.
	expectNothingNew();
	await type('');
	expect(loadDraft('a1')).toBeNull();
});

it('closed_decision_drops_its_draft_and_shows_the_text', async () => {
	saveDraft('a1', 'Green', 1);
	saveDraft('a12', 'Yes', 1);
	serveAll(answered(GATE, 'Red'));

	await openSeen(GATE);

	expect(loadDraft('a1')).toBeNull();
	expect(loadDraft('a12')).toEqual({ text: 'Yes', revision: 1 });
	expect(queryField()).toBeNull();
	expect(isAfter(screen.getByText('Green'), screen.getByText(NOT_SENT))).toBe(true);
});

it('person_learns_that_the_device_does_not_keep_the_text', async () => {
	const NOT_KEPT = 'This device does not keep your text. Send it before you leave.';
	serveAll(GATE, FENCE);
	const { rerender } = await openSeen(GATE);
	await type('Gr');
	const refusal = vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => {
		throw new DOMException('Refused.', 'QuotaExceededError');
	});
	expect(screen.queryByText(NOT_KEPT)).toBeNull();

	await type('Green');
	expect(isAfter(screen.getByText(NOT_KEPT), field())).toBe(true);
	expect(field().value).toBe('Green');

	// The warning is about the text of this visit only.
	await rerender({ data: { id: 'b2' } });
	await seen(FENCE);
	expect(screen.queryByText(NOT_KEPT)).toBeNull();

	await type('Two');
	expect(screen.getByText(NOT_KEPT)).toBeTruthy();
	refusal.mockRestore();
	await type('Two metres');
	expect(screen.queryByText(NOT_KEPT)).toBeNull();
	expect(loadDraft('b2')?.text).toBe('Two metres');

	// Without a text there is nothing to lose, also when the old draft cannot go away.
	vi.spyOn(Storage.prototype, 'removeItem').mockImplementation(() => {
		throw new DOMException('Refused.', 'SecurityError');
	});
	await type('');
	expect(screen.queryByText(NOT_KEPT)).toBeNull();
});

it('answer_that_is_no_decision_keeps_the_draft', async () => {
	saveDraft('a1', 'Green', 1);
	serve(readOf(GATE), () => new Response('{}'));
	open(GATE);
	await waitFor(() => expect(alertText()).toBe('The app cannot read the answer of the server.'));
	expect(loadDraft('a1')).toEqual({ text: 'Green', revision: 1 });

	serve(readOf(GATE), show(GATE));
	await press('Try again');
	await seen(GATE);
	expect(field().value).toBe('Green');
});

it('follow_up_shows_by_itself_when_the_field_is_empty', async () => {
	serveAll(GATE, FENCE);
	await openSeen(GATE);
	const before = count(INBOX);
	serveAll(followUp(GATE, BLUE), FENCE);

	stream().change('inbox');

	await waitFor(() => expect(notice()).toBe(NOTICE));
	expectNewBetween(GATE.messages[0], BLUE);
	await waitFor(() => expect(count(INBOX)).toBeGreaterThan(before));

	// The mark stays while the person writes, and the text belongs to the new revision.
	await type('Blue');
	expect(loadDraft('a1')).toEqual({ text: 'Blue', revision: 2 });
	expectNewBetween(GATE.messages[0], BLUE);
});

it.each<[string, Decision, string]>([
	['answered', answered(GATE, 'Dark red'), 'Answered.'],
	['dismissed', dismissed(GATE), 'Dismissed.']
])('decision_closed_elsewhere_shows_its_state_by_itself: %s', async (_case, closed, state) => {
	serveAll(GATE, FENCE);
	await openSeen(GATE);
	expect(field().value).toBe('');
	serveAll(closed, FENCE);

	stream().change('inbox');

	await waitFor(() => expect(pageText()).toContain(state));
	if (closed.reply) expect(pageText()).toContain(closed.reply);
	expect(heading()).toBe(GATE.title);
	expect(queryField()).toBeNull();
	expect(screen.queryByRole('button', { name: 'Reply' })).toBeNull();
	expect(screen.queryByRole('button', { name: 'Dismiss' })).toBeNull();
	expect(pageText()).not.toContain(NOT_SENT);
	await wait();
	expect(goto).not.toHaveBeenCalled();
});

it('follow_up_waits_while_the_field_has_a_text', async () => {
	serveAll(GATE, FENCE);
	await openSeen(GATE);
	await type('Green');
	const before = count(readOf(GATE));
	serveAll(followUp(GATE, BLUE), FENCE);

	stream().change('inbox');
	await wait();
	expect(count(readOf(GATE))).toBe(before);
	expect(screen.queryByText(BLUE)).toBeNull();
	expectNothingNew();
	await type('Gre');
	await wait();
	expect(count(readOf(GATE))).toBe(before);

	await type('');
	await waitFor(() => expect(notice()).toBe(NOTICE));
	expectNewBetween(GATE.messages[0], BLUE);
});

it('answer_that_comes_after_the_first_key_press_is_dropped', async () => {
	serveAll(GATE, FENCE);
	await openSeen(GATE);
	const before = count(readOf(GATE));
	const answer = hold(readOf(GATE));
	stream().change('inbox');
	await waitFor(() => expect(count(readOf(GATE))).toBe(before + 1));

	await type('G');
	answer.resolve(show(followUp(GATE, BLUE)));
	await wait();
	expect(screen.queryByText(BLUE)).toBeNull();
	expectNothingNew();
	expect(field().value).toBe('G');

	await type('');
	await waitFor(() => expectNewBetween(GATE.messages[0], BLUE));
	expect(count(readOf(GATE))).toBe(before + 2);
});

it('draft_of_an_older_revision_marks_what_is_new', async () => {
	saveDraft('a1', 'Green', 1);
	const gate = followUp(GATE, BLUE, WHITE);
	serveAll(gate);

	await openSeen(gate);

	expect(field().value).toBe('Green');
	expect(notice()).toBe(NOTICE);
	expectNewBetween(GATE.messages[0], BLUE);
});

it('mark_stays_at_the_first_of_all_new_messages', async () => {
	const gate = followUp(GATE, WHITE);
	serveAll(gate);
	await openSeen(gate);

	// Two at once, then one more.
	serveAll(followUp(gate, BLUE, 'Or grey?'));
	stream().change('inbox');
	await waitFor(() => expect(screen.queryByText('Or grey?')).not.toBeNull());
	expectNewBetween(WHITE, BLUE);
	serveAll(followUp(gate, BLUE, 'Or grey?', 'Or black?'));
	stream().change('inbox');
	await waitFor(() => expect(screen.queryByText('Or black?')).not.toBeNull());

	expectNewBetween(WHITE, BLUE);
	expect(notice()).toBe(NOTICE);
});

it('second_decision_in_the_same_page_starts_fresh', async () => {
	saveDraft('b2', 'Two metres', 1);
	serveAll(GATE, FENCE, MAST);
	const { rerender } = await openSeen(GATE);
	serveAll(followUp(GATE, BLUE), FENCE, MAST);
	stream().change('inbox');
	await waitFor(() => expect(notice()).toBe(NOTICE));
	await type('Green');

	await rerender({ data: { id: 'b2' } });
	await seen(FENCE);
	expect(field().value).toBe('Two metres');
	expect(screen.queryByText(GATE.messages[0])).toBeNull();
	expectNothingNew();

	await rerender({ data: { id: 'c3' } });
	await seen(MAST);
	expect(field().value).toBe('');
	expect(document.title).toBe(`${MAST.title} - Waypoint`);

	await rerender({ data: { id: 'a1' } });
	await seen(GATE);
	expect(field().value).toBe('Green');
	expectNothingNew();
	expect(loadDraft('b2')).toEqual({ text: 'Two metres', revision: 1 });
});

it.each([
	['answer', show(GATE)],
	['failure', failure(BUSY_STORE)]
])('late_%s_for_the_first_decision_does_not_change_the_second_one', async (_case, answer) => {
	serveAll(FENCE);
	const late = hold(readOf(GATE));
	const { rerender } = open(GATE);
	await waitFor(() => expect(count(readOf(GATE))).toBe(1));
	await rerender({ data: { id: 'b2' } });
	await seen(FENCE);

	late.resolve(answer);
	await wait();

	expect(heading()).toBe(FENCE.title);
	expect(screen.getByText(FENCE.messages[0])).toBeTruthy();
	expect(pageText()).not.toContain(BUSY_STORE);
	expect(field()).toBeTruthy();
});

it('failed_later_read_keeps_the_decision_and_shows_the_reason', async () => {
	serveAll(GATE);
	// The list only serves the flow: its own failure has no message.
	serve(INBOX, failure('The list is broken.'));
	await openSeen(GATE);
	expect(alertText()).toBeNull();

	for (const reason of [BUSY_STORE, FULL_DISK]) {
		serve(readOf(GATE), failure(reason));
		stream().change('inbox');
		await waitFor(() => expect(pageText()).toContain(reason));
		expect(heading()).toBe(GATE.title);
		expect(screen.getByText(GATE.messages[0])).toBeTruthy();
		expect(field()).toBeTruthy();
	}
	expect(pageText()).not.toContain('The list is broken.');

	// A good read removes the reason of the read before it.
	serve(readOf(GATE), show(GATE));
	stream().change('inbox');
	await waitFor(() => expect(pageText()).not.toContain(FULL_DISK));
	expect(alertText()).toBeNull();
	expect(field()).toBeTruthy();
});

it('reason_of_a_read_does_not_show_while_the_connection_is_lost', async () => {
	serveAll(GATE);
	await openSeen(GATE);
	const before = count(readOf(GATE));
	const answer = hold(readOf(GATE));
	stream().change('inbox');
	await waitFor(() => expect(count(readOf(GATE))).toBe(before + 1));

	stream().fail();
	answer.resolve(failure(BUSY_STORE));
	await wait();

	expect(get(lost)).toBe(true);
	expect(pageText()).not.toContain(BUSY_STORE);
	expect(screen.getByText(GATE.messages[0])).toBeTruthy();
});

it('page_that_is_gone_reads_no_more', async () => {
	serveAll(GATE, FENCE);
	const { unmount } = await openSeen(GATE);
	const before = count(readOf(GATE));

	unmount();
	stream().change('inbox');
	await wait();

	expect(count(readOf(GATE))).toBe(before);
});
