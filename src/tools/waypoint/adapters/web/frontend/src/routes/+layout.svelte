<script lang="ts">
	import '../app.css';
	import { untrack, type Snippet } from 'svelte';
	import { page } from '$app/state';
	import { api, ApiError, LOGIN_PATH } from '#lib/api';
	import Busy from '#lib/components/Busy.svelte';
	import ConnectionNote from '#lib/components/ConnectionNote.svelte';
	import { connect } from '#lib/events';
	import { keyboardHeight } from '#lib/keyboard';

	let { children }: { children: Snippet } = $props();

	let phase = $state<'checking' | 'in' | 'failed'>('checking');
	let error = $state('');
	let running = false;

	const path = $derived(page.url.pathname);

	// The phase changes with the answer only, so "Try again" stays on the screen until then.
	async function check(): Promise<void> {
		if (running) return;
		running = true;
		try {
			await api.get('/api/session');
			phase = 'in';
		} catch (reason) {
			if (reason instanceof ApiError && reason.status === 401) {
				phase = 'checking'; // the API client has opened the login page
			} else {
				error = (reason as Error).message;
				phase = 'failed';
			}
		} finally {
			running = false;
		}
	}

	$effect(() => {
		const onLoginPage = path === LOGIN_PATH;
		// The path is the only dependency. With the phase as one, a failed check starts the next check.
		untrack(() => {
			if (onLoginPage) phase = 'checking';
			else if (phase !== 'in') check();
		});
	});

	// The layout holds the stream open while the person moves between pages.
	// The login page and the failed check hold no stream.
	$effect(() => {
		if (phase !== 'in') return;
		return connect(() => {});
	});

	$effect(() => {
		document.documentElement.style.setProperty('--keyboard', `${$keyboardHeight}px`);
	});
</script>

<main>
	{#if path === LOGIN_PATH || phase === 'in'}
		{@render children()}
	{:else if phase === 'failed'}
		<p class="error" role="alert">{error}</p>
		<div class="bottom">
			<Busy run={check}>Try again</Busy>
		</div>
	{:else}
		<p role="status">Loading...</p>
	{/if}
</main>
{#if phase === 'in' && path !== LOGIN_PATH}
	<ConnectionNote />
{/if}
