// Tap rule tests: which controls of a Svelte text lack the class "tap", and the app's own files.
import { expect, it } from 'vitest';
import { tapFaults } from './touch-targets';

const APP_FILES = import.meta.glob<string>('/src/**/*.svelte', {
	query: '?raw',
	import: 'default',
	eager: true
});

function fault(line: number, name: string) {
	return `line ${line}: <${name}> has no class "tap"`;
}

it('control_without_tap_class_fails', () => {
	const markup = `<button>Save</button>
<a href="/x">Go</a>
<div>
	<input type="text" />
	<textarea class="wide"></textarea>
</div>
<select><option>One</option></select>`;

	expect(tapFaults(markup)).toEqual([
		'line 1: <button> has no class "tap"',
		'line 2: <a> has no class "tap"',
		'line 4: <input> has no class "tap"',
		'line 5: <textarea> has no class "tap"',
		'line 7: <select> has no class "tap"'
	]);
});

it('control_with_tap_class_passes', () => {
	const markup = `<button class="tap">Save</button>
<a href="/x" class="primary tap">Go</a>
<input type="text" class="tap wide" />
<textarea class='wide
	tap
	tall'></textarea>
<select class=tap><option>One</option></select>`;

	expect(tapFaults(markup)).toEqual([]);
});

it('only_the_controls_without_tap_are_listed', () => {
	const markup = `<button class="tap">Save</button>
<button class="wide">Send</button>
<a class="tap" href="/x">Go</a>
<button>Stop</button> <a href="/y">Back</a>
<input class="tap" />`;

	expect(tapFaults(markup)).toEqual([fault(2, 'button'), fault(4, 'button'), fault(4, 'a')]);
});

it.each([
	['no attribute', '<a>x</a>'],
	['spread', '<a {...x}>x</a>'],
	['handler', '<a onclick={x}>x</a>']
])('link_without_a_written_href_fails: %s', (_case, markup) => {
	expect(tapFaults(markup)).toEqual([fault(1, 'a')]);
});

it.each([
	['class after a handler', '<button onclick={() => go()} class="tap">x</button>', []],
	['class after a text', '<button title="a > b" class="tap">x</button>', []],
	[
		'spread after a handler',
		'<button class="tap" onclick={() => go()} {...x}>x</button>',
		[fault(1, 'button')]
	]
])('greater_than_sign_in_an_attribute_does_not_end_the_tag: %s', (_case, markup, faults) => {
	expect(tapFaults(markup)).toEqual(faults);
});

it.each([
	['longer word', '<button class="tapped">x</button>'],
	['hyphen before', '<button class="no-tap">x</button>'],
	['hyphen after', '<button class="tap-wide">x</button>'],
	['empty class', '<button class="">x</button>'],
	['other attribute', '<button title="tap" data-class="tap">x</button>'],
	['text', '<button>tap</button>']
])('text_that_only_resembles_the_tap_class_fails: %s', (_case, markup) => {
	expect(tapFaults(markup)).toEqual([fault(1, 'button')]);
});

it.each([
	['expression after', '<button class="tap {kind}">x</button>'],
	['expression before', '<button class="{kind} tap">x</button>'],
	['expressions around', '<button class="{kind} tap {size}">x</button>'],
	['joined word beside a fixed tap', '<button class="tap{x} tap">x</button>']
])('fixed_tap_beside_an_expression_passes: %s', (_case, markup) => {
	expect(tapFaults(markup)).toEqual([]);
});

it.each([
	['class={x}', '<button class={x}>x</button>'],
	['class="{x}"', '<button class="{x}">x</button>'],
	['class="tap{x}"', '<button class="tap{x}">x</button>'],
	['class="{x}tap"', '<button class="{x}tap">x</button>'],
	['joined after a fixed word', '<button class="wide tap{x}">x</button>'],
	['joined between fixed words', '<button class="wide {x}tap tall">x</button>'],
	['tap in a condition', `<button class={x ? 'tap' : 'wide'}>x</button>`],
	['tap in a condition in the text', `<button class="wide {x ? 'tap' : ''}">x</button>`],
	['tap in a template text', '<button class={`tap ${x}`}>x</button>']
])('class_that_depends_on_an_expression_fails: %s', (_case, markup) => {
	expect(tapFaults(markup)).toEqual([fault(1, 'button')]);
});

it.each([
	['alone', '<a href="/x" class:tap={x}>x</a>'],
	['short form', '<a href="/x" class:tap>x</a>'],
	['after a fixed tap', '<a href="/x" class="tap" class:tap={x}>x</a>'],
	['before a fixed tap', '<a href="/x" class:tap={x} class="tap">x</a>']
])('tap_class_directive_fails: %s', (_case, markup) => {
	expect(tapFaults(markup)).toEqual([fault(1, 'a')]);
});

it('other_class_directive_beside_a_fixed_tap_passes', () => {
	expect(tapFaults('<a href="/x" class="tap" class:tapped={x}>x</a>')).toEqual([]);
});

it.each([
	['use', '<button class="tap" use:act>x</button>'],
	['attach', '<button class="tap" {@attach act}>x</button>'],
	['style', '<button class="tap" style:width={x}>x</button>'],
	['transition', '<button class="tap" transition:fade>x</button>'],
	['bind', '<input class="tap" bind:value={x} />']
])('directive_after_a_fixed_tap_passes: %s', (_case, markup) => {
	expect(tapFaults(markup)).toEqual([]);
});

it.each([
	['alone', '<select {...x}></select>'],
	['after the class', '<select class="tap" {...x}></select>'],
	['after the class and an attribute', '<select class="tap" name="n" {...x}></select>'],
	['before and after the class', '<select {...x} class="tap" {...y}></select>'],
	['between the class and an attribute', '<select class="tap" {...x} name="n"></select>']
])('spread_that_can_replace_the_class_fails: %s', (_case, markup) => {
	expect(tapFaults(markup)).toEqual([fault(1, 'select')]);
});

it('spread_before_the_class_passes', () => {
	expect(tapFaults('<select {...x} class="tap"></select>')).toEqual([]);
});

it.each([
	['alone', '<input type="hidden" name="n" />'],
	['spread before the type', '<input {...x} type="hidden" />'],
	['binding after the type', '<input type="hidden" bind:value={x} />'],
	['action after the type', '<input type="hidden" use:act />'],
	['attachment after the type', '<input type="hidden" {@attach act} />']
])('hidden_input_is_no_control: %s', (_case, markup) => {
	expect(tapFaults(markup)).toEqual([]);
});

it.each([
	['spread after the type', 'input', '<input type="hidden" {...x} />'],
	['type from an expression', 'input', '<input type={hidden} />'],
	['other type', 'input', '<input type="text" name="hidden" />'],
	['other element', 'button', '<button type="hidden">x</button>'],
	['spread between the type and an attribute', 'input', '<input type="hidden" {...x} name="n" />'],
	['hidden in a condition', 'input', `<input type={x ? 'hidden' : 'text'} />`],
	['checkbox', 'input', '<input type="checkbox" />'],
	['radio', 'input', '<input type="radio" />'],
	['file', 'input', '<input type="file" />'],
	['range', 'input', '<input type="range" />'],
	['submit', 'input', '<input type="submit" />']
])('control_that_is_not_surely_a_hidden_input_fails: %s', (_case, name, markup) => {
	expect(tapFaults(markup)).toEqual([fault(1, name)]);
});

it('svelte_element_counts_as_a_control', () => {
	const markup = `<svelte:element this={x}>One</svelte:element>
<svelte:element this={x} class="tap">Two</svelte:element>
<svelte:element this={x} class="tap" {...y}>Three</svelte:element>`;

	expect(tapFaults(markup)).toEqual([fault(1, 'svelte:element'), fault(3, 'svelte:element')]);
});

it.each([
	[
		'if',
		`{#if x}
	<button>One</button>
	<button class="tap">Two</button>
{:else if y}
	<a href="/x">Three</a>
{:else}
	<input />
{/if}`,
		[fault(2, 'button'), fault(5, 'a'), fault(7, 'input')]
	],
	[
		'each',
		`{#each items as item (item.id)}
	<a class="tap" href={item.url}>One</a>
	<a href={item.url}>Two</a>
{:else}
	<button>Three</button>
{/each}`,
		[fault(3, 'a'), fault(5, 'button')]
	],
	[
		'snippet',
		`{#snippet row(item)}
	<textarea class="tap"></textarea>
	<p><textarea></textarea></p>
{/snippet}
{@render row(x)}`,
		[fault(3, 'textarea')]
	],
	[
		'component children',
		`<Panel title="x">
	<select class="tap"></select>
	<select></select>
	{#snippet foot()}
		{#if x}<button>One</button>{/if}
	{/snippet}
</Panel>`,
		[fault(3, 'select'), fault(5, 'button')]
	],
	[
		'await and key',
		`{#await x}
	<button>One</button>
{:then y}
	<a href="/x">Two</a>
{:catch z}
	<input />
{/await}
{#key x}<select></select>{/key}`,
		[fault(2, 'button'), fault(4, 'a'), fault(6, 'input'), fault(8, 'select')]
	],
	['boundary', '<svelte:boundary><button>One</button></svelte:boundary>', [fault(1, 'button')]],
	['slot', '<slot><button>One</button></slot>', [fault(1, 'button')]],
	[
		'fragment',
		'<Panel><svelte:fragment slot="foot"><a href="/x">One</a></svelte:fragment></Panel>',
		[fault(1, 'a')]
	],
	[
		'dynamic component',
		'<svelte:component this={x}><input /></svelte:component>',
		[fault(1, 'input')]
	]
])('control_inside_a_block_or_component_is_found: %s', (_case, markup, faults) => {
	expect(tapFaults(markup)).toEqual(faults);
});

it('control_inside_a_control_is_found', () => {
	const markup = `<a href="/x">
	<input />
</a>
<a href="/y" class="tap">
	<textarea></textarea>
</a>`;

	expect(tapFaults(markup)).toEqual([fault(1, 'a'), fault(2, 'input'), fault(5, 'textarea')]);
});

it('control_in_a_comment_or_a_script_text_is_ignored', () => {
	const markup = `<script>
	const text = '<button>One</button>';
</script>

<!-- <button>Two</button> -->
<!--
	<a href="/x">Three</a>
-->
<button>Four</button>`;

	expect(tapFaults(markup)).toEqual([fault(9, 'button')]);
});

it('fault_names_the_line_where_the_element_starts', () => {
	const markup = `
<p>One</p>

<button
	type="button"
	class="wide"
>
	Two
</button>`;

	expect(tapFaults(markup)).toEqual([fault(4, 'button')]);
});

it.each([
	['empty text', ''],
	['plain elements', '<article><abbr>a</abbr><label for="n">button</label></article>'],
	['components', '<Button>One</Button><Panel.Input /><A href="/x" />']
])('markup_without_controls_has_no_faults: %s', (_case, markup) => {
	expect(tapFaults(markup)).toEqual([]);
});

it('markup_that_does_not_parse_throws', () => {
	expect(() => tapFaults('{#if x}<button class="tap">One</button>')).toThrow();
});

it('each_svelte_file_of_the_app_passes', () => {
	const files = Object.entries(APP_FILES);
	expect(files.length).toBeGreaterThan(0);

	const faults = new Map<string, string[]>();
	for (const [name, markup] of files) {
		const lines = tapFaults(markup);
		if (lines.length > 0) faults.set(name, lines);
	}

	expect(faults).toEqual(new Map());
});
