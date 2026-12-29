// Draft tests: what the device keeps for each decision, when a draft goes away,
// and what a caller gets when the storage refuses or holds something else.
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { clearDraft, loadDraft, saveDraft } from './drafts';

const KEY = 'waypoint.draft.';

function storedKeys() {
	return Object.keys(localStorage).sort();
}

function storedJson(id: string): unknown {
	return JSON.parse(localStorage.getItem(`${KEY}${id}`) ?? 'null');
}

function refuse(method: 'getItem' | 'setItem' | 'removeItem') {
	vi.spyOn(Storage.prototype, method).mockImplementation(() => {
		throw new DOMException('Refused.', 'QuotaExceededError');
	});
}

beforeEach(() => {
	localStorage.clear();
});

afterEach(() => {
	vi.restoreAllMocks();
	localStorage.clear();
});

it('draft_survives_reload', async () => {
	saveDraft('a1', 'Blue, but', 2);
	saveDraft('b2', 'Oak', 7);

	vi.resetModules();
	const reloaded = await import('./drafts');

	expect(reloaded.loadDraft).not.toBe(loadDraft);
	expect(reloaded.loadDraft('a1')).toEqual({ text: 'Blue, but', revision: 2 });
	expect(reloaded.loadDraft('b2')).toEqual({ text: 'Oak', revision: 7 });
});

it('draft_is_removed_after_success', () => {
	saveDraft('a1', 'Blue', 2);
	saveDraft('b2', 'Blue', 2);

	clearDraft('a1', 'Blue');

	expect(loadDraft('a1')).toBeNull();
	expect(storedKeys()).toEqual([`${KEY}b2`]);
	expect(loadDraft('b2')).toEqual({ text: 'Blue', revision: 2 });
});

it('each_decision_has_its_own_key_with_the_json_of_the_draft', () => {
	expect(saveDraft('a1', 'Blue', 2)).toBe(true);
	expect(saveDraft('b2', 'A "quoted" word', 0)).toBe(true);

	expect(storedKeys()).toEqual([`${KEY}a1`, `${KEY}b2`]);
	expect(storedJson('a1')).toEqual({ text: 'Blue', revision: 2 });
	expect(storedJson('b2')).toEqual({ text: 'A "quoted" word', revision: 0 });
	expect(loadDraft('b2')).toEqual({ text: 'A "quoted" word', revision: 0 });
});

it('new_draft_keeps_the_drafts_of_all_other_decisions', () => {
	const ids = ['a1', 'b2', 'c3', 'd4', 'e5', 'f6'];
	ids.forEach((id, revision) => {
		expect(saveDraft(id, `Text of ${id}`, revision)).toBe(true);
	});

	expect(storedKeys()).toEqual(ids.map((id) => `${KEY}${id}`));
	ids.forEach((id, revision) => {
		expect(loadDraft(id)).toEqual({ text: `Text of ${id}`, revision });
	});
});

it('other_data_of_the_site_is_kept', () => {
	localStorage.setItem('other', 'x');
	const expectOther = () => expect(localStorage.getItem('other')).toBe('x');

	saveDraft('a1', 'Blue', 1);
	expectOther();
	saveDraft('a1', 'Red', 2);
	expectOther();
	saveDraft('a1', '', 2);
	expectOther();

	saveDraft('a1', 'Blue', 2);
	loadDraft('a1');
	clearDraft('a1', 'Blue');
	expectOther();
	saveDraft('a1', 'Blue', 2);
	clearDraft('a1');
	expectOther();
	expect(storedKeys()).toEqual(['other']);
});

it('id_that_starts_with_another_id_is_another_decision', () => {
	saveDraft('a1', 'Blue', 1);
	expect(loadDraft('a')).toBeNull();
	expect(loadDraft('a12')).toBeNull();

	saveDraft('a12', 'Red', 3);
	expect(loadDraft('a1')).toEqual({ text: 'Blue', revision: 1 });

	clearDraft('a1');
	expect(loadDraft('a1')).toBeNull();
	expect(loadDraft('a12')).toEqual({ text: 'Red', revision: 3 });
});

it('new_draft_replaces_the_old_one', () => {
	saveDraft('a1', 'Blue', 1);
	saveDraft('a1', 'Red', 2);

	expect(loadDraft('a1')).toEqual({ text: 'Red', revision: 2 });
	expect(storedKeys()).toEqual([`${KEY}a1`]);
});

it('empty_text_removes_the_draft', () => {
	saveDraft('a1', 'Blue', 1);
	saveDraft('b2', 'Oak', 1);

	expect(saveDraft('a1', '', 1)).toBe(true);
	expect(loadDraft('a1')).toBeNull();
	expect(storedKeys()).toEqual([`${KEY}b2`]);

	// The same is true when there was no draft.
	expect(saveDraft('c3', '', 1)).toBe(true);
	expect(storedKeys()).toEqual([`${KEY}b2`]);
});

it.each([' ', '\n', '  Blue\n\n  or red \n', '\t\r\n'])(
	'spaces_and_line_breaks_are_kept: %j',
	(text) => {
		expect(saveDraft('a1', text, 4)).toBe(true);

		expect(loadDraft('a1')).toEqual({ text, revision: 4 });
	}
);

it.each([
	['other letters', 'Žluťoučký 🎨 – ano'],
	['a long text', 'Blue or red. '.repeat(1000)]
])('each_text_is_kept_in_full: %s', (_name, text) => {
	expect(saveDraft('a1', text, 4)).toBe(true);

	expect(loadDraft('a1')).toEqual({ text, revision: 4 });
	clearDraft('a1', text);
	expect(loadDraft('a1')).toBeNull();
});

it.each(['Blu', 'Blue ', 'blue', 'Blue or red', ''])(
	'sent_text_does_not_remove_a_draft_with_another_text: %j',
	(sent) => {
		saveDraft('a1', 'Blue', 2);

		clearDraft('a1', sent);
		expect(loadDraft('a1')).toEqual({ text: 'Blue', revision: 2 });

		clearDraft('a1', 'Blue');
		expect(loadDraft('a1')).toBeNull();
	}
);

it('clear_without_a_sent_text_removes_each_draft', () => {
	saveDraft('a1', 'Blue', 2);
	localStorage.setItem(`${KEY}b2`, '{"text":');

	clearDraft('a1');
	expect(storedKeys()).toEqual([`${KEY}b2`]);

	clearDraft('b2');
	expect(storedKeys()).toEqual([]);
});

it('missing_draft_is_null', () => {
	expect(loadDraft('a1')).toBeNull();

	clearDraft('a1');
	clearDraft('a1', 'Blue');
	expect(storedKeys()).toEqual([]);
});

it.each([
	'',
	'{"text":"Blue","revision":',
	'Blue',
	'null',
	'7',
	'"Blue"',
	'[]',
	'{}',
	'{"revision":2}',
	'{"text":null,"revision":2}',
	'{"text":5,"revision":2}',
	'{"text":"Blue"}',
	'{"text":"Blue","revision":null}',
	'{"text":"Blue","revision":"2"}'
])('stored_value_that_is_not_a_draft_is_null: %s', (stored) => {
	localStorage.setItem(`${KEY}a1`, stored);
	localStorage.setItem(`${KEY}b2`, '{"text":"Blue","revision":2}');

	expect(loadDraft('a1')).toBeNull();
	expect(() => clearDraft('a1', 'Red')).not.toThrow();
	expect(loadDraft('b2')).toEqual({ text: 'Blue', revision: 2 });

	// The next draft takes the place of the bad value.
	expect(saveDraft('a1', 'Red', 3)).toBe(true);
	expect(loadDraft('a1')).toEqual({ text: 'Red', revision: 3 });
});

it('storage_that_refuses_to_write_gives_false', () => {
	refuse('setItem');

	expect(saveDraft('a1', 'Blue', 2)).toBe(false);
	expect(loadDraft('a1')).toBeNull();

	vi.restoreAllMocks();
	expect(saveDraft('a1', 'Blue', 2)).toBe(true);
});

it('refused_write_keeps_the_draft_that_was_there_before', () => {
	saveDraft('a1', 'Blue', 2);
	refuse('setItem');

	expect(saveDraft('a1', 'Blue, but', 3)).toBe(false);
	expect(loadDraft('a1')).toEqual({ text: 'Blue', revision: 2 });
});

it('storage_that_refuses_to_remove_gives_false_for_an_empty_text', () => {
	saveDraft('a1', 'Blue', 2);
	refuse('removeItem');

	expect(saveDraft('a1', '', 2)).toBe(false);
	expect(() => clearDraft('a1')).not.toThrow();
	expect(() => clearDraft('a1', 'Blue')).not.toThrow();
	expect(loadDraft('a1')).toEqual({ text: 'Blue', revision: 2 });
});

it('storage_that_refuses_to_read_gives_no_draft', () => {
	saveDraft('a1', 'Blue', 2);
	refuse('getItem');

	expect(loadDraft('a1')).toBeNull();
	expect(() => clearDraft('a1', 'Blue')).not.toThrow();
	expect(() => clearDraft('a1')).not.toThrow();
});

it('browser_that_refuses_the_storage_itself_does_not_stop_the_page', async () => {
	saveDraft('a1', 'Blue', 2);
	vi.spyOn(window, 'localStorage', 'get').mockImplementation(() => {
		throw new DOMException('Refused.', 'SecurityError');
	});

	// The page also opens there: the module loads again without the storage.
	vi.resetModules();
	const reloaded = await import('./drafts');

	expect(reloaded.saveDraft('a1', 'Red', 3)).toBe(false);
	expect(reloaded.saveDraft('a1', '', 3)).toBe(false);
	expect(reloaded.loadDraft('a1')).toBeNull();
	expect(() => reloaded.clearDraft('a1')).not.toThrow();
	expect(() => reloaded.clearDraft('a1', 'Blue')).not.toThrow();

	vi.restoreAllMocks();
	expect(loadDraft('a1')).toEqual({ text: 'Blue', revision: 2 });
});
