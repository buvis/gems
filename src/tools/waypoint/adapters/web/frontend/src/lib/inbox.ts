// The inbox on the screen. The list stays still while the person reads it: new items wait
// behind a bar, and an item that is gone stays in its place as done.
import { readonly, writable, type Readable } from 'svelte/store';
import { readInbox, type Inbox, type Item, type Project } from './api';
import { oneAtATime } from './reads';

export type ShownItem = Item & { done: boolean };

export interface ShownGroup {
	project: Project;
	items: ShownItem[];
}

export interface View {
	/** The list on the screen. */
	groups: ShownGroup[];
	/** The number of new items that wait behind the bar. */
	fresh: number;
	/** The last answer of the server, without the items that the person handled after it. */
	live: Inbox;
}

/** The still-list rule: the list to show, and the number of new items. */
export function reconcile(
	shown: ShownGroup[],
	live: Inbox
): { groups: ShownGroup[]; fresh: number } {
	const liveItems = live.groups.flatMap(({ items }) => items);
	const itemOf = new Map(liveItems.map((item) => [item.id, item]));
	const projectOf = new Map(live.groups.map(({ project }) => [project.id, project]));
	const shownIds = new Set(shown.flatMap(({ items }) => items.map(({ id }) => id)));

	return {
		groups: shown.map(({ project, items }) => ({
			project: projectOf.get(project.id) ?? project,
			items: items.map((item) => {
				const now = itemOf.get(item.id);
				return now ? { ...now, done: false } : { ...item, done: true };
			})
		})),
		fresh: liveItems.filter(({ id }) => !shownIds.has(id)).length
	};
}

/**
 * The next pending item of the same project, or null. `projectId` counts only when no group
 * holds the handled item.
 */
export function nextInProject(
	shown: ShownGroup[],
	handledId: string,
	projectId?: string
): ShownItem | null {
	const group =
		shown.find(({ items }) => items.some(({ id }) => id === handledId)) ??
		shown.find(({ project }) => project.id === projectId);
	if (!group) return null;

	const at = group.items.findIndex(({ id }) => id === handledId);
	const after = group.items.slice(at + 1);
	const before = group.items.slice(0, Math.max(at, 0));
	return [...after, ...before].find(({ done }) => !done) ?? null;
}

/** The view that shows the live list as it is. */
function viewOf(live: Inbox): View {
	const groups = live.groups.map(({ project, items }) => ({
		project,
		items: items.map((item) => ({ ...item, done: false }))
	}));
	return { groups, fresh: 0, live };
}

const view = writable<View | null>(null);
let actions = 0; // the number of `markDone` and `forget` calls

/** Null: nothing is read yet. */
export const inbox: Readable<View | null> = readonly(view);

/** Reads the inbox and applies the still-list rule. */
export const refresh = oneAtATime(async () => {
	let live: Inbox;
	let before: number;
	do {
		// An answer that was asked for before an action can be older than the action.
		before = actions;
		live = await readInbox();
	} while (before !== actions);
	view.update((current) =>
		current ? { ...reconcile(current.groups, live), live } : viewOf(live)
	);
});

/** The tap on the bar: the list becomes the live one. */
export function showLive(): void {
	view.update((current) => current && viewOf(current.live));
}

/** A fresh visit: the next read shows its answer as it is. */
export function forget(): void {
	actions += 1;
	view.set(null);
}

/** Marks an item as done after an action of the person. */
export function markDone(itemId: string): void {
	actions += 1;
	view.update((current) => {
		if (!current) return null;
		const groups = current.live.groups
			.map(({ project, items }) => ({ project, items: items.filter(({ id }) => id !== itemId) }))
			.filter(({ items }) => items.length > 0);
		const live = { count: groups.flatMap(({ items }) => items).length, groups };
		return { ...reconcile(current.groups, live), live };
	});
}
