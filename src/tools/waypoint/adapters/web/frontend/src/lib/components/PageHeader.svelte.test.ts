// Page header tests: the title, the Back control and the place line.
import { render, screen, within } from '@testing-library/svelte';
import { expect, it } from 'vitest';
import PageHeader from './PageHeader.svelte';

function placeText(container: Element) {
	return container.querySelector('.place')?.textContent?.trim() ?? '';
}

it.each([
	['Inbox', '/'],
	['Pick a colour', '/decisions?state=open']
])('header_shows_title_and_back_control: %s', (title, back) => {
	render(PageHeader, { props: { title, back } });

	const header = within(screen.getByRole('banner'));
	const heading = header.getByRole('heading', { level: 1 });
	const link = header.getByRole('link', { name: 'Back' });
	expect(heading.textContent).toBe(title);
	expect(link.getAttribute('href')).toBe(back);
	expect(link.compareDocumentPosition(heading)).toBe(Node.DOCUMENT_POSITION_FOLLOWING);
});

it('mounted_header_shows_its_new_title_back_control_and_place', async () => {
	const { container, rerender } = render(PageHeader, {
		props: { title: 'First', back: '/', place: { repository: 'garden', branch: 'master' } }
	});
	expect(placeText(container)).toBe('garden (master)');

	await rerender({ title: 'Second', back: '/x', place: { repository: 'other', branch: 'dev' } });

	expect(screen.getByRole('heading', { level: 1 }).textContent).toBe('Second');
	expect(screen.getByRole('link', { name: 'Back' }).getAttribute('href')).toBe('/x');
	expect(placeText(container)).toBe('other (dev)');

	await rerender({ title: 'Third', back: undefined, place: null });

	expect(screen.getByRole('heading', { level: 1 }).textContent).toBe('Third');
	expect(screen.queryByRole('link')).toBeNull();
	expect(placeText(container)).toBe('');
});

// Without it, the swipe back of iOS goes from the inbox to the page that the person just left.
it('back_control_replaces_the_page_in_the_history', () => {
	render(PageHeader, { props: { title: 'Pick a colour', back: '/' } });

	const link = screen.getByRole('link', { name: 'Back' });
	// SvelteKit reads "false" and "off" as no.
	expect(['', 'true']).toContain(link.getAttribute('data-sveltekit-replacestate'));
});

it('header_without_back_has_no_back_control', () => {
	render(PageHeader, {
		props: { title: 'Inbox', place: { repository: 'garden', branch: 'master' } }
	});

	expect(screen.queryByRole('link')).toBeNull();
	expect(screen.queryByText('Back')).toBeNull();
});

const LONG_BRANCH = `feature/${'long-name-'.repeat(20)}end`;

it.each([
	['garden', 'master', 'garden (master)'],
	['weather-station', LONG_BRANCH, `weather-station (${LONG_BRANCH})`]
])('place_shows_repository_and_branch_in_full: %s', (repository, branch, text) => {
	const { container } = render(PageHeader, {
		props: { title: 'Inbox', place: { repository, branch } }
	});

	expect(placeText(container)).toBe(text);
});

it.each(['garden', 'weather-station'])(
	'place_without_a_branch_shows_the_repository_alone: %s',
	(repository) => {
		const { container } = render(PageHeader, {
			props: { title: 'Inbox', back: '/', place: { repository, branch: null } }
		});

		expect(placeText(container)).toBe(repository);
	}
);

it.each([
	['no place', {}],
	['null', { place: null }]
])('header_without_a_place_shows_no_place_text: %s', (_case, props) => {
	const { container } = render(PageHeader, { props: { title: 'Inbox', back: '/', ...props } });

	expect(placeText(container)).toBe('');
	expect(screen.getByRole('banner').textContent).not.toMatch(/undefined|null|\(/);
	expect(screen.getByRole('heading', { level: 1 }).textContent).toBe('Inbox');
});
