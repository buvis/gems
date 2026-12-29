// Decision page tests for a send that does not go the plain way: a double press, a person who
// leaves, a request that changed or closed, no connection, and an inbox that is not read yet.
import { render, screen, waitFor } from '@testing-library/svelte';
import { get } from 'svelte/store';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import type { Decision } from '#lib/api';
import { loadDraft } from '#lib/drafts';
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
	DISMISS_AGAIN,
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
	list,
	MAST,
	noNetwork,
	NOT_SENT,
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
	SESSION,
	SHED,
	show,
	startApp,
	stopApp,
	stream,
	success,
	type,
	wait,
	WHITE,
	type Answer
} from '#lib/fake-decision';
import { inbox } from '#lib/inbox';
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

/** Opens the page and waits until the decision is on the screen. */
async function openSeen(one: Decision) {
	const result = render(DecisionPage, { props: { data: { id: one.id } } });
	await seen(one);
	return result;
}

/** The person sends the text, and the server does not answer yet. */
async function sendAndWait(text: string) {
	const send = hold(REPLY);
	await type(text);
	await press('Reply');
	await waitFor(() => expect(count(REPLY)).toBe(1));
	return send;
}

function isDone({ id }: Decision) {
	const items = get(inbox)?.groups.flatMap((group) => group.items) ?? [];
	return items.find((item) => item.id === `decision:${id}`)?.done;
}

beforeEach(async () => {
	goto.mockReset();
	goto.mockResolvedValue(undefined);
	await startApp();
});
afterEach(stopApp);

it('double_press_sends_once', async () => {
	serveAll(GATE, FENCE);
	await openSeen(GATE);
	await type('Green');
	const send = hold(REPLY);
	const [reply, dismiss] = [button('Reply'), button('Dismiss')];
	const form = field().form as HTMLFormElement;
	const fieldset = field().closest('fieldset') as HTMLFieldSetElement;
	expect(fieldset.disabled).toBe(false);
	expect(fieldset.contains(reply) && fieldset.contains(dismiss)).toBe(true);

	// Before the page can draw the buttons as off.
	reply.click();
	reply.click();
	form.requestSubmit();
	form.requestSubmit();
	await waitFor(() => expect(fieldset.disabled).toBe(true));
	// And after it.
	form.requestSubmit();
	reply.click();
	dismiss.click();
	await wait();
	expect(count(REPLY)).toBe(1);
	expect(count(DISMISS)).toBe(0);
	expect(confirmMock).not.toHaveBeenCalled();

	send.resolve(success);
	await waitFor(() => expect(goto).toHaveBeenCalled());
	await wait();
	expect(goto).toHaveBeenCalledTimes(1);
	expect(count(REPLY)).toBe(1);
});

it('dismissal_locks_the_whole_form', async () => {
	serveAll(GATE, FENCE);
	await openSeen(GATE);
	await type('Green');
	const send = hold(DISMISS);
	const [reply, dismiss] = [button('Reply'), button('Dismiss')];
	const form = field().form as HTMLFormElement;
	const fieldset = field().closest('fieldset') as HTMLFieldSetElement;

	// Before the page can draw the buttons as off.
	dismiss.click();
	dismiss.click();
	reply.click();
	form.requestSubmit();
	await waitFor(() => expect(fieldset.disabled).toBe(true));
	// And after it.
	dismiss.click();
	reply.click();
	form.requestSubmit();
	await wait();
	expect(fieldset.disabled).toBe(true);
	expect(confirmMock).toHaveBeenCalledTimes(1);
	expect(count(DISMISS)).toBe(1);
	expect(count(REPLY)).toBe(0);

	send.resolve(success);
	await waitFor(() => expect(goto).toHaveBeenCalled());
	await wait();
	expect(goto).toHaveBeenCalledTimes(1);
	expect(count(DISMISS)).toBe(1);
	expect(count(REPLY)).toBe(0);
});

it('reply_of_more_lines_is_sent_without_a_change', async () => {
	const text = '  Green\nor blue\n\nbut not red ';
	serveAll(GATE, FENCE);
	await openSeen(GATE);
	serve(REPLY, accept(answered(GATE, text.trim()), FENCE));

	await type(text);
	await press('Reply');

	await waitFor(() => expect(goto).toHaveBeenCalled());
	expect(bodies(REPLY)).toEqual([{ id: 'a1', revision: 1, text }]);
	expect(loadDraft('a1')).toBeNull();
});

it.each<[string, Answer, string | null]>([
	['success', success, null],
	['changed_request', changed, 'Green'],
	['failure', failure(BUSY_STORE), 'Green']
])('person_who_left_during_the_send_keeps_the_next_page: %s', async (_case, answer, draft) => {
	serveAll(GATE, FENCE);
	const { rerender } = await openSeen(GATE);
	const send = await sendAndWait('Green');
	await rerender({ data: { id: 'b2' } });
	await seen(FENCE);
	// The send of the first decision does not lock the second one.
	expect(field().closest('fieldset')?.disabled).toBe(false);
	await type('Two metres');
	serve(readOf(GATE), show(followUp(GATE, BLUE)));
	const before = count(readOf(GATE));

	send.resolve(answer);
	await wait();

	expect(goto).not.toHaveBeenCalled();
	expect(heading()).toBe(FENCE.title);
	expect(field().value).toBe('Two metres');
	expect(field().closest('fieldset')?.disabled).toBe(false);
	expect(alertText()).toBeNull();
	expectNothingNew();
	expect(count(readOf(GATE))).toBe(before);
	// Only a success removes the draft and marks the item of the first decision.
	expect(loadDraft('a1')?.text ?? null).toBe(draft);
	expect(isDone(GATE)).toBe(draft === null);
	expect(isDone(FENCE)).toBe(false);
	expect(loadDraft('b2')).toEqual({ text: 'Two metres', revision: 1 });
});

it('success_after_the_page_is_gone_opens_nothing', async () => {
	serveAll(GATE, FENCE);
	const { unmount } = await openSeen(GATE);
	const send = await sendAndWait('Green');
	unmount();

	send.resolve(success);
	await wait();

	expect(goto).not.toHaveBeenCalled();
	expect(loadDraft('a1')).toBeNull();
	expect(isDone(GATE)).toBe(true);
});

it('late_success_keeps_the_newer_text_of_a_second_visit', async () => {
	serveAll(GATE, FENCE);
	const { rerender } = await openSeen(GATE);
	const send = await sendAndWait('Green');
	await rerender({ data: { id: 'b2' } });
	await seen(FENCE);
	await rerender({ data: { id: 'a1' } });
	await seen(GATE);
	expect(field().value).toBe('Green');
	await type('Green and blue');

	send.resolve(success);
	await wait();

	expect(loadDraft('a1')).toEqual({ text: 'Green and blue', revision: 1 });
	expect(field().value).toBe('Green and blue');
	expect(goto).not.toHaveBeenCalled();
});

it('changed_request_keeps_text_and_says_to_dismiss_again', async () => {
	serveAll(GATE, FENCE);
	await openSeen(GATE);
	await type('Green');
	const gate = followUp(GATE, BLUE, WHITE);
	serveAll(gate, FENCE);
	serve(DISMISS, changed);

	await press('Dismiss');

	await waitFor(() => expect(notice()).toBe(DISMISS_AGAIN));
	expectNewBetween(GATE.messages[0], BLUE);
	expectScrolledTo(GATE.messages[0], BLUE);
	expect(field().value).toBe('Green');
	expect(goto).not.toHaveBeenCalled();

	await ready();
	serve(DISMISS, accept(dismissed(gate), FENCE));
	await press('Dismiss');
	await waitFor(() => expect(goto).toHaveBeenCalledWith('/decision/b2', { replace: true }));
	expect(bodies(DISMISS)).toEqual([
		{ id: 'a1', revision: 1 },
		{ id: 'a1', revision: 3 }
	]);
});

it.each<[string, Decision]>([
	['Answered.', answered(GATE, 'Green')],
	['Dismissed.', dismissed(GATE)]
])('closed_request_shows_the_text_that_was_not_sent: %s', async (state, closed) => {
	serveAll(GATE, FENCE);
	await openSeen(GATE);
	await type('Green, please');
	serveAll(closed, FENCE);
	serve(REPLY, changed);

	await press('Reply');

	await waitFor(() => expect(pageText()).toContain(state));
	expect(isAfter(screen.getByText('Green, please'), screen.getByText(NOT_SENT))).toBe(true);
	expect(queryField()).toBeNull();
	expect(loadDraft('a1')).toBeNull();
	await wait();
	expect(goto).not.toHaveBeenCalled();
});

it('text_that_differs_from_the_reply_only_by_spaces_was_sent', async () => {
	serveAll(GATE, FENCE);
	await openSeen(GATE);
	await type(' Green \n');
	// The server has the same reply without the spaces, for example from another device.
	serveAll(answered(GATE, 'Green'), FENCE);
	serve(REPLY, changed);

	await press('Reply');

	await waitFor(() => expect(pageText()).toContain('Answered.'));
	expect(pageText()).toContain('Green');
	expect(pageText()).not.toContain(NOT_SENT);
	// The server cuts the spaces, not the page.
	expect(bodies(REPLY)).toEqual([{ id: 'a1', revision: 1, text: ' Green \n' }]);
});

it('refused_send_during_a_read_shows_the_newer_answer', async () => {
	serveAll(GATE, FENCE);
	await openSeen(GATE);
	const before = count(readOf(GATE));
	const old = hold(readOf(GATE));
	stream().change('inbox');
	await waitFor(() => expect(count(readOf(GATE))).toBe(before + 1));
	serveAll(followUp(GATE, BLUE), FENCE);
	serve(REPLY, changed);
	await type('Green');
	await press('Reply');
	await waitFor(() => expect(count(REPLY)).toBe(1));
	await wait();

	// This read started before the refusal, so its answer does not have the follow-up.
	old.resolve(show(GATE));

	await waitFor(() => expect(notice()).toBe(SEND_AGAIN));
	expectNewBetween(GATE.messages[0], BLUE);
	expect(field().value).toBe('Green');
	expect(loadDraft('a1')?.text).toBe('Green');
	expect(count(readOf(GATE))).toBe(before + 2);
});

it('failed_read_after_a_refused_send_shows_its_reason', async () => {
	serveAll(GATE, FENCE);
	await openSeen(GATE);
	await type('Green');
	serve(REPLY, changed);
	serve(readOf(GATE), failure(FULL_DISK));

	await press('Reply');

	await waitFor(() => expect(pageText()).toContain(FULL_DISK));
	await ready();
	expect(heading()).toBe(GATE.title);
	expect(field().value).toBe('Green');
	expect(loadDraft('a1')?.text).toBe('Green');
	expect(goto).not.toHaveBeenCalled();
});

it('reply_without_a_connection_keeps_text_and_marks_the_connection_as_lost', async () => {
	serveAll(GATE, FENCE);
	await openSeen(GATE);
	await type('Green');
	expect(get(lost)).toBe(false);
	serve(REPLY, noNetwork);
	serve(SESSION, noNetwork);

	await press('Reply');

	await waitFor(() => expect(alertText()).toBe('No connection.'));
	await waitFor(() => expect(get(lost)).toBe(true));
	expect(field().value).toBe('Green');
	expect(loadDraft('a1')).toEqual({ text: 'Green', revision: 1 });
	expect(goto).not.toHaveBeenCalled();
});

it.each<[string, Answer, string, boolean]>([
	['reason_of_the_server', failure(BUSY_STORE), BUSY_STORE, false],
	['no_connection', noNetwork, 'No connection.', true]
])('failed_dismissal_keeps_text_and_shows_reason: %s', async (_case, answer, reason, isLost) => {
	serveAll(GATE, FENCE);
	await openSeen(GATE);
	await type('Green');
	expect(get(lost)).toBe(false);
	serve(DISMISS, answer);
	serve(SESSION, noNetwork);

	await press('Dismiss');

	await waitFor(() => expect(alertText()).toBe(reason));
	await ready();
	await wait();
	expect(alertText()).toBe(reason);
	expect(get(lost)).toBe(isLost);
	expect(field().value).toBe('Green');
	expect(loadDraft('a1')).toEqual({ text: 'Green', revision: 1 });
	expect(count(DISMISS)).toBe(1);
	expect(count(REPLY)).toBe(0);
	expect(goto).not.toHaveBeenCalled();
});

it.each<[string, Decision, Answer, string]>([
	['next_item', GATE, list(MAST, FENCE), '/decision/b2'],
	['no_item_of_the_project', GATE, list(MAST), '/#project-p-garden'],
	['failure', SHED, failure(FULL_DISK), '/#project-none']
])('inbox_that_was_never_read_is_read_after_the_reply: %s', async (_case, one, answer, address) => {
	serveAll(one);
	serve(INBOX, failure(BUSY_STORE));
	await openSeen(one);
	expect(get(inbox)).toBeNull();
	const read = hold(INBOX);
	const before = count(INBOX);
	serve(REPLY, success);

	await type('Green');
	await press('Reply');
	await waitFor(() => expect(count(INBOX)).toBe(before + 1));
	await wait();
	expect(goto).not.toHaveBeenCalled();

	read.resolve(answer);
	await waitFor(() => expect(goto).toHaveBeenCalled());
	await wait();
	expect(goto.mock.calls).toEqual([[address, { replace: true }]]);
	expect(alertText()).toBeNull();
});
