// Text of an agent as HTML: what the person reads, and what can never get into
// the page.
import { expect, it } from 'vitest';
import { renderMarkdown } from './markdown';

const SAFE_ELEMENTS = (
	'p br a code pre em strong s ul ol li h1 h2 h3 h4 h5 h6 blockquote hr ' +
	'table thead tbody tr th td'
).split(' ');

const HOSTILE_HTML = [
	'<ScRiPt src="https://bad.example/x.js"></sCrIpT>',
	'<svg onload=alert(1)>',
	'<svg/onload=alert(1)>',
	'<a href="javascript:alert(1)" onclick="alert(1)">x</a>',
	'<a href="https://docs.example/a">x</a>',
	'<iframe src="javascript:alert(1)"></iframe>',
	'<img src=x onerror=alert(1)//',
	'<b>bold</b>',
	'<!-- a comment -->'
];

/** One line of Markdown, and the exact text that the person reads. */
const HOSTILE_MARKDOWN: [string, string][] = [
	['[x](javascript:alert(1))', '[x](javascript:alert(1))'],
	['<javascript:alert(1)>', '<javascript:alert(1)>'],
	['[x](<javascript:alert(1)>)', '[x](javascript:alert(1))'],
	['[x](javascript&colon;alert(1))', '[x](javascript:alert(1))'],
	[
		'[x](data:text/html,<script>alert(1)</script>)',
		'[x](data:text/html,%3Cscript%3Ealert(1)%3C/script%3E)'
	],
	['[x](docs/<img/src=x/onerror=alert(1)>)', '[x](docs/%3Cimg/src=x/onerror=alert(1)%3E)'],
	['[<img src=x onerror=alert(1)>](https://docs.example/a)', '<img src=x onerror=alert(1)>'],
	['[<script>alert(1)</script>](docs/a.md)', '[<script>alert(1)</script>](docs/a.md)'],
	['![<img src=x onerror=alert(1)>](a.png)', '<img src=x onerror=alert(1)>'],
	['![x" onerror="alert(1)](https://img.example/a.png)', 'x" onerror="alert(1)'],
	['![](x"onerror="alert(1))', 'x%22onerror=%22alert(1)'],
	['![x](a.png \'b" onerror="alert(1)\')', 'x'],
	['<https://docs.example/"onclick="alert(1)>', 'https://docs.example/"onclick="alert(1)'],
	['&lt;script&gt;alert(1)&lt;/script&gt;', '<script>alert(1)</script>']
];

const HOSTILE: [string, string][] = [
	['<img src=x onerror=alert(1)>', '<img src=x onerror=alert(1)>'],
	['<script>alert(1)</script>', '<script>alert(1)</script>'],
	...HOSTILE_HTML.map((html): [string, string] => [html, html]),
	...HOSTILE_MARKDOWN
];

/** The text in a DOM. Each text of this file must pass the checks for safe HTML. */
function render(text: string): HTMLElement {
	const page = new DOMParser().parseFromString(renderMarkdown(text), 'text/html');
	// The parser moves a script at the start into the head.
	for (const element of Array.from(page.querySelectorAll('head *, body *'))) {
		expect(SAFE_ELEMENTS, text).toContain(element.localName);
		for (const { name, value } of Array.from(element.attributes)) {
			expect(name, text).not.toMatch(/^on/i);
			if (name === 'href') expect(value, text).toMatch(/^https?:\/\//i);
		}
	}
	return page.body;
}

function textOf(page: HTMLElement) {
	return page.textContent?.trim();
}

function texts(page: HTMLElement, selector: string) {
	return Array.from(page.querySelectorAll(selector), (element) => element.textContent);
}

function links(page: HTMLElement) {
	return Array.from(page.querySelectorAll('a'), (link) => [
		link.textContent,
		link.getAttribute('href')
	]);
}

function attributes(element: Element | null) {
	return Object.fromEntries(
		Array.from(element?.attributes ?? [], ({ name, value }) => [name, value])
	);
}

/** The person reads exactly this text, and there is no link. */
function expectNoLink(text: string, shown: string) {
	const page = render(text);
	expect(links(page), text).toEqual([]);
	expect(textOf(page), text).toBe(shown);
}

it('script_tag_is_shown_as_text', () => {
	const page = render('Before <script>alert(1)</script> after');

	expect(page.querySelector('script')).toBeNull();
	expect(textOf(page)).toBe('Before <script>alert(1)</script> after');
});

it('onerror_image_is_shown_as_link_text', () => {
	const tag = '<img src=x onerror=alert(1)>';
	for (const [text, shown] of [
		[tag, tag],
		[`![${tag}](https://img.example/a.png)`, tag],
		['![the plan](x"onerror="alert(1))', 'the plan']
	]) {
		const page = render(text);
		expect(page.querySelector('img'), text).toBeNull();
		expect(textOf(page), text).toBe(shown);
	}
});

it('javascript_link_is_not_a_link', () => {
	expectNoLink('[x](javascript:alert(1))', '[x](javascript:alert(1))');

	// The word in the path of a web address is harmless.
	expect(links(render('[x](https://docs.example/javascript:alert(1))'))).toEqual([
		['x', 'https://docs.example/javascript:alert(1)']
	]);
});

it.each(HOSTILE_HTML)('html_is_shown_as_text: %s', (html) => {
	expect(textOf(render(html))).toBe(html);
	expect(textOf(render(`Words before ${html}`))).toBe(`Words before ${html}`);
});

it.each([
	...HOSTILE_MARKDOWN,
	['```x"onclick="alert(1)\nsome code\n```', 'some code']
])('hostile_markdown_is_safe_and_readable: %j', (text, shown) => {
	expect(textOf(render(text))).toBe(shown);
});

it.each([
	['a fence with a language', (text: string) => `\`\`\`html\n${text}\n\`\`\``],
	['an indented block', (text: string) => `Look:\n\n    ${text}`]
])('hostile_text_in_code_is_shown_as_it_is: %s', (_place, put) => {
	for (const [text] of HOSTILE) {
		const page = render(put(text));
		expect(texts(page, 'pre > code'), text).toEqual([`${text}\n`]);
		expect(page.querySelector('code *'), text).toBeNull();
	}
});

it.each([
	['li', (text: string) => `- ${text}`],
	['blockquote', (text: string) => `> ${text}`],
	['h1', (text: string) => `# ${text}`],
	['th', (text: string) => `| ${text} |\n| --- |\n| x |`],
	['td', (text: string) => `| x |\n| --- |\n| ${text} |`]
])('hostile_text_is_safe_and_readable_in_each_place: %s', (selector, put) => {
	for (const [text, shown] of HOSTILE) {
		const found = texts(render(put(text)), selector);
		expect(found.map((part) => part?.trim()), text).toEqual([shown]);
	}
});

it('usual_markdown_has_its_form', () => {
	const page = render(
		'# Plan\n\nSteps\n---\n\n- one\n- two\n\n> quote\n\n*now* **then**\n\n---\n\n3. three\n4. four'
	);

	expect(texts(page, 'h1')).toEqual(['Plan']);
	expect(texts(page, 'h2')).toEqual(['Steps']);
	expect(texts(page, 'ul > li')).toEqual(['one', 'two']);
	expect(texts(page, 'blockquote > p')).toEqual(['quote']);
	expect(texts(page, 'em')).toEqual(['now']);
	expect(texts(page, 'strong')).toEqual(['then']);
	expect(page.querySelectorAll('hr')).toHaveLength(1);
	expect(texts(page, 'ol > li')).toEqual(['three', 'four']);
	expect(page.querySelector('ol')?.getAttribute('start')).toBe('3');
});

it('strikethrough_is_shown', () => {
	const page = render('~~old~~ new');

	expect(texts(page, 's')).toEqual(['old']);
	expect(textOf(page)).toBe('old new');
});

it.each(['Copy (c) and wait... then a--b', 'The "first" plan and the \'second\' plan'])(
	'usual_text_does_not_change: %s',
	(text) => {
		expectNoLink(text, text);
	}
);

it('long_text_is_complete', () => {
	const line = `${'word '.repeat(5000)}END`;
	expect(textOf(render(line))).toBe(line);

	const parts = Array.from({ length: 1000 }, (_, index) => `part ${index}`);
	expect(texts(render(parts.join('\n\n')), 'p')).toEqual(parts);
});

it.each([
	'https://docs.example/a',
	'http://docs.example/b?x=1&y=2#part',
	'HTTPS://docs.example/Guide',
	'hTTp://docs.example/c'
])('web_address_opens_in_a_new_tab: %s', (address) => {
	for (const text of [`[the **guide**](${address})`, `[the **guide**][one]\n\n[one]: ${address}`]) {
		const page = render(text);
		expect(links(page)).toEqual([['the guide', address]]);
		expect(attributes(page.querySelector('a'))).toEqual({
			href: address,
			target: '_blank',
			rel: 'noopener noreferrer'
		});
		expect(texts(page, 'a strong')).toEqual(['guide']);
		expect(textOf(page)).toBe('the guide');
	}
});

it('web_address_in_angle_brackets_is_a_link', () => {
	const page = render('See <https://docs.example/a>.');

	expect(attributes(page.querySelector('a'))).toEqual({
		href: 'https://docs.example/a',
		target: '_blank',
		rel: 'noopener noreferrer'
	});
	expect(textOf(page)).toBe('See https://docs.example/a.');
});

it.each([
	'[x](JaVaScRiPt:alert(1))',
	'[x](java\tscript:alert(1))',
	'[x](data:text/html;base64,PHA+)',
	'[x](vbscript:msgbox(1))',
	'[x](mailto:a@b.example)',
	'[x](ftp://files.example/a)',
	'[x](//host.example/x)',
	'[x](https:docs.example)',
	'[x](http:/docs.example/a)',
	'[x](httpx://docs.example/a)',
	'[x](docs/https://docs.example/a)',
	'[plan](docs/plan.md)',
	'[plan](../notes/next.md#step-2)',
	'[plan](/notes/next.md)',
	'[plan](#step-2)',
	// Without the escape, the page shows `<` for `&lt`.
	'[plan](a.md?x=1&lt=2)',
	'handlers[name]()',
	'[]()',
	'<javascript:x>',
	'<ftp://files.example/a>',
	'<a@b.example>'
])('other_address_is_shown_as_its_markdown: %j', (text) => {
	expectNoLink(text, text);
	expectNoLink(`First ${text} then more`, `First ${text} then more`);
});

it.each([
	['[x](java&#115;cript:alert(1))', '[x](javascript:alert(1))'],
	['[x](java&#9;script:alert(1))', '[x](java%09script:alert(1))'],
	['[x][one]\n\n[one]: javascript:alert(1)', '[x](javascript:alert(1))'],
	['[one]\n\n[one]: docs/plan.md', '[one](docs/plan.md)']
])('refused_address_is_shown_after_it_is_resolved: %j', (text, shown) => {
	expectNoLink(text, shown);
});

it.each<[string, string, string[][]]>([
	['[plan](docs/plán.md)', '[plan](docs/plán.md)', []],
	['[plan](docs/計画.md)', '[plan](docs/計画.md)', []],
	['[plan](<docs/my plán.md>)', '[plan](docs/my%20plán.md)', []],
	['[plan](docs/<plán>.md)', '[plan](docs/%3Cplán%3E.md)', []],
	['<notes:docs/plán.md>', '<notes:docs/plán.md>', []],
	['![](docs/plán.md)', 'docs/plán.md', []],
	['![](docs/計画.md)', 'docs/計画.md', []],
	// These bytes are no valid text.
	['[plan](docs/a%FF.md)', '[plan](docs/a%FF.md)', []],
	['![](docs/a%FF.md)', 'docs/a%FF.md', []],
	[
		'[plan](https://docs.example/plán.md)',
		'plan',
		[['plan', 'https://docs.example/pl%C3%A1n.md']]
	]
])('letters_of_an_address_are_readable: %s', (text, shown, shownLinks) => {
	const page = render(text);
	expect(textOf(page)).toBe(shown);
	expect(links(page)).toEqual(shownLinks);
});

it('refused_link_keeps_the_bold_of_its_text', () => {
	const text = 'Read [the **new** plan](docs/plan.md) today';

	expectNoLink(text, 'Read [the new plan](docs/plan.md) today');
	expect(texts(render(text), 'strong')).toEqual(['new']);
});

it('each_link_side_by_side_has_its_own_address', () => {
	const refused = '[one](docs/one.md)';
	const good = '[two](https://docs.example/two)';

	for (const [text, shown] of [
		[`${refused} ${good}`, `${refused} two`],
		[`${good} ${refused}`, `two ${refused}`],
		[`${refused}${good}[three](docs/three.md)`, `${refused}two[three](docs/three.md)`]
	]) {
		const page = render(text);
		expect(links(page)).toEqual([['two', 'https://docs.example/two']]);
		expect(textOf(page)).toBe(shown);
	}
});

it('link_inside_a_link_keeps_its_own_end', () => {
	const goodInside = render('[see <https://docs.example/a> now](docs/plan.md)');
	expect(links(goodInside)).toEqual([['https://docs.example/a', 'https://docs.example/a']]);
	expect(textOf(goodInside)).toBe('[see https://docs.example/a now](docs/plan.md)');

	const refusedInside = render('[see <javascript:x> now](https://docs.example/a)');
	expect(links(refusedInside)).toEqual([['see <javascript:x> now', 'https://docs.example/a']]);
});

it('image_inside_a_link_is_its_description', () => {
	const image = '![the drawing](https://img.example/a.png)';

	expectNoLink(`[${image}](docs/plan.md)`, '[the drawing](docs/plan.md)');
	expect(links(render(`[${image}](https://docs.example/a)`))).toEqual([
		['the drawing', 'https://docs.example/a']
	]);
});

it.each(['https://img.example/a.png', 'img/b.png', 'javascript:alert(1)'])(
	'image_is_its_description_or_its_address: %s',
	(address) => {
		expectNoLink(`See ![the drawing](${address}) here`, 'See the drawing here');
		expectNoLink(`![a <b> & c](${address})`, 'a <b> & c');
		expectNoLink(`See ![](${address}) here`, `See ${address} here`);
	}
);

it('image_description_is_plain_text', () => {
	const page = render('![the **new** drawing](img/a.png)');

	expect(textOf(page)).toBe('the new drawing');
	expect(page.querySelector('strong')).toBeNull();

	const withCode = '![the `main` drawing](img/a.png)';
	expectNoLink(withCode, 'the main drawing');
	expect(render(withCode).querySelector('code')).toBeNull();
});

it('address_of_an_image_is_escaped', () => {
	expectNoLink('![](a.png?x=1&lt=2)', 'a.png?x=1&lt=2');
});

it('quote_cannot_leave_its_attribute', () => {
	const inAddress = render('[x](https://docs.example/a"onclick="alert(1))').querySelector('a');
	expect(Object.keys(attributes(inAddress)).sort()).toEqual(['href', 'rel', 'target']);
	expect(inAddress?.textContent).toBe('x');

	const title = 'b" onclick="alert(1)';
	const inTitle = render(`[x](https://docs.example/a '${title}')`).querySelector('a');
	// The contract does not say if a link keeps its title.
	const { title: shownTitle = title, ...others } = attributes(inTitle);
	expect(shownTitle).toBe(title);
	expect(others).toEqual({
		href: 'https://docs.example/a',
		target: '_blank',
		rel: 'noopener noreferrer'
	});
});

it.each(['See https://docs.example/a now', 'See www.docs.example now', 'Write to a@b.example'])(
	'bare_address_is_not_a_link: %s',
	(text) => {
		expectNoLink(text, text);
	}
);

it('each_line_break_stays', () => {
	const page = render('one\ntwo\nthree\n\nfour');

	expect(texts(page, 'p')).toEqual(['one\ntwo\nthree', 'four']);
	expect(page.querySelectorAll('br')).toHaveLength(2);
	expect(render('one two').querySelector('br')).toBeNull();

	// Two spaces or a backslash at the end of a line.
	for (const text of ['one  \ntwo', 'one\\\ntwo']) {
		const hard = render(text);
		expect(hard.querySelectorAll('br'), text).toHaveLength(1);
		expect(textOf(hard), text).toBe('one\ntwo');
	}
});

it('code_is_shown_as_it_is', () => {
	const code = '<b> & &lt; **x** [y](docs/y.md) ![z](z.png)';

	const span = render(`Run \`${code}\` now`);
	expect(texts(span, 'p > code')).toEqual([code]);
	expect(textOf(span)).toBe(`Run ${code} now`);

	const block = render(`\`\`\`\n${code}\nhandlers[name]()\n\`\`\``);
	expect(texts(block, 'pre > code')).toEqual([`${code}\nhandlers[name]()\n`]);
	for (const page of [span, block]) {
		expect(page.querySelector('strong, a, br')).toBeNull();
	}

	const tag = '<img src=x onerror=alert(1)>';
	const withLanguage = render(`\`\`\`html\n${tag}\n\`\`\``);
	expect(texts(withLanguage, 'pre > code')).toEqual([`${tag}\n`]);
	const indented = render(`Look:\n\n    ${tag}`);
	expect(texts(indented, 'pre > code')).toEqual([`${tag}\n`]);
});

it('table_is_shown_as_a_table', () => {
	const page = render('| Plan | Cost |\n| --- | --- |\n| one | 5 |\n| [two](docs/two.md) | 8 |');

	expect(texts(page, 'table th')).toEqual(['Plan', 'Cost']);
	expect(texts(page, 'table td')).toEqual(['one', '5', '[two](docs/two.md)', '8']);
});

it('empty_text_gives_an_empty_string', () => {
	expect(renderMarkdown('')).toBe('');
});

it('calls_do_not_influence_each_other', () => {
	const refused = '[one](docs/one.md)';
	const good = '[two](https://docs.example/two)';

	for (let round = 0; round < 2; round += 1) {
		expectNoLink(refused, refused);
		const page = render(good);
		expect(links(page)).toEqual([['two', 'https://docs.example/two']]);
		expect(textOf(page)).toBe('two');
	}
});
