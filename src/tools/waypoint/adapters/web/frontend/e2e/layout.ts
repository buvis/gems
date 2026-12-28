import { expect, type Page } from '@playwright/test';

export interface Layout {
	/** The number of pixels by which the document is wider than the screen. 0 or less is good. */
	sideways: number;
	/** The visible elements with the class "tap" that are smaller than 44 by 44 px. */
	small: string[];
}

/** Open a page, wait until it shows the text, and measure it. */
export async function checkLayout(page: Page, path: string, text: string): Promise<Layout> {
	await page.goto(path);
	await expect(page.getByText(text, { exact: true })).toBeVisible();

	// Not clientWidth: a phone engine can widen the layout to fit the content.
	const width = await page.evaluate(() => document.documentElement.scrollWidth);
	const small = await page.locator('.tap').evaluateAll((elements) =>
		elements
			.filter((element) => element.checkVisibility())
			.map((element) => ({ element, box: element.getBoundingClientRect() }))
			.filter(({ box }) => box.width < 44 || box.height < 44)
			.map(
				({ element, box }) =>
					`${element.tagName.toLowerCase()} "${element.textContent.trim()}" ${box.width} by ${box.height}`
			)
	);
	return { sideways: width - page.viewportSize()!.width, small };
}
