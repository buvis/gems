import { sveltekit } from '@sveltejs/kit/vite';
import { svelteTesting } from '@testing-library/svelte/vite';
import adapter from '@sveltejs/adapter-static';
import { defineConfig } from 'vitest/config';

export default defineConfig({
	plugins: [
		sveltekit({
			adapter: adapter({ fallback: 'index.html' }),
			csp: {
				mode: 'hash',
				directives: {
					'default-src': ['self'],
					'script-src': ['self'],
					// SvelteKit's client makes an element with a `style` attribute.
					'style-src': ['self', 'unsafe-inline'],
					'img-src': ['self'],
					'connect-src': ['self'],
					'object-src': ['none'],
					'base-uri': ['none']
				}
			}
		}),
		svelteTesting()
	],
	server: {
		proxy: {
			// Vite's short form changes the Host header, and the origin rule of the
			// server then refuses each POST of the dev page.
			'/api': { target: 'http://127.0.0.1:8642', changeOrigin: false }
		}
	},
	test: {
		environment: 'jsdom',
		include: ['src/**/*.test.ts']
	}
});
