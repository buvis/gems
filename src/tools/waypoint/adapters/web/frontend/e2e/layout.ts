import { expect, type Page } from '@playwright/test';

export interface Layout {
	/** The number of pixels by which the document is wider than the screen. 0 or less is good. */
	sideways: number;
	/** The visible elements of "main" that go over the left or the right edge of the screen. */
	outside: string[];
	/** The visible elements with the class "tap" that are smaller than 44 by 44 px. */
	small: string[];
	/** The visible elements with the class "tap" that a tap near one of the four edges does not reach. */
	blocked: string[];
	/** The visible fields with text below 16 px: iOS zooms the page when such a field gets the focus. */
	smallText: string[];
}

/** Open a page, wait until it shows each of the texts, and measure it. */
export async function checkLayout(page: Page, path: string, ...texts: string[]): Promise<Layout> {
	await page.goto(path);
	for (const text of texts) {
		await expect(page.getByText(text, { exact: true })).toBeVisible();
	}
	return page.evaluate(measure, page.viewportSize()!.width);
}

/** Runs in the browser, so it can use nothing from outside its own body. */
function measure(width: number): Layout {
	const visible = (selector: string) =>
		[...document.querySelectorAll(selector)].filter((element) => element.checkVisibility());
	const name = (element: Element) =>
		`${element.tagName.toLowerCase()} "${element.textContent.trim()}"`;
	const fontSize = (element: Element) => getComputedStyle(element).fontSize;

	// Not clientWidth: a phone engine can widen the layout to fit the content.
	const sideways = document.documentElement.scrollWidth - width;
	const outside = visible('main *')
		.filter((element) => !element.parentElement?.closest('pre')) // the content of a "pre" may scroll
		.filter((element) => {
			const { left, right } = element.getBoundingClientRect();
			return left < 0 || right > width;
		})
		.map(name);
	const small = visible('.tap')
		.map((element) => ({ element, box: element.getBoundingClientRect() }))
		.filter(({ box }) => box.width < 44 || box.height < 44)
		.map(({ element, box }) => `${name(element)} ${box.width} by ${box.height}`);
	const smallText = visible('input, textarea, select')
		.filter((element) => parseFloat(fontSize(element)) < 16)
		.map((element) => `${name(element)} ${fontSize(element)}`);

	// The last measurement, because it scrolls the page.
	const blocked = visible('.tap')
		.filter((element) => {
			element.scrollIntoView({ block: 'center', behavior: 'instant' });
			const { left, right, top, bottom } = element.getBoundingClientRect();
			const [x, y] = [(left + right) / 2, (top + bottom) / 2];
			const edges = [[x, top + 1], [x, bottom - 1], [left + 1, y], [right - 1, y]];
			return !edges.every(([x, y]) => element.contains(document.elementFromPoint(x, y)));
		})
		.map(name);

	return { sideways, outside, small, blocked, smallText };
}
