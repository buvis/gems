// Drafts: the text that a person writes for a decision stays on the device.
// A browser can refuse the storage or have no room, so no function throws.

export interface Draft {
	text: string;
	revision: number; // of the question that the text answers
}

const PREFIX = 'waypoint.draft.';

/** Keep the draft. An empty text removes it. False when the device does not keep it. */
export function saveDraft(id: string, text: string, revision: number): boolean {
	try {
		if (text === '') localStorage.removeItem(PREFIX + id);
		else localStorage.setItem(PREFIX + id, JSON.stringify({ text, revision }));
		return true;
	} catch {
		return false;
	}
}

/** The draft, or null when there is none or it cannot be read. */
export function loadDraft(id: string): Draft | null {
	try {
		const stored = JSON.parse(localStorage.getItem(PREFIX + id) ?? 'null');
		if (typeof stored?.text !== 'string' || typeof stored.revision !== 'number') return null;
		return { text: stored.text, revision: stored.revision };
	} catch {
		return null;
	}
}

/** Remove the draft. With `sent`: only when the draft still has this text. */
export function clearDraft(id: string, sent?: string): void {
	if (sent !== undefined && loadDraft(id)?.text !== sent) return;
	try {
		localStorage.removeItem(PREFIX + id);
	} catch {
		// The draft stays: the page works without the storage.
	}
}
