// Keyboard: the part of the page that the keyboard of the phone covers.
import { readable, type Readable } from 'svelte/store';

/** The height in px that the keyboard of the phone covers at the bottom of the page. */
export const keyboardHeight: Readable<number> = readable(0, (set) => {
	const viewport = window.visualViewport;
	if (!viewport) {
		// The store can still hold the height of an earlier reader.
		set(0);
		return;
	}

	const measure = () => {
		// Zoom also makes the visible part smaller: that is not the keyboard.
		const zoomed = viewport.scale > 1.01;
		const covered = Math.round(window.innerHeight - viewport.height - viewport.offsetTop);
		set(zoomed ? 0 : Math.max(0, covered));
	};
	measure();
	viewport.addEventListener('resize', measure);
	viewport.addEventListener('scroll', measure);
	return () => {
		viewport.removeEventListener('resize', measure);
		viewport.removeEventListener('scroll', measure);
	};
});
