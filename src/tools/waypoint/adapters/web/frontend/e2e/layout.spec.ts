import { readFileSync } from 'node:fs';
import { expect, test, type Page } from '@playwright/test';
import { checkLayout } from './layout';

interface Case {
	name: string;
	path: string;
	/** The texts that only the finished page shows. */
	texts: string[];
	/** The number of visible controls, so that a page without its controls does not pass. */
	controls: number;
	/** The mock answer for each path of the API. Each other path gets 404. */
	api: Record<string, { status: number; json: unknown }>;
	/** Without it the connection for the events opens and stays open. */
	connection?: 'lost';
}

const LONG_ERROR =
	'The server cannot read the folder with the decisions. Look at its log, then try again.';
const LONG_WORD = 'colorofthegardenfence'.repeat(6).slice(0, 120);
const NOTE = 'No connection. Trying again.';

const CREATED = 1_700_000_000_000;
const PROJECT = {
	id: 'garden',
	repository: 'garden',
	branch: `feature/${'fence'.repeat(20)}`.slice(0, 100),
	name: null
};

function inboxOf(...titles: string[]): Case['api'] {
	const items = titles.map((title, index) => ({
		id: `decision:item-${index}`,
		kind: 'decision',
		title,
		created: CREATED,
		project: PROJECT.id,
		decision: { id: `item-${index}`, revision: 1 }
	}));
	const groups = items.length > 0 ? [{ project: PROJECT, items }] : [];
	return {
		'/api/session': { status: 200, json: {} },
		'/api/inbox': { status: 200, json: { count: items.length, groups } }
	};
}

const THIRTY_TITLES = Array.from({ length: 30 }, (_, index) => `Question ${index + 1}`);

const DECISION = {
	id: 'fence',
	title: 'Which color for the fence?',
	messages: [
		`${LONG_WORD}\n\n\`\`\`\n${'paint --color green '.repeat(15)}\n\`\`\``,
		// Longer than the screen, so that the form sticks.
		'The fence needs two coats.\n\n'.repeat(20)
	],
	created: CREATED,
	revision: 2,
	state: 'pending',
	reply: null as string | null,
	project: PROJECT
};

function decisionApi(decision: typeof DECISION): Case['api'] {
	return {
		...inboxOf(decision.title),
		[`/api/decisions/${decision.id}`]: { status: 200, json: decision }
	};
}

const CASES: Case[] = [
	{
		name: 'login page',
		path: '/login',
		texts: ['Token'],
		controls: 3,
		api: { '/api/session': { status: 401, json: { error: 'Log in to go on.' } } }
	},
	{
		name: 'empty inbox',
		path: '/',
		texts: ['Nothing needs you.'],
		controls: 0,
		api: inboxOf()
	},
	{
		name: 'first page with an error',
		path: '/',
		texts: [LONG_ERROR],
		controls: 1,
		api: { '/api/session': { status: 500, json: { error: LONG_ERROR } } }
	},
	{
		name: 'inbox with a long title',
		path: '/',
		texts: [LONG_WORD],
		controls: 1,
		api: inboxOf(LONG_WORD)
	},
	{
		name: 'decision with a long word and a long code line',
		path: '/decision/fence',
		texts: [LONG_WORD, 'Your reply'],
		controls: 4,
		api: decisionApi(DECISION)
	},
	{
		name: 'answered decision',
		path: '/decision/fence',
		texts: ['Answered.'],
		controls: 1,
		api: decisionApi({ ...DECISION, state: 'answered', reply: 'Green.' })
	},
	{
		name: 'decision without a connection',
		path: '/decision/fence',
		texts: ['Your reply', NOTE],
		controls: 4,
		api: decisionApi(DECISION),
		connection: 'lost'
	}
];

/** Runs in the browser, so it can use nothing from outside its own body. */
function replaceEventSource(connection?: 'lost'): void {
	class FakeEventSource extends EventTarget {
		readyState = 0;

		constructor() {
			super();
			// On a later turn, as in a browser: the app adds its listeners after the constructor.
			setTimeout(() => {
				this.readyState = connection === 'lost' ? 2 : 1;
				this.dispatchEvent(new Event(connection === 'lost' ? 'error' : 'open'));
			});
			window.addEventListener('inbox-changed', () =>
				this.dispatchEvent(new MessageEvent('change', { data: '{"topics":["inbox"]}' }))
			);
		}

		close(): void {
			this.readyState = 2;
		}
	}
	Object.assign(window, { EventSource: FakeEventSource });
}

async function prepare(page: Page, { api, connection }: Pick<Case, 'api' | 'connection'>) {
	await page.addInitScript(replaceEventSource, connection);
	await mockApi(page, api);
}

async function mockApi(page: Page, api: Case['api']): Promise<void> {
	await page.route('**/api/**', (route) =>
		route.fulfill(
			api[new URL(route.request().url()).pathname] ?? { status: 404, json: { error: 'Not found.' } }
		)
	);
}

for (const { name, path, texts, controls, api, connection } of CASES) {
	test(`${name}: no sideways scroll`, async ({ page }) => {
		await prepare(page, { api, connection });
		const { sideways, outside } = await checkLayout(page, path, ...texts);
		expect(sideways).toBeLessThanOrEqual(0);
		expect(outside).toEqual([]);
	});

	test(`${name}: each control is 44 px or more`, async ({ page }) => {
		await prepare(page, { api, connection });
		const { small, blocked, smallText } = await checkLayout(page, path, ...texts);
		expect({ small, blocked, smallText }).toEqual({ small: [], blocked: [], smallText: [] });
		await expect(page.locator('.tap:visible')).toHaveCount(controls);
	});
}

test('a wide element and a small control are found', async ({ page }) => {
	await page.route('**/faults', (route) =>
		route.fulfill({
			contentType: 'text/html',
			body: `<!doctype html>
				<meta name="viewport" content="width=device-width, initial-scale=1">
				<style>
					body { margin: 0 }
					.tap { display: block; box-sizing: border-box; padding: 0; border: 0; width: 44px; height: 44px }
				</style>
				<main>
				<p>Faults</p>
				<div style="width: 600px">wide</div>
				<div style="margin-left: -20px">left</div>
				<pre style="overflow-x: auto"><span style="display: inline-block; width: 600px">scrolls</span></pre>
				<button class="tap">good</button>
				<button class="tap" style="height: 43px">low</button>
				<button class="tap" style="width: 43px">narrow</button>
				<button class="tap" style="height: 43px; display: none">hidden</button>
				<div style="height: 24px; overflow: hidden"><button class="tap">clipped</button></div>
				<div style="position: relative">
					<button class="tap">covered</button>
					<div style="position: absolute; inset: 0"></div>
				</div>
				<textarea style="font-size: 16px">good</textarea>
				<textarea style="font-size: 15px">tiny</textarea>
				</main>`
		})
	);

	expect(await checkLayout(page, '/faults', 'Faults')).toEqual({
		sideways: 600 - page.viewportSize()!.width,
		outside: ['div "wide"', 'div "left"'],
		small: ['button "low" 44 by 43', 'button "narrow" 43 by 44'],
		blocked: ['button "clipped"', 'button "covered"'],
		smallText: ['textarea "tiny" 15px']
	});
});

/** The insets are 0 in this engine, so put other values in their place. */
async function replaceInsets(page: Page): Promise<void> {
	const insets: Record<string, string> = { top: '51px', right: '52px', bottom: '53px', left: '54px' };
	// In each file of the build, because the components use the insets too.
	await page.route('**/*.css', async (route) => {
		const response = await route.fetch();
		const css = await response.text();
		await route.fulfill({
			response,
			body: css.replace(/env\(safe-area-inset-(\w+)\)/g, (_, side) => insets[side])
		});
	});
}

test('the page keeps clear of the notch and the home bar', async ({ page }) => {
	await replaceInsets(page);
	await prepare(page, { api: CASES[0].api });
	await page.goto('/login');
	await expect(page.locator('.app')).toHaveCSS('padding', '51px 52px 53px 54px');

	// The rows of the inbox scroll under the home bar, so they do not count.
	const controls = page.locator('.tap:not(li .tap)');
	const low = () =>
		controls.evaluateAll(
			(elements, limit) =>
				elements
					.map((element) => ({ element, bottom: element.getBoundingClientRect().bottom }))
					.filter(({ bottom }) => Math.round(bottom) > limit)
					.map(({ element, bottom }) => `${element.tagName} "${element.textContent}" ${bottom}`),
			page.viewportSize()!.height - 53
		);

	await mockApi(page, decisionApi(DECISION));
	await page.goto('/decision/fence');
	await expect(controls).toHaveCount(4);
	expect(await low()).toEqual([]);

	await mockApi(page, inboxOf(...THIRTY_TITLES));
	await page.goto('/');
	await expect(page.getByText('Question 30', { exact: true })).toBeVisible();
	await mockApi(page, inboxOf(...THIRTY_TITLES, 'Question 31'));
	await page.evaluate(() => window.dispatchEvent(new Event('inbox-changed')));
	await expect(page.getByText('1 new', { exact: true })).toBeVisible();
	await expect(controls).toHaveCount(1);
	expect(await low()).toEqual([]);
});

test('a project heading stands below the notch and has no empty space above it', async ({ page }) => {
	await replaceInsets(page);
	await prepare(page, { api: inboxOf(...THIRTY_TITLES) });
	await page.goto('/');
	const heading = page.getByRole('heading', { level: 2 });
	await expect(heading).toHaveCSS('padding-top', '16px');

	// As after the last answer of a project: the address names the section.
	await page.evaluate(() => document.querySelector('section')!.scrollIntoView());
	const top = (await heading.boundingBox())!.y;
	expect(top + 16).toBeGreaterThanOrEqual(51);
	const { y, height } = (await heading.boundingBox())!;
	const firstRow = (await page.locator('li').first().boundingBox())!;
	expect(firstRow.y).toBeGreaterThanOrEqual(y + height - 0.5);

	await page.evaluate(() => window.scrollBy(0, 400));
	expect((await heading.boundingBox())!.y + 16).toBeGreaterThanOrEqual(51);
	// No row shows between the edge of the screen and the heading.
	const rows = await page.evaluate(() =>
		[1, 10, 20, 30, 40, 50].filter((y) => document.elementFromPoint(150, y)?.closest('li'))
	);
	expect(rows).toEqual([]);
});

for (const { name, connection, free } of [
	{ name: 'the home bar', connection: undefined, free: 53 },
	// The note is 2.5rem high above the home bar.
	{ name: 'the connection note', connection: 'lost' as const, free: 53 + 40 }
]) {
	test(`the form stands directly above ${name}, at the top and at the end`, async ({ page }) => {
		await replaceInsets(page);
		await prepare(page, { api: decisionApi(DECISION), connection });
		await page.goto('/decision/fence');
		const reply = page.getByRole('button', { name: 'Reply' });
		await expect(reply).toBeVisible();
		if (connection) await expect(page.getByText(NOTE, { exact: true })).toBeVisible();
		const space = async () => {
			const box = (await reply.boundingBox())!;
			return page.viewportSize()!.height - (box.y + box.height);
		};
		expect(await space()).toBeCloseTo(free, 0);
		await page.evaluate(() => window.scrollTo(0, document.documentElement.scrollHeight));
		expect(await space()).toBeCloseTo(free, 0);
	});
}

for (const { name, titles, text } of [
	{ name: 'on a short page', titles: [], text: 'Nothing needs you.' },
	{ name: 'at the end of a long page', titles: THIRTY_TITLES, text: 'Question 30' }
]) {
	test(`the connection note is at the bottom edge of the screen ${name}`, async ({ page }) => {
		await prepare(page, { api: inboxOf(...titles), connection: 'lost' });
		await page.goto('/');
		await expect(page.getByText(text, { exact: true })).toBeVisible();
		const note = page.getByText(NOTE, { exact: true });
		await expect(note).toBeVisible();
		await page.evaluate(() => window.scrollTo(0, document.documentElement.scrollHeight));
		const box = (await note.boundingBox())!;
		expect(page.viewportSize()!.height - (box.y + box.height)).toBeCloseTo(0, 0);
	});
}

/** Add a script to the page as inline text, and tell if it ran. */
function runInlineScript(): boolean {
	const script = document.createElement('script');
	script.textContent = 'window.inlineScriptRan = true;';
	document.head.append(script);
	return 'inlineScriptRan' in window;
}

test("the page policy allows only the app's own script", async ({ page }) => {
	const html = readFileSync(new URL('../build/index.html', import.meta.url), 'utf8');
	const policy = /<meta http-equiv="content-security-policy" content="([^"]*)"/.exec(html)?.[1] ?? '';
	const sources = new Map(
		policy.split(';').map((directive) => {
			const [name, ...values] = directive.trim().split(/\s+/);
			return [name, values];
		})
	);
	// A policy in a meta tag does not cover what comes before it.
	const before = html.slice(0, html.indexOf('<meta http-equiv="content-security-policy"'));
	expect(before).not.toMatch(/<script|(src|href)\s*=\s*["']?(https?:)?\/\//i);
	// Such a directive wins over script-src.
	expect([...sources.keys()].filter((name) => name.startsWith('script-src-'))).toEqual([]);
	const script = sources.get('script-src') ?? [];
	expect(script.filter((source) => !source.startsWith("'sha256-"))).toEqual(["'self'"]);
	expect(sources.get('img-src')).toEqual(["'self'"]);
	expect(sources.get('connect-src')).toEqual(["'self'"]);

	// Without a policy the same script runs, so the check below can fail.
	await page.route('**/no-policy', (route) =>
		route.fulfill({ contentType: 'text/html', body: '<!doctype html><title>No policy</title>' })
	);
	await page.goto('/no-policy');
	expect(await page.evaluate(runInlineScript)).toBe(true);

	// The preview server makes its own page, with the policy in a header. Test the file that ships.
	await mockApi(page, CASES[0].api);
	await page.route('**/login', (route) => route.fulfill({ contentType: 'text/html', body: html }));
	await page.goto('/login');
	await expect(page.getByText('Token', { exact: true })).toBeVisible();
	expect(await page.evaluate(runInlineScript)).toBe(false);
});
