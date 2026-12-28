/**
 * Runs `read` one at a time. The calls during a run share one more run after it, however many come.
 * The promise of a call settles with the first run that starts at or after the call.
 */
export function oneAtATime(read: () => Promise<void>): () => Promise<void> {
	let running: Promise<void> | null = null;
	let waiting: Promise<void> | null = null;

	function start(): Promise<void> {
		waiting = null;
		running = read().finally(() => {
			running = null;
		});
		return running;
	}

	return () => {
		// First the run that waits: between two runs nothing runs, but that run starts soon.
		if (waiting) return waiting;
		if (!running) return start();
		waiting = running.then(start, start);
		return waiting;
	};
}
