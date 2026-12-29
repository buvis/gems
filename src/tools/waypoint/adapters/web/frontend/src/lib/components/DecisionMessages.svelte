<script lang="ts">
	import { renderMarkdown } from '#lib/markdown';

	interface Props {
		messages: string[];
		/** The index of the first message that is new to the person. */
		firstNew: number | null;
	}

	let { messages, firstNew }: Props = $props();

	let mark = $state<HTMLElement>();

	export function scrollToNew(): void {
		mark?.scrollIntoView();
	}
</script>

{#each messages as message, index}
	{#if index === firstNew}
		<p class="new" bind:this={mark}>New</p>
	{/if}
	<div class="message">{@html renderMarkdown(message)}</div>
{/each}

<style>
	.new {
		margin: 0 0 0.5rem;
		border-bottom: 1px solid var(--accent);
		color: var(--accent);
		font-weight: 600;
		scroll-margin-top: max(1rem, env(safe-area-inset-top));
	}

	.message {
		margin-bottom: 1rem;
		padding: 0.75rem 1rem;
		border-radius: 0.5rem;
		background: var(--surface);
	}

	.message :global(> :first-child) {
		margin-top: 0;
	}

	.message :global(> :last-child) {
		margin-bottom: 0;
	}

	.message :global(:is(h1, h2, h3, h4, h5, h6)) {
		font-size: 1.125rem;
		line-height: 1.25;
	}

	.message :global(a) {
		color: var(--accent);
	}

	.message :global(:is(ul, ol)) {
		padding-left: 1.5rem;
	}

	/* A wide table scrolls by itself. */
	.message :global(table) {
		display: block;
		max-width: 100%;
		overflow-x: auto;
		border-collapse: collapse;
		/* The "anywhere" of the body would cut the words into letters. */
		overflow-wrap: break-word;
	}

	.message :global(:is(th, td)) {
		padding: 0.25rem 0.5rem;
		border: 1px solid var(--line);
	}
</style>
