// Inbox rules: what stays still on the screen, which item is next, and which answer
// of the server counts after an action of the person.
import { get } from 'svelte/store';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import type { Inbox, Item, Project } from './api';
import type { ShownGroup } from './inbox';

vi.mock('$app/navigation', () => ({ goto: vi.fn() }));

function frozen<T>(value: T): T {
	if (typeof value === 'object' && value !== null) {
		Object.values(value).forEach(frozen);
		Object.freeze(value);
	}
	return value;
}

function project(id: string, branch = 'spring'): Project {
	return { id, repository: `example/${id}`, branch, name: `Name of ${id}` };
}

function item(name: string, projectId: string, changes: Partial<Item> = {}): Item {
	return {
		id: `decision:${name}`,
		kind: 'decision',
		title: `Title of ${name}`,
		created: 1798454912104,
		project: projectId,
		decision: { id: name, revision: 1 },
		...changes
	};
}

function group(record: Project, ...items: (string | Item)[]): Inbox['groups'][number] {
	return {
		project: record,
		items: items.map((entry) => (typeof entry === 'string' ? item(entry, record.id) : entry))
	};
}

function inboxOf(...groups: Inbox['groups']): Inbox {
	return frozen({ count: groups.flatMap(({ items }) => items).length, groups });
}

/** The groups as a list on the screen; the named items are done. */
function listOf(live: Inbox, ...done: string[]): ShownGroup[] {
	return frozen(
		live.groups.map((entry) => ({
			project: entry.project,
			items: entry.items.map((one) => ({ ...one, done: done.includes(one.decision.id) }))
		}))
	);
}

// The ids share their start, so a rule that compares only a part of an id fails.
const OLD = project('teapot-old');
const TEAPOT = project('teapot');
const NONE: Project = { id: 'none', repository: null, branch: null, name: null };
const EMPTY = inboxOf();
const FIRST = inboxOf(group(OLD, 'a1', 'a2', 'a10'), group(TEAPOT, 'b1', 'b2', 'b3'));

// The next answer: another order, "a2" is gone, "b1" changed, "a100" and "b4" are new.
const B1_CHANGED = item('b1', 'teapot', {
	title: 'A better title',
	decision: { id: 'b1', revision: 3 }
});
const SECOND = inboxOf(
	group(TEAPOT, 'b4', 'b3', 'b2', B1_CHANGED),
	group(OLD, 'a100', 'a10', 'a1')
);
const SECOND_ON_FIRST = listOf(
	inboxOf(group(OLD, 'a1', 'a2', 'a10'), group(TEAPOT, B1_CHANGED, 'b2', 'b3')),
	'a2'
);

let lib: typeof import('./inbox');
let waiting: ((response: Response) => void)[];
let fetchMock: ReturnType<typeof vi.fn<(path: string, init?: RequestInit) => Promise<Response>>>;

function onTheWay() {
	return vi.waitFor(() => expect(waiting).toHaveLength(1));
}

/** Answers the read that is on the way. It fails when there is more than one. */
async function answer(body: unknown, status = 200) {
	await onTheWay();
	const [give] = waiting.splice(0);
	give(new Response(JSON.stringify(body), { status }));
}

async function load(live: Inbox) {
	const call = lib.refresh();
	await answer(live);
	await call;
}

/** Lets all work go on that waits for nothing from the test. */
function pause() {
	return new Promise((resolve) => setTimeout(resolve, 0));
}

function failure(call: Promise<void>) {
	return call.then(
		() => undefined,
		(error: unknown) => error
	);
}

beforeEach(async () => {
	waiting = [];
	fetchMock = vi.fn(
		() =>
			new Promise<Response>((resolve) => {
				waiting.push(resolve);
			})
	);
	vi.stubGlobal('fetch', fetchMock);
	// The list lives in the module: a new module starts with nothing read.
	vi.resetModules();
	lib = await import('./inbox');
});

afterEach(() => {
	vi.unstubAllGlobals();
});

it('keeps_order_when_new_item_arrives', () => {
	const live = inboxOf(
		group(TEAPOT, 'b9', 'b3', 'b1', 'b2'),
		group(OLD, 'a10', 'a0', 'a2', 'a1')
	);

	expect(lib.reconcile(listOf(FIRST), live)).toEqual({ groups: listOf(FIRST), fresh: 2 });
});

it('marks_gone_item_done_in_place', () => {
	const live = inboxOf(group(OLD, 'a2', 'a10'), group(TEAPOT, 'b1', 'b3'));

	expect(lib.reconcile(listOf(FIRST), live)).toEqual({
		groups: listOf(FIRST, 'a1', 'b2'),
		fresh: 0
	});
	// An item that is done already stays done.
	expect(lib.reconcile(listOf(FIRST, 'a1'), live).groups).toEqual(listOf(FIRST, 'a1', 'b2'));
});

it('updates_revision_in_place', () => {
	const a2 = item('a2', 'teapot-old', {
		title: 'Which cup?',
		created: 1798454999000,
		decision: { id: 'a2', revision: 2 }
	});
	const b3 = item('b3', 'teapot', {
		title: 'Which lid?',
		created: 1798455111000,
		decision: { id: 'b3', revision: 7 }
	});
	const live = inboxOf(group(OLD, 'a1', a2, 'a10'), group(TEAPOT, 'b1', 'b2', b3));

	expect(lib.reconcile(listOf(FIRST), live)).toEqual({ groups: listOf(live), fresh: 0 });
});

it('counts_new_items_without_inserting', () => {
	const live = inboxOf(
		group(OLD, 'a', 'a1', 'a2', 'a10', 'a100'),
		group(TEAPOT, 'b1', 'b2', 'b3', 'b4')
	);

	expect(lib.reconcile(listOf(FIRST), live)).toEqual({ groups: listOf(FIRST), fresh: 3 });
	expect(lib.reconcile(listOf(FIRST), FIRST)).toEqual({ groups: listOf(FIRST), fresh: 0 });
});

it('counts_the_items_of_a_new_group', () => {
	const live = inboxOf(group(NONE, 'c1', 'c2'), ...FIRST.groups, group(project('tea'), 'd1'));

	expect(lib.reconcile(listOf(FIRST), live)).toEqual({ groups: listOf(FIRST), fresh: 3 });
});

it('done_item_that_comes_back_is_open_and_not_new', () => {
	const shown = listOf(FIRST, 'a2', 'b1');
	// A follow-up opened it again: a reply must send the new revision.
	const a2 = item('a2', 'teapot-old', {
		title: 'Which cup now?',
		decision: { id: 'a2', revision: 2 }
	});
	const live = inboxOf(group(OLD, 'a1', a2, 'a10'), group(TEAPOT, 'b2', 'b3'));

	expect(lib.reconcile(shown, live)).toEqual({
		groups: listOf(inboxOf(group(OLD, 'a1', a2, 'a10'), group(TEAPOT, 'b1', 'b2', 'b3')), 'b1'),
		fresh: 0
	});
});

it('gone_group_keeps_its_place_and_its_project_record', () => {
	const before = inboxOf(group(NONE, 'c1', 'c2'), ...FIRST.groups);
	const live = inboxOf(group(TEAPOT, 'b1', 'b2', 'b3'), group(NONE, 'c2'));

	expect(lib.reconcile(listOf(before), live)).toEqual({
		groups: listOf(before, 'c1', 'a1', 'a2', 'a10'),
		fresh: 0
	});
});

it('renamed_branch_of_a_project_shows', () => {
	const renamed: Project = {
		id: 'teapot',
		repository: 'example/kettle',
		branch: 'summer',
		name: 'New name'
	};
	const live = inboxOf(group(renamed, 'b1', 'b2', 'b3'), group(OLD, 'a1', 'a2', 'a10'));

	expect(lib.reconcile(listOf(FIRST), live)).toEqual({
		groups: listOf(inboxOf(group(OLD, 'a1', 'a2', 'a10'), group(renamed, 'b1', 'b2', 'b3'))),
		fresh: 0
	});
});

it('empty_list_and_empty_inbox_follow_the_same_rule', () => {
	expect(lib.reconcile([], EMPTY)).toEqual({ groups: [], fresh: 0 });
	expect(lib.reconcile([], FIRST)).toEqual({ groups: [], fresh: 6 });
	expect(lib.reconcile(listOf(FIRST), EMPTY)).toEqual({
		groups: listOf(FIRST, 'a1', 'a2', 'a10', 'b1', 'b2', 'b3'),
		fresh: 0
	});
});

it('reconcile_changes_none_of_its_arguments', () => {
	const shown = structuredClone(listOf(FIRST, 'b2'));
	const live = structuredClone(SECOND);
	lib.reconcile(shown, live);

	expect(shown).toEqual(listOf(FIRST, 'b2'));
	expect(live).toEqual(SECOND);
});

it('next_in_project_skips_other_projects', () => {
	const live = inboxOf(...FIRST.groups, group(NONE, 'c1', 'c2'));

	// The last item of a group: the next one in the list is of another project.
	expect(lib.nextInProject(listOf(live, 'b3'), 'decision:b3')).toEqual({
		...item('b1', 'teapot'),
		done: false
	});
	expect(lib.nextInProject(listOf(live, 'a1'), 'decision:a1')).toEqual({
		...item('a2', 'teapot-old'),
		done: false
	});
	expect(lib.nextInProject(listOf(live, 'c2'), 'decision:c2')).toEqual({
		...item('c1', 'none'),
		done: false
	});
});

it('next_in_project_is_null_when_project_is_empty', () => {
	const list = listOf(FIRST, 'b1', 'b2', 'b3');
	expect(lib.nextInProject(list, 'decision:b2')).toBeNull();
	expect(lib.nextInProject(list, 'decision:a2')?.id).toBe('decision:a10');

	// The handled item is never its own next one.
	expect(lib.nextInProject(listOf(FIRST, 'b1', 'b3'), 'decision:b2')).toBeNull();
	expect(lib.nextInProject([], 'decision:b2', 'teapot')).toBeNull();
});

it.each([
	[['b3'], 'b4'],
	[['b3', 'b4'], 'b5'],
	[['b3', 'b4', 'b5'], 'b1'],
	[['b1', 'b3', 'b4', 'b5'], 'b2']
])('next_item_is_after_the_handled_one_and_then_before_it: done %j', (done, next) => {
	const live = inboxOf(group(OLD, 'a1'), group(TEAPOT, 'b1', 'b2', 'b3', 'b4', 'b5'));

	expect(lib.nextInProject(listOf(live, ...done), 'decision:b3')).toEqual({
		...item(next, 'teapot'),
		done: false
	});
});

it('given_project_counts_when_no_group_holds_the_handled_item', () => {
	const list = listOf(inboxOf(...FIRST.groups, group(NONE, 'c1', 'c2')), 'a1', 'c1');
	const next = (projectId?: string) => lib.nextInProject(list, 'decision:a', projectId);

	expect(next('teapot')).toEqual({ ...item('b1', 'teapot'), done: false });
	expect(next('teapot-old')).toEqual({ ...item('a2', 'teapot-old'), done: false });
	expect(next('none')).toEqual({ ...item('c2', 'none'), done: false });
	expect(next('tea')).toBeNull();
	expect(next()).toBeNull();

	const handled = listOf(FIRST, 'b1', 'b2', 'b3');
	expect(lib.nextInProject(handled, 'decision:a', 'teapot')).toBeNull();
});

it('given_project_does_not_count_when_a_group_holds_the_handled_item', () => {
	const open = listOf(FIRST, 'a1');
	const handled = listOf(FIRST, 'a1', 'a2', 'a10');

	expect(lib.nextInProject(open, 'decision:a1', 'teapot')?.id).toBe('decision:a2');
	expect(lib.nextInProject(handled, 'decision:a1', 'teapot')).toBeNull();
});

it.each([
	['two groups', FIRST],
	['another order', SECOND],
	['no items', EMPTY]
])('first_read_shows_the_live_list: %s', async (_, live) => {
	expect(get(lib.inbox)).toBeNull();
	const call = lib.refresh();
	await onTheWay();
	expect(get(lib.inbox)).toBeNull();

	await answer(live);
	await call;

	expect(get(lib.inbox)).toEqual({ groups: listOf(live), fresh: 0, live });
	expect(fetchMock.mock.calls.map(([path, init]) => [path, init?.method])).toEqual([
		['/api/inbox', 'GET']
	]);
});

it('second_read_keeps_the_list_still', async () => {
	await load(FIRST);
	await load(SECOND);

	expect(get(lib.inbox)).toEqual({ groups: SECOND_ON_FIRST, fresh: 2, live: SECOND });
});

it('items_after_an_empty_first_read_wait_behind_the_bar', async () => {
	await load(EMPTY);
	await load(FIRST);
	expect(get(lib.inbox)).toEqual({ groups: [], fresh: 6, live: FIRST });

	lib.showLive();
	expect(get(lib.inbox)).toEqual({ groups: listOf(FIRST), fresh: 0, live: FIRST });
});

it('show_live_without_a_list_does_nothing', async () => {
	lib.showLive();
	expect(get(lib.inbox)).toBeNull();

	await load(FIRST);
	lib.forget();
	lib.showLive();
	await pause();
	expect(get(lib.inbox)).toBeNull();
	expect(fetchMock).toHaveBeenCalledTimes(1);
});

it('show_live_puts_the_live_list_on_the_screen', async () => {
	await load(FIRST);
	await load(SECOND);
	lib.showLive();

	expect(get(lib.inbox)).toEqual({ groups: listOf(SECOND), fresh: 0, live: SECOND });
	expect(fetchMock).toHaveBeenCalledTimes(2);

	// The next read keeps the new list still: "a2" is new for it.
	await load(FIRST);
	const view = get(lib.inbox);
	expect(view?.groups.map((shown) => shown.project)).toEqual([TEAPOT, OLD]);
	expect(view?.fresh).toBe(1);
});

it('forget_starts_a_fresh_visit', async () => {
	await load(FIRST);
	lib.forget();
	expect(get(lib.inbox)).toBeNull();

	await load(SECOND);
	expect(get(lib.inbox)).toEqual({ groups: listOf(SECOND), fresh: 0, live: SECOND });
	expect(fetchMock).toHaveBeenCalledTimes(2);
});

it('answer_asked_for_before_forget_is_dropped_and_read_again', async () => {
	await load(FIRST);
	let settled = false;
	const call = lib.refresh().then(() => {
		settled = true;
	});
	await onTheWay();
	lib.forget();
	await answer(FIRST);

	await onTheWay();
	await pause();
	expect(get(lib.inbox)).toBeNull();
	expect(settled).toBe(false);

	await answer(SECOND);
	await call;
	expect(get(lib.inbox)).toEqual({ groups: listOf(SECOND), fresh: 0, live: SECOND });
	expect(fetchMock).toHaveBeenCalledTimes(3);
});

it('answer_asked_for_before_mark_done_is_dropped_and_read_again', async () => {
	await load(FIRST);
	let settled = false;
	const call = lib.refresh().then(() => {
		settled = true;
	});
	await onTheWay();
	lib.markDone('decision:a2');
	const marked = get(lib.inbox);
	expect(marked?.groups).toEqual(listOf(FIRST, 'a2'));

	// This answer still has the handled item, and one more that is new.
	await answer(inboxOf(...FIRST.groups, group(NONE, 'c1')));
	await onTheWay();
	await pause();
	expect(get(lib.inbox)).toEqual(marked);
	expect(settled).toBe(false);

	await answer(SECOND);
	await call;
	expect(get(lib.inbox)).toEqual({ groups: SECOND_ON_FIRST, fresh: 2, live: SECOND });
	expect(fetchMock).toHaveBeenCalledTimes(3);
});

// An id is the item to mark as done; null is a forget.
it.each([
	['mark done', ['decision:a2', 'decision:b1', 'decision:b3'], SECOND_ON_FIRST, 2],
	['forget', [null, null, null], listOf(SECOND), 0],
	['both', ['decision:b1', null, 'decision:b1'], listOf(SECOND), 0]
])(
	'answer_older_than_a_later_action_is_dropped_too: %s',
	async (_, actions, groups, fresh) => {
		await load(FIRST);
		let settled = false;
		const call = lib.refresh().then(() => {
			settled = true;
		});

		for (const [index, id] of actions.entries()) {
			await onTheWay();
			if (id) lib.markDone(id);
			else lib.forget();
			const after = get(lib.inbox);

			// Each answer still has the handled items, and one more that is new.
			await answer(inboxOf(...FIRST.groups, group(NONE, 'c1')));
			await onTheWay();
			await pause();
			expect(get(lib.inbox)).toEqual(after);
			expect(settled).toBe(false);
			expect(fetchMock).toHaveBeenCalledTimes(index + 3);
		}

		await answer(SECOND);
		await call;
		expect(get(lib.inbox)).toEqual({ groups, fresh, live: SECOND });
		expect(fetchMock).toHaveBeenCalledTimes(5);
	}
);

it.each(['mark done', 'forget'])(
	'failed_read_after_a_dropped_answer_rejects: %s',
	async (action) => {
		await load(FIRST);
		const call = failure(lib.refresh());
		await onTheWay();
		if (action === 'forget') lib.forget();
		else lib.markDone('decision:a2');
		const after = get(lib.inbox);
		await answer(FIRST);
		await answer({ error: 'The store is busy.' }, 503);

		expect(await call).toMatchObject({ message: 'The store is busy.', status: 503 });
		await pause();
		expect(get(lib.inbox)).toEqual(after);
		expect(fetchMock).toHaveBeenCalledTimes(3);
	}
);

it.each(['mark done', 'forget'])(
	'failed_read_rejects_although_an_action_came_during_it: %s',
	async (action) => {
		await load(FIRST);
		const call = failure(lib.refresh());
		await onTheWay();
		if (action === 'forget') lib.forget();
		else lib.markDone('decision:a2');
		const after = get(lib.inbox);
		await answer({ error: 'The store is busy.' }, 503);

		await pause();
		expect(fetchMock).toHaveBeenCalledTimes(2);
		expect(await call).toMatchObject({ message: 'The store is busy.', status: 503 });
		expect(get(lib.inbox)).toEqual(after);
	}
);

it('mark_done_takes_the_item_out_of_the_live_inbox', async () => {
	await load(FIRST);
	lib.markDone('decision:a1');
	expect(get(lib.inbox)).toEqual({
		groups: listOf(FIRST, 'a1'),
		fresh: 0,
		live: inboxOf(group(OLD, 'a2', 'a10'), group(TEAPOT, 'b1', 'b2', 'b3'))
	});

	lib.markDone('decision:b3');
	const live = inboxOf(group(OLD, 'a2', 'a10'), group(TEAPOT, 'b1', 'b2'));
	expect(live.count).toBe(4);
	expect(get(lib.inbox)).toEqual({ groups: listOf(FIRST, 'a1', 'b3'), fresh: 0, live });

	// The action is over: the answer of a later read counts at once.
	await load(live);
	expect(get(lib.inbox)).toEqual({ groups: listOf(FIRST, 'a1', 'b3'), fresh: 0, live });
	expect(fetchMock).toHaveBeenCalledTimes(2);
});

it('mark_done_of_a_new_item_lowers_the_number_of_new_items', async () => {
	await load(FIRST);
	await load(SECOND);
	lib.markDone('decision:a100');

	expect(get(lib.inbox)).toEqual({
		groups: SECOND_ON_FIRST,
		fresh: 1,
		live: inboxOf(group(TEAPOT, 'b4', 'b3', 'b2', B1_CHANGED), group(OLD, 'a10', 'a1'))
	});
});

it('mark_done_of_a_shown_item_keeps_the_number_of_new_items', async () => {
	await load(FIRST);
	await load(SECOND);
	lib.markDone('decision:b2');

	const shown = inboxOf(group(OLD, 'a1', 'a2', 'a10'), group(TEAPOT, B1_CHANGED, 'b2', 'b3'));
	expect(get(lib.inbox)).toEqual({
		groups: listOf(shown, 'a2', 'b2'),
		fresh: 2,
		live: inboxOf(group(TEAPOT, 'b4', 'b3', B1_CHANGED), group(OLD, 'a100', 'a10', 'a1'))
	});
});

it('mark_done_of_the_last_item_takes_the_group_out_of_the_live_inbox', async () => {
	await load(FIRST);
	for (const name of ['a1', 'a2', 'a10']) lib.markDone(`decision:${name}`);
	const live = inboxOf(group(TEAPOT, 'b1', 'b2', 'b3'));
	// The list on the screen stays still.
	expect(get(lib.inbox)).toEqual({ groups: listOf(FIRST, 'a1', 'a2', 'a10'), fresh: 0, live });

	lib.showLive();
	expect(get(lib.inbox)).toEqual({ groups: listOf(live), fresh: 0, live });

	for (const name of ['b3', 'b1', 'b2']) lib.markDone(`decision:${name}`);
	expect(get(lib.inbox)?.live).toEqual(EMPTY);
	lib.showLive();
	expect(get(lib.inbox)).toEqual({ groups: [], fresh: 0, live: EMPTY });
});

it.each(['decision:a2', 'decision:a', 'decision:none'])(
	'mark_done_of_an_item_that_is_not_live_changes_no_count: %s',
	async (id) => {
		await load(FIRST);
		await load(SECOND);
		lib.markDone(id);

		expect(get(lib.inbox)).toEqual({ groups: SECOND_ON_FIRST, fresh: 2, live: SECOND });
	}
);

it('mark_done_without_a_list_only_drops_the_running_read', async () => {
	lib.markDone('decision:a1');
	await pause();
	expect(get(lib.inbox)).toBeNull();
	expect(fetchMock).not.toHaveBeenCalled();

	const call = lib.refresh();
	await onTheWay();
	lib.markDone('decision:a2');
	await answer(FIRST);
	await onTheWay();
	await pause();
	expect(get(lib.inbox)).toBeNull();

	await answer(SECOND);
	await call;
	expect(get(lib.inbox)).toEqual({ groups: listOf(SECOND), fresh: 0, live: SECOND });
	expect(fetchMock).toHaveBeenCalledTimes(2);
});

it('ten_calls_during_a_read_give_one_more_request', async () => {
	const first = lib.refresh();
	await onTheWay();
	const others = Array.from({ length: 10 }, () => lib.refresh());
	await pause();
	expect(fetchMock).toHaveBeenCalledTimes(1);

	await answer(FIRST);
	await first;
	expect(get(lib.inbox)?.live).toEqual(FIRST);

	await answer(SECOND);
	await Promise.all(others);
	await pause();
	expect(get(lib.inbox)).toEqual({ groups: SECOND_ON_FIRST, fresh: 2, live: SECOND });
	expect(fetchMock).toHaveBeenCalledTimes(2);
});

it.each([
	[503, 'The store is busy.'],
	[500, 'The store is not readable.']
])('failed_read_gives_the_reason_and_keeps_the_view: %i', async (status, reason) => {
	const early = failure(lib.refresh());
	await answer({ error: reason }, status);
	expect(await early).toMatchObject({ message: reason, status });
	expect(get(lib.inbox)).toBeNull();

	await load(FIRST);
	await load(SECOND);
	const late = failure(lib.refresh());
	await answer({ error: reason }, status);
	expect(await late).toMatchObject({ message: reason, status });
	expect(get(lib.inbox)).toEqual({ groups: SECOND_ON_FIRST, fresh: 2, live: SECOND });
});

it('failed_read_does_not_stop_the_one_that_waits', async () => {
	await load(FIRST);
	const first = failure(lib.refresh());
	await onTheWay();
	const second = lib.refresh();
	await answer({ error: 'The store is busy.' }, 503);
	expect(await first).toMatchObject({ message: 'The store is busy.', status: 503 });

	await answer(SECOND);
	await second;
	expect(get(lib.inbox)).toEqual({ groups: SECOND_ON_FIRST, fresh: 2, live: SECOND });
	expect(fetchMock).toHaveBeenCalledTimes(3);
});
