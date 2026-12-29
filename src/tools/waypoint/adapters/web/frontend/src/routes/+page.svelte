<script lang="ts" module>
	/** The scroll position of the inbox when the person left it. */
	let leftAt = 0;
</script>

<script lang="ts">
	import { onMount } from 'svelte';
	import { afterNavigate, beforeNavigate } from '$app/navigation';
	import Busy from '#lib/components/Busy.svelte';
	import InboxGroup from '#lib/components/InboxGroup.svelte';
	import NewBar from '#lib/components/NewBar.svelte';
	import PageHeader from '#lib/components/PageHeader.svelte';
	import { connect, lost } from '#lib/events';
	import { forget, inbox, refresh, showLive } from '#lib/inbox';

	/** After this time in the background, the return is a fresh visit. */
	const LONG_TIME = 10 * 60_000;

	/** Why the last read failed. */
	let reason = $state<string | null>(null);
	let hiddenSince: number | null = null;

	const count = $derived($inbox?.live.count ?? 0);
	const title = $derived(count > 0 ? `Inbox (${count})` : 'Inbox');

	async function read(): Promise<void> {
		try {
			await refresh();
			reason = null;
		} catch (error) {
			reason = (error as Error).message;
		}
	}

	// Two times, not a timer: iOS stops the timers of a page in the background.
	function onvisibilitychange(): void {
		if (document.visibilityState === 'hidden') {
			hiddenSince = Date.now();
			return;
		}
		const isLong = hiddenSince !== null && Date.now() - hiddenSince >= LONG_TIME;
		hiddenSince = null;
		if (!isLong) return;
		forget();
		reason = null;
		window.scrollTo(0, 0);
		read();
	}

	onMount(() => {
		read();
		return connect(read);
	});

	beforeNavigate(() => {
		leftAt = window.scrollY;
	});

	// SvelteKit scrolls first. An address with a hash names its own place.
	afterNavigate(() => {
		if (!location.hash) window.scrollTo(0, leftAt);
	});
</script>

<svelte:head>
	<title>{title} - Waypoint</title>
</svelte:head>

<svelte:document {onvisibilitychange} />

<PageHeader {title} />
{#if $inbox}
	<div class="list">
		{#each $inbox.groups as group (group.project.id)}
			<InboxGroup {group} />
		{/each}
		{#if count === 0}
			<p>Nothing needs you.</p>
		{/if}
	</div>
	<!-- While the connection is lost, the note of the layout says it. -->
	{#if reason !== null && !$lost}
		<p class={['error reason', $inbox.fresh > 0 && 'over-bar']} role="alert">{reason}</p>
	{/if}
	{#if $inbox.fresh > 0}
		<NewBar count={$inbox.fresh} onclick={showLive} />
	{/if}
{:else if reason !== null}
	<p class="error" role="alert">{reason}</p>
	<div class="bottom">
		<Busy run={read}>Try again</Busy>
	</div>
{:else}
	<p role="status">Loading...</p>
{/if}

<style>
	/* A short list also leaves the reason and the bar at the bottom of the screen. */
	.list {
		flex: 1;
	}

	.reason {
		position: sticky;
		bottom: calc(var(--bottom) + 0.5rem);
		margin: 1rem 0 0;
		padding: 0.5rem 0;
		background: var(--bg);
	}

	/* The bar has the height of .tap. */
	.over-bar {
		bottom: calc(var(--bottom) + 1rem + max(44px, 2.75rem));
	}
</style>
