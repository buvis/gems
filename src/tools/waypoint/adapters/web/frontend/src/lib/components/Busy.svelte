<script lang="ts">
	import type { Snippet } from 'svelte';

	interface Props {
		/** The action. The button is off until its promise settles. */
		run: () => Promise<void>;
		/** 'submit' for the button of a form: the form's submit handler calls start(). */
		type?: 'button' | 'submit';
		/** The look: 'main' is filled, 'plain' has a border only. */
		kind?: 'main' | 'plain';
		children: Snippet;
	}

	let { run, type = 'button', kind = 'main', children }: Props = $props();

	let running = $state(false);

	export async function start(): Promise<void> {
		if (running) return;
		running = true;
		try {
			await run();
		} finally {
			running = false;
		}
	}
</script>

<button
	class="tap {kind}"
	{type}
	disabled={running}
	aria-busy={running}
	onclick={type === 'button' ? start : undefined}
>
	{#if running}Working...{:else}{@render children()}{/if}
</button>
