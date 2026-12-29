<script lang="ts">
	interface Props {
		count: number;
		onclick: () => void;
	}

	let { count, onclick }: Props = $props();
</script>

<button class="tap" type="button" {onclick}>{count} new</button>

<style>
	button {
		position: sticky;
		bottom: calc(var(--bottom) + 0.5rem);
		align-self: center;
		margin-top: 1rem;
		padding: 0.5rem 1.5rem;
		border: 0;
		border-radius: 2rem;
		background: var(--accent);
		color: var(--on-accent);
	}
</style>
