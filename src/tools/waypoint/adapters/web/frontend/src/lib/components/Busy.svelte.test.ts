// Busy button tests: what the pages do not show, a failed action and the type.
import { render, screen, waitFor } from '@testing-library/svelte';
import { createRawSnippet } from 'svelte';
import { expect, it, vi } from 'vitest';
import Busy from './Busy.svelte';

const children = createRawSnippet(() => ({ render: () => '<span>Send</span>' }));

function button() {
	return screen.getByRole<HTMLButtonElement>('button');
}

it('button_is_free_again_after_a_failed_action', async () => {
	const action = Promise.withResolvers<void>();
	const run = vi.fn(async () => {}).mockImplementationOnce(() => action.promise);
	const { component } = render(Busy, { props: { run, children } });

	const end = component.start();
	await waitFor(() => expect(button().textContent?.trim()).toBe('Working...'));
	expect(button().disabled).toBe(true);
	action.reject(new Error('The action failed.'));

	// start() hides no error of the action.
	await expect(end).rejects.toThrow('The action failed.');
	await waitFor(() => expect(button().textContent?.trim()).toBe('Send'));
	expect(button().disabled).toBe(false);
	expect(button().getAttribute('aria-busy')).toBe('false');
	await component.start();
	expect(run).toHaveBeenCalledTimes(2);
});

it.each([
	['no type', {}, 'button', 1],
	['button', { type: 'button' as const }, 'button', 1],
	// The submit handler of the form starts the action, not the click.
	['submit', { type: 'submit' as const }, 'submit', 0]
])('click_starts_the_action_for_type_button_only: %s', async (_case, props, type, calls) => {
	const run = vi.fn(async () => {});
	render(Busy, { props: { run, children, ...props } });
	expect(button().getAttribute('type')).toBe(type);

	button().click();

	await waitFor(() => expect(button().disabled).toBe(false));
	expect(run).toHaveBeenCalledTimes(calls);
});

it.each([
	['no kind', {}, 'tap main'],
	['main', { kind: 'main' as const }, 'tap main'],
	['plain', { kind: 'plain' as const }, 'tap plain']
])('kind_gives_the_look_of_the_button: %s', (_case, props, look) => {
	render(Busy, { props: { run: async () => {}, children, ...props } });

	expect(button().className).toBe(look);
});
