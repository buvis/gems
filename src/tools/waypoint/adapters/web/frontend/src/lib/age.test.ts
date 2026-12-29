// Age tests: the short text for the age of a decision, and the clock that
// keeps it new while a page shows it.
import { get } from 'svelte/store';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { age, now } from './age';

const SECOND = 1000;
const MINUTE = 60 * SECOND;
const HOUR = 60 * MINUTE;
const DAY = 24 * HOUR;
const START = 1798454912104;

beforeEach(() => {
	vi.useFakeTimers();
	vi.setSystemTime(START);
});

afterEach(() => {
	vi.useRealTimers();
});

it('age_uses_minutes_hours_days', () => {
	expect(age(START, START + 12 * MINUTE)).toBe('12 min');
	expect(age(START, START + 3 * HOUR)).toBe('3 h');
	expect(age(START, START + 2 * DAY)).toBe('2 d');

	// Only the time between the two counts, not the clock of the device.
	expect(age(5 * DAY, 5 * DAY + 45 * MINUTE)).toBe('45 min');
	expect(age(0, 17 * HOUR)).toBe('17 h');
});

it.each([
	['0 s', 0, '0 min'],
	['59 s', 59 * SECOND, '0 min'],
	['1 ms before 1 min', MINUTE - 1, '0 min'],
	['1 min', MINUTE, '1 min'],
	['59 min', 59 * MINUTE, '59 min'],
	['59 min 59 s', HOUR - SECOND, '59 min'],
	['60 min', HOUR, '1 h'],
	['1 h 59 min', 2 * HOUR - MINUTE, '1 h'],
	['23 h', 23 * HOUR, '23 h'],
	['23 h 59 min', DAY - MINUTE, '23 h'],
	['24 h', DAY, '1 d'],
	['47 h 59 min', 2 * DAY - MINUTE, '1 d'],
	['48 h', 2 * DAY, '2 d'],
	['400 d', 400 * DAY, '400 d']
])('age_is_rounded_down: %s', (_name, passed, text) => {
	expect(age(START, START + passed)).toBe(text);
});

it.each([
	['min', MINUTE, 59],
	['h', HOUR, 23],
	['d', DAY, 60]
])('each_number_is_shown_until_the_next_one: %s', (unit, length, last) => {
	for (let n = 1; n <= last; n++) {
		expect(age(START, START + n * length)).toBe(`${n} ${unit}`);
		expect(age(START, START + (n + 1) * length - 1)).toBe(`${n} ${unit}`);
	}
});

it.each([1, 59 * SECOND, 5 * MINUTE, 3 * HOUR, 2 * DAY])(
	'time_in_the_future_gives_0_min: %i ms',
	(ahead) => {
		expect(age(START + ahead, START)).toBe('0 min');
	}
);

it('now_is_the_present_time_at_the_first_reading', () => {
	expect(get(now)).toBe(START);

	// Nobody read it in between: the next reader does not get the old time.
	vi.setSystemTime(START + 5 * HOUR);
	expect(get(now)).toBe(START + 5 * HOUR);
});

it('now_is_new_every_30_seconds', () => {
	const times: number[] = [];
	const stop = now.subscribe((time) => times.push(time));
	expect(times).toEqual([START]);

	vi.advanceTimersByTime(30 * SECOND - 1);
	expect(times).toEqual([START]);

	vi.advanceTimersByTime(1);
	expect(times).toEqual([START, START + 30 * SECOND]);

	vi.advanceTimersByTime(60 * SECOND);
	expect(times.slice(2)).toEqual([START + 60 * SECOND, START + 90 * SECOND]);

	// The clock does not stop while somebody reads it.
	vi.advanceTimersByTime(10 * MINUTE - 90 * SECOND);
	expect(times).toHaveLength(21);
	expect(times.at(-1)).toBe(START + 10 * MINUTE);
	stop();
});

it('now_is_the_time_of_the_device_after_a_sleep', () => {
	const times: number[] = [];
	const stop = now.subscribe((time) => times.push(time));

	// A phone that sleeps stops the timer, but not the time.
	vi.setSystemTime(START + 5 * HOUR);
	vi.advanceTimersByTime(30 * SECOND);
	expect(times.at(-1)).toBe(START + 5 * HOUR + 30 * SECOND);
	stop();
});

it('no_timer_is_left_when_nobody_reads', () => {
	expect(vi.getTimerCount()).toBe(0);
	const times: number[] = [];
	const stopFirst = now.subscribe(() => {});
	const stopSecond = now.subscribe((time) => times.push(time));

	// One reader stays: the time goes on.
	stopFirst();
	vi.advanceTimersByTime(30 * SECOND);
	expect(times.at(-1)).toBe(START + 30 * SECOND);

	stopSecond();
	expect(vi.getTimerCount()).toBe(0);
	const count = times.length;
	vi.advanceTimersByTime(5 * MINUTE);
	expect(times).toHaveLength(count);
});
