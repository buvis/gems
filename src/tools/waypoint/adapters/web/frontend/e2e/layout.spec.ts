import { readFileSync } from 'node:fs';
import { expect, test, type Page } from '@playwright/test';
import { checkLayout } from './layout';

interface Case {
	name: string;
	path: string;
	/** A text that only the finished page shows. */
	text: string;
	/** The number of visible controls, so that a page without its controls does not pass. */
	controls: number;
	/** The mock answer for each path of the API. Each other path gets 404. */
	api: Record<string, { status: number; json: unknown }>;
}

const CASES: Case[] = [
	{
		name: 'login page',
		path: '/login',
		text: 'Token',
		controls: 3,
		api: { '/api/session': { status: 401, json: { error: 'Log in to go on.' } } }
	},
	{
		name: 'first page',
		path: '/',
		text: 'Nothing needs you.',
		controls: 0,
		api: { '/api/session': { status: 200, json: {} } }
	}
];

async function mockApi(page: Page, api: Case['api']): Promise<void> {
	await page.route('**/api/**', (route) =>
		route.fulfill(
			api[new URL(route.request().url()).pathname] ?? { status: 404, json: { error: 'Not found.' } }
		)
	);
}

for (const { name, path, text, controls, api } of CASES) {
	test(`${name}: no sideways scroll`, async ({ page }) => {
		await mockApi(page, api);
		expect((await checkLayout(page, path, text)).sideways).toBeLessThanOrEqual(0);
	});

	test(`${name}: each control is 44 px or more`, async ({ page }) => {
		await mockApi(page, api);
		expect((await checkLayout(page, path, text)).small).toEqual([]);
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
				<p>Faults</p>
				<div style="width: 600px">wide</div>
				<button class="tap">good</button>
				<button class="tap" style="height: 43px">low</button>
				<button class="tap" style="width: 43px">narrow</button>
				<button class="tap" style="height: 43px; display: none">hidden</button>`
		})
	);

	expect(await checkLayout(page, '/faults', 'Faults')).toEqual({
		sideways: 600 - page.viewportSize()!.width,
		small: ['button "low" 44 by 43', 'button "narrow" 43 by 44']
	});
});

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
	await page.route('**/login', (route) => route.fulfill({ contentType: 'text/html', body: html }));
	await page.goto('/login');
	await expect(page.getByText('Token', { exact: true })).toBeVisible();
	expect(await page.evaluate(runInlineScript)).toBe(false);
});
