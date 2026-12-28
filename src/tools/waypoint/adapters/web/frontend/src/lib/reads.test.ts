// Order of the reads: which run a call waits for, and how many runs many calls make.
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { oneAtATime } from './reads';

interface Run {
	finish: () => void;
	fail: (error: Error) => void;
}

let mostOpen = 0; // the highest number of runs of one read that were open together

beforeEach(() => {
	mostOpen = 0;
});

afterEach(() => {
	expect(mostOpen, 'runs of one read that were open together').toBeLessThanOrEqual(1);
});

/** A read whose runs stay open until the test ends them. */
function heldRead() {
	const runs: Run[] = [];
	let open = 0;
	const read = () =>
		new Promise<void>((resolve, reject) => {
			open += 1;
			mostOpen = Math.max(mostOpen, open);
			runs.push({
				finish: () => {
					open -= 1;
					resolve();
				},
				fail: (error) => {
					open -= 1;
					reject(error);
				}
			});
		});
	return { runs, read };
}

function started(runs: Run[], count: number) {
	return vi.waitFor(() => expect(runs).toHaveLength(count));
}

/** Lets all work go on that waits for nothing from the test. */
function pause() {
	return new Promise((resolve) => setTimeout(resolve, 0));
}

/** The state of a call at each moment: "open", "done" or its error. */
function watch(call: Promise<void>) {
	const seen: { state: unknown } = { state: 'open' };
	call.then(
		() => (seen.state = 'done'),
		(error: unknown) => (seen.state = error)
	);
	return seen;
}

it('each_call_without_a_run_starts_its_own_run', async () => {
	const { runs, read } = heldRead();
	const call = oneAtATime(read);
	await pause();
	expect(runs).toHaveLength(0);

	for (const count of [1, 2, 3]) {
		const seen = watch(call());
		await started(runs, count);
		await pause();
		expect(seen.state).toBe('open');

		runs[count - 1].finish();
		await pause();
		expect(seen.state).toBe('done');
		expect(runs).toHaveLength(count);
	}
});

it('ten_calls_during_a_run_give_one_more_run', async () => {
	const { runs, read } = heldRead();
	const call = oneAtATime(read);
	const first = watch(call());
	await started(runs, 1);

	const others = Array.from({ length: 10 }, () => watch(call()));
	await pause();
	expect(runs).toHaveLength(1);

	runs[0].finish();
	await started(runs, 2);
	await pause();
	expect(first.state).toBe('done');
	// The run that was on the way at the call can be too old for these callers.
	expect(others.map(({ state }) => state)).toEqual(Array(10).fill('open'));

	runs[1].finish();
	await pause();
	expect(others.map(({ state }) => state)).toEqual(Array(10).fill('done'));
	expect(runs).toHaveLength(2);
});

it.each(['finish', 'fail'] as const)(
	'call_from_a_settled_caller_opens_no_second_run: %s',
	async (end) => {
		const { runs, read } = heldRead();
		const call = oneAtATime(read);
		const first = call();
		await started(runs, 1);
		const waits = watch(call());
		const again = () => call();
		const late = watch(first.then(again, again));

		runs[0][end](new Error('The first run failed.'));
		await started(runs, 2);
		await pause();
		expect(runs).toHaveLength(2);
		expect([waits.state, late.state]).toEqual(['open', 'open']);

		runs[1].finish();
		await pause();
		expect(waits.state).toBe('done');
	}
);

// The moments between the end of a run and the start of the one that waits are short, and
// a call can come in each of them.
it.each(Array.from({ length: 12 }, (_, moment) => moment))(
	'call_between_two_runs_waits_for_the_first_run_that_starts_after_it: moment %i',
	async (moment) => {
		const { runs, read } = heldRead();
		const call = oneAtATime(read);
		const first = watch(call());
		await started(runs, 1);
		const waits = watch(call());

		runs[0].finish();
		for (let step = 0; step < moment; step += 1) await Promise.resolve();
		const before = runs.length;
		const late = watch(call());
		await started(runs, 2);
		await pause();
		expect(runs).toHaveLength(2);
		expect([first.state, waits.state, late.state]).toEqual(['done', 'open', 'open']);

		runs[1].finish();
		await pause();
		expect(waits.state).toBe('done');
		expect(late.state).toBe(before === 1 ? 'done' : 'open');
		expect(runs).toHaveLength(before + 1);

		runs[before].finish();
		await pause();
		expect(late.state).toBe('done');
	}
);

it('caller_settles_although_more_calls_come', async () => {
	const { runs, read } = heldRead();
	const call = oneAtATime(read);
	const callers = [watch(call())];

	// During each run one more call comes, so there is always a run that waits.
	for (const count of [1, 2, 3, 4]) {
		await started(runs, count);
		callers.push(watch(call()));
		await pause();
		expect(runs).toHaveLength(count);

		runs[count - 1].finish();
		await pause();
		expect(callers.map(({ state }) => state)).toEqual([...Array(count).fill('done'), 'open']);
	}
});

it('error_reaches_the_callers_of_its_run_only', async () => {
	const { runs, read } = heldRead();
	const call = oneAtATime(read);
	const errors = [new Error('The first run failed.'), new Error('The second run failed.')];

	const first = watch(call());
	await started(runs, 1);
	const second = [watch(call()), watch(call())];
	runs[0].fail(errors[0]);
	await started(runs, 2);
	await pause();
	expect(first.state).toBe(errors[0]);
	expect(second.map(({ state }) => state)).toEqual(['open', 'open']);

	const third = watch(call());
	runs[1].fail(errors[1]);
	await started(runs, 3);
	await pause();
	expect(second[0].state).toBe(errors[1]);
	expect(second[1].state).toBe(errors[1]);
	expect(third.state).toBe('open');

	runs[2].finish();
	await pause();
	expect(third.state).toBe('done');
	expect(first.state).toBe(errors[0]);
});

it('call_after_a_failed_run_starts_a_new_run', async () => {
	const { runs, read } = heldRead();
	const call = oneAtATime(read);
	const error = new Error('The run failed.');

	const failed = watch(call());
	await started(runs, 1);
	runs[0].fail(error);
	await pause();
	expect(failed.state).toBe(error);
	expect(runs).toHaveLength(1);

	const next = watch(call());
	await started(runs, 2);
	runs[1].finish();
	await pause();
	expect(next.state).toBe('done');
});

it('reads_of_two_kinds_do_not_wait_for_each_other', async () => {
	const one = heldRead();
	const other = heldRead();
	const first = watch(oneAtATime(one.read)());
	const second = watch(oneAtATime(other.read)());
	await started(one.runs, 1);
	await started(other.runs, 1);

	other.runs[0].finish();
	await pause();
	expect([first.state, second.state]).toEqual(['open', 'done']);

	one.runs[0].finish();
	await pause();
	expect(first.state).toBe('done');
});
