// Tap rule for the tests: which controls of a Svelte markup text lack the class "tap".
// Only tests import this module, so the compiler stays out of the build.
import { parse, type AST } from 'svelte/compiler';

type Control = AST.RegularElement | AST.SvelteElement;

const CONTROL_NAMES = ['button', 'a', 'input', 'textarea', 'select'];

function isFragment(value: unknown): value is AST.Fragment {
	return typeof value === 'object' && value !== null && 'type' in value && value.type === 'Fragment';
}

/** The text of an attribute with "{}" for each expression, or "" when it can be missing or replaced. */
function fixedText(control: Control, name: string): string {
	let text = '';
	for (const attribute of control.attributes) {
		if (attribute.type === 'SpreadAttribute') {
			text = '';
		} else if (
			attribute.type === 'Attribute' &&
			attribute.name === name &&
			Array.isArray(attribute.value)
		) {
			text = attribute.value.map((part) => (part.type === 'Text' ? part.data : '{}')).join('');
		}
	}
	return text;
}

function isControl(node: AST.Fragment['nodes'][number]): node is Control {
	if (node.type === 'SvelteElement') return true;
	if (node.type !== 'RegularElement' || !CONTROL_NAMES.includes(node.name)) return false;
	return node.name !== 'input' || fixedText(node, 'type') !== 'hidden';
}

function hasTap(control: Control): boolean {
	// The compiler types the name of a class directive as the text "class", so widen it to a string.
	const directives: string[] = control.attributes
		.filter((attribute) => attribute.type === 'ClassDirective')
		.map((attribute) => attribute.name);
	return !directives.includes('tap') && fixedText(control, 'class').split(/\s+/).includes('tap');
}

/** All controls below a fragment. Each block and element keeps its markup children in fragments. */
function controlsIn(fragment: AST.Fragment): Control[] {
	return fragment.nodes.flatMap((node) => [
		...(isControl(node) ? [node] : []),
		...Object.values(node).filter(isFragment).flatMap(controlsIn)
	]);
}

/** The controls of a Svelte markup text that lack the class "tap", one line each. */
export function tapFaults(markup: string): string[] {
	return controlsIn(parse(markup, { modern: true }).fragment)
		.filter((control) => !hasTap(control))
		.map((control) => {
			const line = markup.slice(0, control.start).split('\n').length;
			return `line ${line}: <${control.name}> has no class "tap"`;
		});
}
