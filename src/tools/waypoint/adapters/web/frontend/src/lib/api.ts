// The one place for each call to the server.
import { goto } from '$app/navigation';

export const LOGIN_PATH = '/login';

const LIMIT = 15_000; // milliseconds for a request and the read of its body
// The constant CHANGED in domain/decisions.py.
const CHANGED = 'The request changed. Review the latest version before trying again.';
const STATES = ['pending', 'answered', 'dismissed'];

export interface Project {
	id: string; // "none" for items without a project
	repository: string | null;
	branch: string | null;
	name: string | null;
}

export interface Item {
	id: string; // "decision:<id of the decision>"
	kind: 'decision';
	title: string;
	created: number; // milliseconds since 1970
	project: string;
	decision: { id: string; revision: number };
}

export interface Inbox {
	count: number;
	groups: { project: Project; items: Item[] }[];
}

export interface Decision {
	id: string;
	title: string;
	messages: string[]; // the question, then each follow-up
	created: number;
	revision: number;
	state: 'pending' | 'answered' | 'dismissed';
	reply: string | null;
	project: Project;
}

export class ApiError extends Error {
	readonly status: number | null; // null: no answer from the server

	constructor(reason: string, status: number | null) {
		super(reason);
		this.name = 'ApiError';
		this.status = status;
	}
}

/** The request got a follow-up, or it was closed, after the person read it. */
export class ChangedError extends ApiError {}

interface Answer {
	status: number;
	data: unknown;
}

interface Envelope {
	success?: unknown;
	metadata?: unknown;
}

function failed({ status, data }: Answer): ApiError {
	const error = (data as { error?: unknown } | null | undefined)?.error;
	const reason =
		typeof error === 'string' && error ? error : `The server answered with status ${status}.`;
	return new ApiError(reason, status);
}

function unreadable(status: number): ApiError {
	return new ApiError('The app cannot read the answer of the server.', status);
}

async function send(method: string, path: string, body?: unknown): Promise<Answer> {
	const init: RequestInit = {
		method,
		credentials: 'same-origin',
		signal: AbortSignal.timeout(LIMIT)
	};
	if (body !== undefined) {
		init.headers = { 'Content-Type': 'application/json' };
		init.body = JSON.stringify(body);
	}

	let response: Response;
	let text: string;
	try {
		response = await fetch(path, init);
		text = await response.text();
	} catch {
		throw new ApiError('No connection.', null);
	}

	const { status, ok } = response;
	if (status === 401 && path !== '/api/login') {
		if (location.pathname !== LOGIN_PATH) {
			const page = location.pathname + location.search + location.hash;
			await goto(`${LOGIN_PATH}?next=${encodeURIComponent(page)}`, { replace: true });
		}
		throw new ApiError('Log in to go on.', status);
	}

	let data: unknown; // stays undefined when the body is not JSON
	try {
		data = JSON.parse(text);
	} catch {
		if (ok && status !== 204) throw unreadable(status);
	}
	if (!ok) throw failed({ status, data });
	return { status, data };
}

export const api = {
	async get<T>(path: string): Promise<T> {
		return (await send('GET', path)).data as T;
	},

	async post<T>(path: string, body?: unknown): Promise<T> {
		return (await send('POST', path, body)).data as T;
	},

	async action<T>(name: string, args: Record<string, unknown>): Promise<T> {
		const answer = await send('POST', `/api/actions/${encodeURIComponent(name)}`, args);
		const envelope = answer.data as Envelope | null | undefined;
		if (envelope?.success === false) throw failed(answer);
		if (envelope?.success !== true) throw unreadable(answer.status);
		return envelope.metadata as T;
	}
};

export async function readInbox(): Promise<Inbox> {
	const answer = await api.get<Inbox | null>('/api/inbox');
	if (typeof answer?.count !== 'number' || !Array.isArray(answer.groups)) throw unreadable(200);
	return answer;
}

export async function readDecision(id: string): Promise<Decision> {
	const answer = await api.get<Decision | null>(`/api/decisions/${encodeURIComponent(id)}`);
	// The page removes the draft of a closed decision, so no other answer may pass for one.
	if (answer?.id !== id || !STATES.includes(answer.state)) throw unreadable(200);
	return answer;
}

async function closeDecision(name: string, args: Record<string, unknown>): Promise<void> {
	try {
		await api.action(name, args);
	} catch (error) {
		if (error instanceof ApiError && error.status === 422 && error.message === CHANGED) {
			throw new ChangedError(error.message, error.status);
		}
		throw error;
	}
}

export function replyToDecision(id: string, revision: number, text: string): Promise<void> {
	return closeDecision('decision_reply', { id, revision, text });
}

export function dismissDecision(id: string, revision: number): Promise<void> {
	return closeDecision('decision_dismiss', { id, revision });
}

/** The page to open after the login: the "next" of the login page's address, or "/". */
export function wantedPage(url: URL): string {
	const next = url.searchParams.get('next');
	if (!next?.startsWith('/')) return '/';

	let page: URL;
	try {
		page = new URL(next, url.origin);
	} catch {
		return '/';
	}
	const { origin, pathname, search, hash } = page;
	// "/.//host" has the own origin, but its pathname "//host" names another site when resolved again.
	if (origin !== url.origin || pathname.startsWith('//')) return '/';
	if (pathname.replace(/\/+$/, '') === LOGIN_PATH) return '/';
	return pathname + search + hash;
}
