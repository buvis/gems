// Keyboard tests: the height that the keyboard of the phone covers, for a
// visible part of the page that shrinks, moves and is zoomed.
import { get } from 'svelte/store';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { keyboardHeight } from './keyboard';

// jsdom has no visualViewport. This one counts how often it is measured.
class Viewport extends EventTarget {
	measured = 0;
	#height = 800;
	#offsetTop = 0;
	#scale = 1;

	set(values: { height?: number; offsetTop?: number; scale?: number }) {
		this.#height = values.height ?? this.#height;
		this.#offsetTop = values.offsetTop ?? this.#offsetTop;
		this.#scale = values.scale ?? this.#scale;
	}

	get height() {
		this.measured++;
		return this.#height;
	}

	get offsetTop() {
		this.measured++;
		return this.#offsetTop;
	}

	get scale() {
		this.measured++;
		return this.#scale;
	}
}

let viewport: Viewport;
let stops: (() => void)[] = [];

function read() {
	const heights: number[] = [];
	const stop = keyboardHeight.subscribe((height) => heights.push(height));
	stops.push(stop);
	return { stop, last: () => heights.at(-1) };
}

function change(event: 'resize' | 'scroll', values: Parameters<Viewport['set']>[0]) {
	viewport.set(values);
	viewport.dispatchEvent(new Event(event));
}

beforeEach(() => {
	viewport = new Viewport();
	vi.stubGlobal('visualViewport', viewport);
	vi.stubGlobal('innerHeight', 800);
});

afterEach(() => {
	stops.forEach((stop) => stop());
	stops = [];
	vi.unstubAllGlobals();
});

it.each([
	[800, 800, 0, 0],
	[800, 500, 0, 300],
	[844, 508, 0, 336],
	[844, 508, 36, 300],
	[800, 740, 0, 60],
	[800, 600, 0, 200],
	[1180, 700, 0, 480]
])('height_is_measured_at_the_start: %i - %i - %i', (inner, height, offsetTop, covered) => {
	vi.stubGlobal('innerHeight', inner);
	viewport.set({ height, offsetTop });

	expect(read().last()).toBe(covered);
});

it('each_first_reader_measures_again', () => {
	expect(get(keyboardHeight)).toBe(0);

	viewport.set({ height: 500 });
	expect(get(keyboardHeight)).toBe(300);
});

it('later_reader_of_the_same_viewport_gets_each_change', () => {
	read().stop();
	const again = read();
	expect(again.last()).toBe(0);

	change('resize', { height: 500 });
	expect(again.last()).toBe(300);
	change('scroll', { offsetTop: 40 });
	expect(again.last()).toBe(260);
});

it('resize_measures_the_new_height', () => {
	const reader = read();
	expect(reader.last()).toBe(0);

	change('resize', { height: 500 });
	expect(reader.last()).toBe(300);

	change('resize', { height: 455 });
	expect(reader.last()).toBe(345);

	// A browser can make the page itself smaller: then nothing is covered.
	vi.stubGlobal('innerHeight', 455);
	change('resize', {});
	expect(reader.last()).toBe(0);
});

it('scroll_measures_the_moved_page', () => {
	viewport.set({ height: 500 });
	const reader = read();
	expect(reader.last()).toBe(300);

	change('scroll', { offsetTop: 40 });
	expect(reader.last()).toBe(260);

	change('scroll', { offsetTop: 0 });
	expect(reader.last()).toBe(300);
});

it.each([
	[500.4, 0, 300],
	[500.6, 0, 299],
	[500.4, 0.4, 299]
])('fraction_is_rounded: %d and %d', (height, offsetTop, covered) => {
	viewport.set({ height, offsetTop });

	expect(read().last()).toBe(covered);
});

it.each([
	[830, 0],
	[800.4, 0],
	[500, 320]
])('height_is_never_below_0: %d and %d', (height, offsetTop) => {
	viewport.set({ height: 500 });
	const reader = read();
	expect(reader.last()).toBe(300);

	change('resize', { height, offsetTop });
	expect(reader.last()).toBe(0);
});

it('zoomed_page_gives_0', () => {
	viewport.set({ height: 500, scale: 1.01 });
	const reader = read();
	expect(reader.last()).toBe(300);

	change('resize', { scale: 1.02 });
	expect(reader.last()).toBe(0);
	change('scroll', { offsetTop: 20 });
	expect(reader.last()).toBe(0);

	change('resize', { scale: 1 });
	expect(reader.last()).toBe(280);
});

it('page_that_is_zoomed_at_the_start_gives_0', () => {
	viewport.set({ height: 400, scale: 2 });

	expect(read().last()).toBe(0);
});

it.each([undefined, null])('browser_without_a_visual_viewport_gives_0: %s', (missing) => {
	vi.stubGlobal('visualViewport', missing);

	const reader = read();
	expect(reader.last()).toBe(0);
	expect(reader.stop).not.toThrow();
});

it('no_listener_is_left_after_the_last_reader', () => {
	const measuredBy = (event: 'resize' | 'scroll') => {
		const before = viewport.measured;
		change(event, {});
		return viewport.measured - before;
	};
	const first = read();
	const second = read();

	first.stop();
	expect(measuredBy('resize')).toBeGreaterThan(0);
	expect(measuredBy('scroll')).toBeGreaterThan(0);
	change('resize', { height: 500 });
	expect(second.last()).toBe(300);

	second.stop();
	expect(measuredBy('resize')).toBe(0);
	expect(measuredBy('scroll')).toBe(0);
});
