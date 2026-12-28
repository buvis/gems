// Text of an agent as HTML: what the person reads, and what can never get into
// the page.
import { expect, it } from 'vitest';
import { renderMarkdown } from './markdown';

const SAFE_ELEMENTS = (
	'p br a code pre em strong ul ol li h1 h2 h3 h4 h5 h6 blockquote hr ' +
	'table thead tbody tr th td'
).split(' ');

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

it.each([
	'<ScRiPt src="https://bad.example/x.js"></sCrIpT>',
	'<svg onload=alert(1)>',
	'<svg/onload=alert(1)>',
	'<a href="javascript:alert(1)" onclick="alert(1)">x</a>',
	'<a href="https://docs.example/a">x</a>',
	'<iframe src="javascript:alert(1)"></iframe>',
	'<img src=x onerror=alert(1)//',
	'<b>bold</b>',
	'<!-- a comment -->'
])('html_is_shown_as_text: %s', (html) => {
	expect(textOf(render(html))).toBe(html);
	expect(textOf(render(`Words before ${html}`))).toBe(`Words before ${html}`);
});

it.each([
	['[x](<javascript:alert(1)>)', '[x](javascript:alert(1))'],
	['[x](javascript&colon;alert(1))', '[x](javascript:alert(1))'],
	['[x](data:text/html,<script>alert(1)</script>)', '[x](data:text/html,'],
	['[x](docs/<img/src=x/onerror=alert(1)>)', '[x](docs/'],
	['[<img src=x onerror=alert(1)>](https://docs.example/a)', '<img src=x onerror=alert(1)>'],
	['[<script>alert(1)</script>](docs/a.md)', '[<script>alert(1)</script>](docs/a.md)'],
	['![x" onerror="alert(1)](https://img.example/a.png)', 'x" onerror="alert(1)'],
	['![](x"onerror="alert(1))', 'onerror'],
	['![x](a.png \'b" onerror="alert(1)\')', 'x'],
	['<https://docs.example/"onclick="alert(1)>', 'https://docs.example/'],
	['# <img src=x onerror=alert(1)>', '<img src=x onerror=alert(1)>'],
	['| <script>a</script> |\n| --- |\n| <svg onload=b> |', '<svg onload=b>'],
	['```x"onclick="alert(1)\nsome code\n```', 'some code'],
	['&lt;script&gt;alert(1)&lt;/script&gt;', '<script>alert(1)</script>']
])('hostile_markdown_is_safe_and_readable: %j', (text, shown) => {
	expect(textOf(render(text))).toContain(shown);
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
