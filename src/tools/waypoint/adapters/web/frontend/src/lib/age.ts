// Age: the short text for the age of a decision, and the clock that keeps it new.
import { readable, type Readable } from 'svelte/store';

/** "12 min", "3 h" or "2 d". */
export function age(created: number, now: number): string {
	const minutes = Math.max(0, Math.floor((now - created) / 60_000));
	if (minutes < 60) return `${minutes} min`;
	const hours = Math.floor(minutes / 60);
	if (hours < 24) return `${hours} h`;
	return `${Math.floor(hours / 24)} d`;
}

/** The time now, new every 30 seconds while something reads it. */
export const now: Readable<number> = readable(0, (set) => {
	const tick = () => set(Date.now());
	tick();
	const timer = setInterval(tick, 30_000);
	return () => clearInterval(timer);
});
