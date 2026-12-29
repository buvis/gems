<script lang="ts">
	interface Props {
		title: string;
		/** The page of the Back control. Without it there is no Back control. */
		back?: string;
		/** The repository and the branch of the page. */
		place?: { repository: string; branch: string | null } | null;
	}

	let { title, back, place }: Props = $props();
</script>

<header>
	<div class="row">
		{#if back}
			<!-- Replace: the swipe back of iOS must not open the page that the person just left. -->
			<a class="tap" href={back} data-sveltekit-replacestate>Back</a>
		{/if}
		{#if place}
			<p class="place">
				{place.branch ? `${place.repository} (${place.branch})` : place.repository}
			</p>
		{/if}
	</div>
	<h1>{title}</h1>
</header>

<style>
	/* The height of .tap, also without a Back control: the title stays in one position. */
	.row {
		display: flex;
		align-items: center;
		gap: 1rem;
		min-height: max(44px, 2.75rem);
	}

	a {
		flex-shrink: 0;
		color: var(--accent);
	}

	.place {
		flex: 1;
		min-width: 0;
		margin: 0;
		overflow: hidden;
		color: var(--muted);
		text-align: right;
		text-overflow: ellipsis;
		white-space: nowrap;
	}

	h1 {
		margin: 0.5rem 0 1rem;
		font-size: 1.5rem;
		line-height: 1.25;
	}
</style>
