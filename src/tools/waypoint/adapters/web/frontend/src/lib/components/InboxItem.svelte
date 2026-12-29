<script lang="ts">
	import { age, now } from '#lib/age';
	import type { ShownItem } from '#lib/inbox';

	interface Props {
		item: ShownItem;
	}

	let { item }: Props = $props();
</script>

{#snippet text(mark: string)}
	<span class="kind">Decision <span>{mark}</span></span>
	<span>{item.title}</span>
{/snippet}

{#if item.done}
	<div class="row done">{@render text('Done')}</div>
{:else}
	<a class="tap row" href="/decision/{encodeURIComponent(item.decision.id)}">
		{@render text(age(item.created, $now))}
	</a>
{/if}

<style>
	.row {
		display: flex;
		flex-direction: column;
		align-items: stretch;
		padding: 0.75rem 1rem;
		border: 1px solid var(--line);
		border-radius: 0.5rem;
		background: var(--surface);
		color: var(--text);
		text-decoration: none;
	}

	.done {
		background: none;
		color: var(--muted);
	}

	.kind {
		display: flex;
		justify-content: space-between;
		gap: 1rem;
		color: var(--muted);
		font-size: 0.875rem;
	}
</style>
