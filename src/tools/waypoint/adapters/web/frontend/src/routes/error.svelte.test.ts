// Tests of the page for an unknown path and for another error.
import { render, screen } from '@testing-library/svelte';
import { beforeEach, expect, it, vi } from 'vitest';
import ErrorPage from './+error.svelte';

const page = $state<{ url: URL; status: number; error: { message: string } | null }>({
	url: new URL(location.href),
	status: 200,
	error: null
});
vi.mock('$app/state', () => ({
	get page() {
		return page;
	}
}));

function heading() {
	return screen.getByRole('heading', { level: 1 }).textContent;
}

beforeEach(() => {
	page.status = 200;
	page.error = null;
});

it('unknown_path_says_that_the_address_has_no_page', () => {
	page.status = 404;
	page.error = { message: 'Not Found' };
	render(ErrorPage);

	expect(heading()).toBe('Page not found');
	screen.getByText('This address has no page.');
	expect(screen.queryByText('Not Found')).toBeNull();
	expect(screen.getByRole('link', { name: 'Back' }).getAttribute('href')).toBe('/');
	// The layout owns the one <main>.
	expect(screen.queryByRole('main')).toBeNull();
});

it.each([
	[500, 'Internal Error'],
	[403, 'This page is closed.'],
	[405, 'Not allowed here.']
])('error_%i_shows_its_own_message', (status, message) => {
	page.status = status;
	page.error = { message };
	render(ErrorPage);

	expect(heading()).toBe('Something went wrong');
	screen.getByText(message);
	expect(screen.queryByText('This address has no page.')).toBeNull();
	expect(screen.getByRole('link', { name: 'Back' }).getAttribute('href')).toBe('/');
	expect(screen.queryByRole('main')).toBeNull();
});
