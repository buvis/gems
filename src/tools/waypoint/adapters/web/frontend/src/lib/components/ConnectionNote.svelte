<script lang="ts">
	import { lost } from '#lib/events';
</script>

{#if $lost}
	<p class="connection-note" role="status">No connection. Trying again.</p>
{/if}

<style>
	.connection-note {
		position: sticky;
		bottom: 0;
		height: calc(2.5rem + var(--covered));
		margin: 0;
		padding-bottom: var(--covered);
		background: var(--text);
		color: var(--bg);
		line-height: 2.5rem;
		text-align: center;
	}
</style>
