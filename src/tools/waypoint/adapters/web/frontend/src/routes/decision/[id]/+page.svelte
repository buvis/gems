<script lang="ts">
	import { tick, untrack } from 'svelte';
	import { get } from 'svelte/store';
	import { goto } from '$app/navigation';
	import { age, now } from '#lib/age';
	import {
		ApiError,
		ChangedError,
		dismissDecision,
		readDecision,
		replyToDecision,
		type Decision
	} from '#lib/api';
	import Busy from '#lib/components/Busy.svelte';
	import DecisionForm from '#lib/components/DecisionForm.svelte';
	import DecisionMessages from '#lib/components/DecisionMessages.svelte';
	import PageHeader from '#lib/components/PageHeader.svelte';
	import { clearDraft, loadDraft, saveDraft } from '#lib/drafts';
	import { connect, lost, reconnect } from '#lib/events';
	import { inbox, markDone, nextInProject, refresh } from '#lib/inbox';
	import { oneAtATime } from '#lib/reads';
	import type { PageData } from './$types';

	/** SvelteKit keeps this component when only the id changes: each decision is its own visit. */
	interface Visit {
		id: string;
		/** The person left. What still runs for this visit must not change the page. */
		over: boolean;
		/** The revision that the draft answers, or null without a draft. */
		draftRevision: number | null;
		/** From a refused send until the end of the read after it. */
		refused: boolean;
		/** A read was left out, or its answer dropped, because the field had a text. */
		leftOut: boolean;
		read: () => Promise<void>;
	}

	const ADDED = 'The agent added to its question.';

	let { data }: { data: PageData } = $props();

	let visit: Visit;
	let messages = $state<DecisionMessages>();

	let decision = $state.raw<Decision | null>(null);
	let text = $state('');
	let kept = $state(true);
	let firstNew = $state<number | null>(null);
	let notice = $state<string | null>(null);
	let sending = $state(false);
	let sendError = $state<string | null>(null);
	let readError = $state.raw<{ reason: string; afterSend: boolean } | null>(null);

	const id = $derived(data.id);
	const title = $derived(decision?.title ?? 'Decision');
	const place = $derived(
		decision && {
			repository: decision.project.repository ?? 'No project',
			branch: decision.project.branch
		}
	);
	// While the connection is lost, the note of the layout says it.
	const error = $derived(
		sendError ?? (readError && (readError.afterSend || !$lost) ? readError.reason : null)
	);
	// The server trims the reply.
	const isUnsent = $derived(text.trim() !== '' && text.trim() !== decision?.reply);

	$effect(() => {
		const next = id;
		return untrack(() => begin(next));
	});

	/** Starts a visit with empty state. The result ends it. */
	function begin(id: string): () => void {
		const draft = loadDraft(id);
		const mine: Visit = {
			id,
			over: false,
			draftRevision: draft?.revision ?? null,
			refused: false,
			leftOut: false,
			read: oneAtATime(() => read(mine))
		};
		visit = mine;
		decision = null;
		text = draft?.text ?? '';
		kept = true;
		firstNew = null;
		notice = null;
		sending = false;
		sendError = null;
		readError = null;

		follow(mine);
		const disconnect = connect(() => follow(mine));
		return () => {
			mine.over = true;
			disconnect();
		};
	}

	/** The question does not change under a person who writes. */
	function mustWait(mine: Visit): boolean {
		return decision !== null && text !== '' && !mine.refused;
	}

	function follow(mine: Visit): void {
		// The list only serves the step to the next item, so its failure has no message.
		refresh().catch(() => {});
		if (mustWait(mine)) mine.leftOut = true;
		else mine.read();
	}

	async function read(mine: Visit): Promise<void> {
		mine.leftOut = false;
		let answer: Decision;
		try {
			answer = await readDecision(mine.id);
		} catch (error) {
			if (mine.over) return;
			readError = { reason: (error as Error).message, afterSend: mine.refused };
			return;
		}
		if (mine.over) return;
		readError = null;
		if (mustWait(mine)) {
			mine.leftOut = true;
			return;
		}
		show(mine, answer);
	}

	function show(mine: Visit, answer: Decision): void {
		// The revision is the number of the messages, so it is also the index of the next one.
		const known = decision?.revision ?? mine.draftRevision;
		if (firstNew === null && known !== null && answer.revision > known) {
			firstNew = known;
			notice = ADDED;
		}
		decision = answer;
		if (answer.state !== 'pending') clearDraft(mine.id);
	}

	function write(value: string): void {
		if (!decision) return;
		text = value;
		kept = saveDraft(visit.id, text, decision.revision) || text === '';
		if (text === '' && visit.leftOut) visit.read();
	}

	function reply(): Promise<void> {
		const answer = text;
		return act((id, revision) => replyToDecision(id, revision, answer), 'send');
	}

	async function dismiss(): Promise<void> {
		if (sending || !confirm('Dismiss this question? The agent gets no answer.')) return;
		await act(dismissDecision, 'dismiss');
	}

	async function act(
		send: (id: string, revision: number) => Promise<void>,
		verb: 'send' | 'dismiss'
	): Promise<void> {
		if (sending || !decision) return;
		const mine = visit;
		const { revision, project } = decision;
		const sent = text;
		sending = true;
		sendError = null;
		readError = null;
		try {
			try {
				await send(mine.id, revision);
			} catch (error) {
				if (!mine.over) await explain(mine, error as Error, verb);
				return;
			}
			// The server has the answer, also when the person left.
			clearDraft(mine.id, sent);
			markDone(`decision:${mine.id}`);
			if (!mine.over) await openNext(mine, project.id);
		} finally {
			if (!mine.over) sending = false;
		}
	}

	async function openNext(mine: Visit, projectId: string): Promise<void> {
		firstNew = null;
		notice = null;
		if (!get(inbox)) {
			await refresh().catch(() => {});
			if (mine.over) return;
		}
		const next = nextInProject(get(inbox)?.groups ?? [], `decision:${mine.id}`, projectId);
		await goto(next ? `/decision/${next.decision.id}` : `/#project-${projectId}`, {
			replace: true
		});
	}

	async function explain(mine: Visit, error: Error, verb: 'send' | 'dismiss'): Promise<void> {
		if (!(error instanceof ChangedError)) {
			sendError = error.message;
			if (error instanceof ApiError && error.status === null) reconnect();
			return;
		}
		mine.refused = true;
		await mine.read();
		mine.refused = false;
		if (mine.over || readError || decision?.state !== 'pending') return;
		notice = `${ADDED} Read it, then ${verb} again.`;
		await tick();
		if (!mine.over) messages?.scrollToNew();
	}

	function tryAgain(): Promise<void> {
		return visit.read();
	}
</script>

<svelte:head>
	<title>{title} - Waypoint</title>
</svelte:head>

<PageHeader back="/" {title} {place} />
{#if decision}
	<p class="age">{age(decision.created, $now)}</p>
	<DecisionMessages messages={decision.messages} {firstNew} bind:this={messages} />
	{#if decision.state === 'pending'}
		<DecisionForm {text} {kept} {notice} {error} {sending} onwrite={write} {reply} {dismiss} />
	{:else}
		{#if decision.state === 'answered'}
			<p>Answered.</p>
			<p class="text">{decision.reply}</p>
		{:else}
			<p>Dismissed.</p>
		{/if}
		{#if isUnsent}
			<p>Your text was not sent:</p>
			<p class="text">{text}</p>
		{/if}
		{#if error}
			<p class="error" role="alert">{error}</p>
		{/if}
	{/if}
{:else if readError}
	<p class="error" role="alert">{readError.reason}</p>
	<div class="bottom">
		<Busy run={tryAgain}>Try again</Busy>
	</div>
{:else}
	<p role="status">Loading...</p>
{/if}

<style>
	p {
		margin: 0 0 0.5rem;
	}

	.age {
		color: var(--muted);
	}

	.text {
		margin-bottom: 1rem;
		padding: 0.75rem 1rem;
		border-radius: 0.5rem;
		background: var(--surface);
		white-space: pre-wrap;
	}
</style>
