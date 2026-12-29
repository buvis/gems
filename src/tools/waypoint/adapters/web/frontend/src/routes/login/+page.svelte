<script lang="ts">
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import { api, ApiError, wantedPage } from '#lib/api';
	import Busy from '#lib/components/Busy.svelte';
	import PageHeader from '#lib/components/PageHeader.svelte';

	let token = $state('');
	let error = $state('');
	let wrongToken = $state(false);
	let button: Busy;

	async function logIn(): Promise<void> {
		error = '';
		wrongToken = false;
		try {
			await api.post('/api/login', { token: token.trim() });
		} catch (reason) {
			wrongToken = reason instanceof ApiError && reason.status === 401;
			error = wrongToken ? 'That token is not right.' : (reason as Error).message;
			return;
		}

		token = '';
		try {
			await goto(wantedPage(new URL(location.href)), { replace: true });
		} catch {
			// The address is no page of the app, but the person is logged in.
			await goto('/', { replace: true });
		}
	}

	function submit(event: SubmitEvent) {
		event.preventDefault();
		return button.start();
	}
</script>

<svelte:head>
	<title>Log in - Waypoint</title>
</svelte:head>

<PageHeader title="Log in" back={wantedPage(page.url)} />

<div class="bottom">
	<!-- "post" keeps the token out of the address when the submit handler does not run. -->
	<form method="post" onsubmit={submit}>
		<label for="token">Token</label>
		<input
			id="token"
			class="tap"
			type="password"
			name="password"
			autocomplete="current-password"
			autocapitalize="none"
			spellcheck="false"
			enterkeyhint="go"
			aria-describedby={error ? 'login-error' : undefined}
			aria-invalid={wrongToken}
			bind:value={token}
		/>
		{#if error}
			<p id="login-error" class="error" role="alert">{error}</p>
		{/if}
		<Busy type="submit" run={logIn} bind:this={button}>Log in</Busy>
	</form>
</div>

<style>
	form {
		display: flex;
		flex-direction: column;
		gap: 0.5rem;
	}

	input {
		margin-bottom: 0.5rem;
		padding: 0.5rem 0.75rem;
		border: 1px solid var(--line);
		border-radius: 0.5rem;
		background: var(--surface);
		color: var(--text);
	}

	p {
		margin: 0 0 0.5rem;
	}
</style>
