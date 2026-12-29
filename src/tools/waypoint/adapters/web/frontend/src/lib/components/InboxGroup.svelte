<script lang="ts">
	import type { ShownGroup } from '#lib/inbox';
	import InboxItem from './InboxItem.svelte';

	interface Props {
		group: ShownGroup;
	}

	let { group }: Props = $props();

	const heading = $derived.by(() => {
		const { repository, branch } = group.project;
		if (!repository) return 'No project';
		return branch ? `${repository} (${branch})` : repository;
	});
</script>

<section id="project-{group.project.id}">
	<h2>{heading}</h2>
	<ul>
		{#each group.items as item (item.id)}
			<li><InboxItem {item} /></li>
		{/each}
	</ul>
</section>

<style>
	/* The padding keeps the text below the notch when the heading is at the top of the screen. */
	h2 {
		position: sticky;
		top: 0;
		margin: 0;
		padding: max(1rem, env(safe-area-inset-top)) 0 0.5rem;
		overflow: hidden;
		background: var(--bg);
		font-size: 1rem;
		text-overflow: ellipsis;
		white-space: nowrap;
	}

	ul {
		margin: 0;
		padding: 0;
		list-style: none;
	}

	li + li {
		margin-top: 0.5rem;
	}
</style>
