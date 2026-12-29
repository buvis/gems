<script lang="ts">
	import Busy from './Busy.svelte';

	interface Props {
		text: string;
		/** False when the device refuses to keep the text. */
		kept: boolean;
		/** What the person must know before the next send. */
		notice: string | null;
		error: string | null;
		/** True while a reply or a dismissal runs: the field and both buttons are off. */
		sending: boolean;
		onwrite: (text: string) => void;
		reply: () => Promise<void>;
		dismiss: () => Promise<void>;
	}

	let { text, kept, notice, error, sending, onwrite, reply, dismiss }: Props = $props();

	let field: HTMLTextAreaElement;
	let button: Busy;

	// Safari 17 does not have "field-sizing". The style sets the largest height.
	$effect(() => {
		field.style.height = 'auto';
		if (!text) return;
		const borders = field.offsetHeight - field.clientHeight;
		field.style.height = `${field.scrollHeight + borders}px`;
	});

	function submit(event: SubmitEvent) {
		event.preventDefault();
		return button.start();
	}
</script>

<!-- "post" keeps the text out of the address when the submit handler does not run. -->
<form method="post" onsubmit={submit}>
	<fieldset disabled={sending}>
		<label for="reply">Your reply</label>
		<textarea
			id="reply"
			class="tap"
			rows="2"
			aria-describedby={error ? 'reply-error' : undefined}
			value={text}
			oninput={(event) => onwrite(event.currentTarget.value)}
			bind:this={field}
		></textarea>
		{#if !kept}
			<p role="status">This device does not keep your text. Send it before you leave.</p>
		{/if}
		{#if notice}
			<p role="status">{notice}</p>
		{/if}
		{#if error}
			<p id="reply-error" class="error" role="alert">{error}</p>
		{/if}
		<div class="buttons">
			<Busy kind="plain" run={dismiss}>Dismiss</Busy>
			<Busy type="submit" run={reply} bind:this={button}>Reply</Busy>
		</div>
	</fieldset>
</form>

<style>
	form {
		--free: max(0.5rem, var(--bottom));
		position: sticky;
		bottom: 0;
		/* At the end of the page the free space lies over the padding of the page or over the note. */
		margin: auto 0 calc(-1 * var(--free));
		padding: 0.5rem 0 var(--free);
		background: var(--bg);
	}

	fieldset {
		display: flex;
		flex-direction: column;
		gap: 0.5rem;
		min-width: 0;
		margin: 0;
		padding: 0;
		border: 0;
	}

	textarea {
		max-height: 8rem;
		padding: 0.5rem 0.75rem;
		border: 1px solid var(--line);
		border-radius: 0.5rem;
		background: var(--surface);
		color: var(--text);
		resize: none;
	}

	p {
		margin: 0;
	}

	.buttons {
		display: flex;
		gap: 0.5rem;
	}
</style>
