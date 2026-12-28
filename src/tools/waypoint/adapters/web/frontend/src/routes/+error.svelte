<script lang="ts">
	import { page } from '$app/state';
	import PageHeader from '#lib/components/PageHeader.svelte';
</script>

{#if page.status === 404}
	<PageHeader title="Page not found" back="/" />
	<p>This address has no page.</p>
{:else}
	<PageHeader title="Something went wrong" back="/" />
	<p>{page.error?.message}</p>
{/if}
